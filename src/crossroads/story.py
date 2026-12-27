"""Read a life story in free text into a dated timeline that the person can check. The first stage of looking backwards."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date
from pathlib import Path

from . import prompts
from .drawing import number
from .llm import LLM
from .pipeline import _said, decimal_year, save
from .schemas import InterviewQuestion, LifeStory

ROUNDS = 4


def unsupported(story: LifeStory, said: str) -> list[str]:
    """Take out whatever the person did not say, and report it. A model may not invent parts of a life."""
    gone = []
    for kind in ("circumstances", "numbers", "failures"):
        kept = []
        for item in getattr(story, kind):
            fine = _said(item.quote, said)
            if fine and kind == "numbers":
                fine = _printed(item.value, item.quote)
            kept += [item] if fine else []
            gone += [] if fine else [item.description]
        setattr(story, kind, kept)
    decisions = []
    for d in story.decisions:
        if not _said(next(o.quote for o in d.options if o.source == "taken"), said):
            gone.append(d.description)
            continue
        for o in d.options:
            if o.source == "considered" and not _said(o.quote, said):
                o.source, o.quote = "suggested", None
        decisions.append(d)
    story.decisions = sorted(decisions, key=lambda d: d.time)
    return gone


def _printed(value: float, quote: str) -> bool:
    """Whether the figure stands in the quote, however its thousands are separated. Numbers in words pass."""
    if not re.search(r"\d", quote):
        return True
    found = set()
    for text in re.findall(r"\d+(?:[ .,\u00a0\u202f]\d+)*", quote):
        found.add(float(re.sub(r"\D", "", text)))
        for form in (text.replace(",", "."), re.sub(r"[ ,\u00a0\u202f]", "", text), re.sub(r"[ .\u00a0\u202f]", "", text).replace(",", ".")):
            try:
                found.add(float(form))
            except ValueError:
                pass
        found |= {float(part) for part in re.findall(r"\d+", text)}
    return any(abs(abs(value) - x * scale) <= 1e-6 * max(1, abs(value)) for x in found for scale in (1, 1e3, 1e6, 0.01))


def leaks(story: LifeStory) -> None:
    """Drop topics that carry one of the person's own figures: they would end up in web searches."""
    own = {f"{abs(x.value):.10g}" for x in story.numbers if abs(x.value) >= 100 and not 1900 <= x.value <= 2100}
    story.topics = [t for t in story.topics if not own & set(re.findall(r"\d+", re.sub(r"(?<=\d)[ ,.](?=\d{3})", "", t.question)))]


def read(text: str, as_of: date, llm: LLM, root: Path, answer: Callable[[LifeStory, str], list[str]] | None = None,
         correct: Callable[[LifeStory, str], str] | None = None, rounds: int = ROUNDS) -> LifeStory:  # fmt: skip
    """Read the story, ask for what is missing, and show the timeline until the person has nothing to correct."""
    said, talk, left = text, "", rounds
    while True:
        prompt = (
            f"Today: {as_of.isoformat()} (decimal year {decimal_year(as_of):.2f})\n\nTheir story:\n{text}\n\n"
            f"Your questions so far, with their answers and corrections:\n{talk or 'none'}"
        )
        story = llm.complete("story", prompts.STORY, prompt, LifeStory, routine=True)
        removed = unsupported(story, said)
        leaks(story)
        if not story.failures and not any("(failure)" in line for line in talk.splitlines()):
            story.questions = [InterviewQuestion(question="What in this story counts as the failure for you, and when was it reached?",
                                                 why="Everything is traced back from it (failure)")] + story.questions[:5]  # fmt: skip
        save(root / "story.json", story)
        page = timeline(story, removed)
        (root / "timeline.md").write_text(page)
        left -= 1
        added = ""
        if story.questions and answer and left > 0:
            for asked, reply in zip(story.questions, answer(story, page), strict=True):
                mark = " (failure)" if "(failure)" in asked.why else ""
                added += f"\nAsked{mark}: {asked.question}\nAnswer: {reply or '(skipped)'}"
                said += f"\n{reply}"
        elif correct and left > 0 and (reply := correct(story, page)):
            added = f"\nTheir correction: {reply}"
            said += f"\n{reply}"
        if not added:
            return story
        talk += added


def _when(time: float | None, until: float | None = None) -> str:
    if time is None:
        return "not said"
    return f"{time:.1f}" + (f" to {until:.1f}" if until else "")


def timeline(story: LifeStory, removed: list[str]) -> str:
    """The reading, for the person to check."""

    def cell(text):
        return " ".join(str(text).replace("|", "/").split())

    def table(title, head, rows):
        if not rows:
            return ""
        lines = [f"| {' | '.join(head)} |", "|" + "---|" * len(head), *(f"| {' | '.join(cell(c) for c in row)} |" for row in rows)]
        return f"## {title}\n\n" + "\n".join(lines) + "\n"

    def others(d):
        return "; ".join(o.description + (" (suggested here)" if o.source == "suggested" else "") for o in d.options if o.source != "taken")

    def taken(d):
        return next(o.description for o in d.options if o.source == "taken")

    parts = [
        "# Your story as a timeline\n\nCheck this. Nothing is judged yet.\n",
        table("What counts as the failure", ["When", "What"], [(_when(f.time), f.description) for f in story.failures])
        or "## What counts as the failure\n\nNot said yet. Only you can decide this.\n",
        table("Your decisions", ["When", "Decision", "What you did", "What else was open"],
              [(_when(d.time), d.description, taken(d), others(d)) for d in story.decisions]),
        table("Circumstances, never counted as mistakes", ["When", "What"], [(_when(c.time), c.description) for c in story.circumstances]),
        table("Your numbers", ["When", "What", "How much"],
              [(_when(n.time, n.until), n.description, f"{number(n.value)} {n.unit}") for n in story.numbers]),
        table("What would be looked up", ["Question", "What for"], [(t.question, t.informs) for t in story.topics]),
        table("Still unknown", ["Question", "Why it matters"],
              [(q.question, q.why.replace(" (failure)", "")) for q in story.questions]),
    ]  # fmt: skip
    if story.assumptions:
        parts.append("## How unclear points were read\n\n" + "\n".join(f"- {cell(a)}" for a in story.assumptions) + "\n")
    if removed:
        parts.append("## Left out\n\nThese had no exact words of yours behind them:\n\n" + "\n".join(f"- {cell(r)}" for r in removed) + "\n")
    return "\n".join(p for p in parts if p)
