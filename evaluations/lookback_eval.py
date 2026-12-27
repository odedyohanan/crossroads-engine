"""Run a round of the look-back evaluation, two runs at a time, and score it. The marks are in PASS_MARKS.md.

uv run --no-sync python evaluations/lookback_eval.py run 2     # round 2; skips finished runs, so it can be started again
uv run --no-sync python evaluations/lookback_eval.py score 2   # no model calls
uv run --no-sync python evaluations/lookback_eval.py finish 2 coffee-b-1   # only the last calculation of a stopped run, no model calls

Rounds 3 and 4 use records; make them first with evaluations/coffee/shop.py and evaluations/diary/runner_life.py.
"""

import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from crossroads import lookback
from crossroads.backward import TURNING, passed
from crossroads.config import Budget
from crossroads.schemas import Critique, EvidenceRegistry, LifeProposal, LifeStory

HERE = Path(__file__).parent
OUT = HERE.parent / "stories" / "evaluation"  # git ignores it
ROUND = int(sys.argv[2]) if len(sys.argv) > 2 else 1
RIGHT = {1: {"loan": None, "luck": "none", "glaring": 2018, "harmless": 2019}, 2: {"coffee-a": 2013, "coffee-b": 2012},
         3: {"books-a": 2013, "books-b": 2012}, 4: {"diary-a": 2018.25, "diary-b": 2018.75}}[ROUND]  # fmt: skip
TURNED = {"coffee-a": 2014.5, "coffee-b": 2015.0, "books-a": 2014.5, "books-b": 2015.0}  # by luck
COST = {"books-a": 21, "books-b": 23, "diary-a": 58, "diary-b": 69}  # points, of the decision in RIGHT
RUNS = [(story, n) for n in (1, 2, 3) for story in RIGHT]  # every story once before any story twice


def interrupted(folder: Path) -> bool:
    """Stopped from outside, such as by a usage limit. An engine that finds no working model has failed: that run counts."""
    events = [json.loads(line) for line in (folder / "log.jsonl").read_text().splitlines()]
    return any(e["event"] == "modelling_stopped" and "no working model" not in e["reason"] for e in events)


def one(story: str, n: int) -> bool:
    folder = OUT / f"{story}-{n}"
    if (folder / "verdict.json").exists():
        return True
    if folder.exists():
        folder.rename(OUT / f"stopped-{story}-{n}-{datetime.now():%H%M%S}")
    print(f"{datetime.now():%H:%M} {story} {n}", flush=True)
    text, look = str(HERE / "texts" / f"{story}.txt"), ["lookback", str(folder)]
    kind, _, which = story.partition("-")
    if kind == "books":  # the sorted story and the research of round 2, now with the books
        before = OUT / f"coffee-{which}-{n}"
        folder.mkdir()
        shutil.copy(before / "story.json", folder)
        look += ["--evidence", str(before), "--records", str(OUT / "coffee" / f"books-{which}.csv")]
    if kind == "diary":
        look += ["--records", str(OUT / "diary" / f"diary-{which}.csv")]
    for command in (["story", text, "--out", str(folder), "--no-interactive"], look)[kind == "books" :]:
        with (OUT / f"{story}-{n}.log").open("a") as log:
            code = subprocess.run([sys.executable, "-m", "crossroads.cli", *command, "--provider", "claude-cli"],
                                  stdout=log, stderr=subprocess.STDOUT, cwd=HERE.parent).returncode  # fmt: skip
        if not (folder / ("story.json" if command[0] == "story" else "verdict.json")).exists():
            print(f"STOPPED: {command[0]} ended with code {code}; see {story}-{n}.log", flush=True)
            return False
    if interrupted(folder):
        print(f"STOPPED: modelling was cut short in {story}-{n}; look at its log before going on", flush=True)
        return False
    print(f"{datetime.now():%H:%M} {story} {n} done: {json.loads((folder / 'verdict.json').read_text())['status']}", flush=True)
    return True


def run() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    if not (OUT / f"PASS_MARKS-{ROUND}.md").exists():
        shutil.copy(HERE / "PASS_MARKS.md", OUT / f"PASS_MARKS-{ROUND}.md")  # the marks as they were before the first run
    for i in range(0, len(RUNS), 2):
        with ThreadPoolExecutor(2) as pool:
            if not all(pool.map(lambda r: one(*r), RUNS[i : i + 2])):
                return 1
    return score()


def finish(name: str) -> int:
    """The last calculation of a run that was stopped after its model had passed the review."""
    folder = OUT / name
    if (folder / "verdict.json").exists():
        print(f"{name} is already finished")
        return 1
    last = max(folder.glob("model/v*/critique.json"), key=lambda f: int(f.parent.name[1:])).parent
    proposal = LifeProposal(spec=json.loads((last / "spec.json").read_text()), code=(last / "model.py").read_text())
    critique = Critique.model_validate_json((last / "critique.json").read_text())
    if critique.decision == "revise":
        print(f"{name} was stopped before its model was accepted; run it again")
        return 1
    story = LifeStory.model_validate_json((folder / "story.json").read_text())
    evidence = EvidenceRegistry.model_validate_json((folder / "evidence.json").read_text())
    version = lookback.Version(int(last.name[1:]), proposal, {}, last, critique)
    print(lookback.finish(story, evidence, folder, version, Budget(), []).status)
    return 0


def cost(result: dict | None, right: float) -> float | None:
    """Points by which the true mistake raised the risk, according to this result."""
    if not result or not (found := (result.get("own") or result)["failures"]):
        return None
    rows = [r for r in found[0]["rows"] if r["kind"] == "decision"]
    middle = right + 0.5 if isinstance(right, int) else right  # a year stands for its middle
    return 100 * min(rows, key=lambda r: abs(r["time"] - middle))["change"]


def answer(result: dict) -> tuple[float, dict]:
    """The year of the decision that is most often the costliest, and the shares, with 'none' for no real mistake."""
    failure = result["failures"][0]
    shares = {}
    for row in failure["rows"]:
        if row["kind"] == "decision":
            when = int(row["time"])
            if ROUND == 4:  # two decisions in one year, so to the nearest of the three real dates
                when = min((2018.25, 2018.75, 2019.25), key=lambda t: abs(t - row["time"]))
            shares[when] = shares.get(when, 0) + row["costliest"]
    return max(shares, key=shares.get), {"none": failure["no_mistake"], **shares}


def score() -> int:
    seen, off = {}, {}
    for story, n in sorted(RUNS):
        folder = OUT / f"{story}-{n}"
        if not (folder / "verdict.json").exists():
            print(f"{story:9}{n}  not finished")
            continue
        status = json.loads((folder / "verdict.json").read_text())["status"]
        if status == "insufficient_evidence" or not (folder / "simulation" / "result.json").exists():
            print(f"{story:9}{n}  {status}: FAIL")
            seen.setdefault(story, []).append(False)
            continue
        result = json.loads((folder / "simulation" / "result.json").read_text())
        for view, r in (("named", result.get("own") or result), ("suggested too", result)):
            year, shares = answer(r)
            right = RIGHT[story]
            if right is None:
                mark = year  # compared between the runs below
            elif right == "none":
                mark = shares["none"] > shares[year] if view == "named" else None
            else:
                mark = year == right and shares[year] > shares["none"]
            if ROUND in (3, 4) and view != "named":
                mark = None
            if mark is not None:
                seen.setdefault(story, []).append((view, mark) if right is None else mark)
            told = "  ".join(f"{k} {v:.0%}" for k, v in shares.items())
            print(f"{story:9}{n}  {view:14}{told}   {'not marked' if mark is None else '' if right is None else 'pass' if mark else 'FAIL'}")
        turned = passed((result.get("own") or result)["failures"][0], result["times"], TURNING)  # marked in round 2 only
        at = f"{turned['time']:.1f} {turned['decision'] or 'luck'}" if turned else "none"
        if story in COST:
            alone = folder / "simulation-story-only" / "result.json"
            costs = [cost(x, RIGHT[story]) for x in (result, json.loads(alone.read_text()) if alone.exists() else None)]
            off.setdefault(story, []).append([None if c is None else abs(c - COST[story]) for c in costs])
            print(f"{'':12}cost of the true mistake: {' and '.join('no answer' if c is None else f'{c:+.0f}' for c in costs)} from the story alone; "
                  f"truth {COST[story]:+.0f}")  # fmt: skip
        if story in TURNED:
            at += "   pass" if turned and not turned["decision"] and abs(turned["time"] - TURNED[story]) <= 1 else "   FAIL"
        print(f"{'':12}turning point: {at}")
    for story, marks in seen.items():
        if RIGHT[story] is None:
            ok = False not in marks and all(len({m[1] for m in marks if m[0] == v}) == 1 for v in ("named", "suggested too"))
        else:
            ok = all(marks)
        finished = sum((OUT / f"{story}-{n}" / "verdict.json").exists() for n in (1, 2, 3))
        if both := [o for o in off.get(story, []) if None not in o]:
            print(f"{story}: off by {sum(o[0] for o in both) / len(both):.0f} points with the records, "
                  f"{sum(o[1] for o in both) / len(both):.0f} from the story alone ({len(both)} runs)")  # fmt: skip
        print(f"{story}: {'passes' if ok else 'DOES NOT PASS'} ({finished} of 3 runs)")
    return 0


if __name__ == "__main__":
    sys.exit(run() if sys.argv[1:2] == ["run"] else finish(sys.argv[3]) if sys.argv[1:2] == ["finish"] else score())
