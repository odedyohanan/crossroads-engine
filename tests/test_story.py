"""Reading a life story. The story and every reply are invented."""

from datetime import date

import pytest

from crossroads import cli
from crossroads import story as reader
from crossroads.llm import LLM
from crossroads.schemas import LifeStory

from .conftest import Scripted

TEXT = """In 2010 I bought a boat for 12 500 crowns. My brother said I should rent one. In 2012 a storm sank it.
In 2013 I had to sell the house, and that was the end of it."""
TAKEN = {"name": "buy", "description": "bought a boat", "source": "taken", "quote": "I bought a boat"}


def reading(**kw):
    return {
        "decisions": [{"name": "boat", "description": "how to get a boat", "time": 2010.5, "options": [
            TAKEN, {"name": "rent", "description": "rent one", "source": "considered", "quote": "I should rent one"}]}],
        "circumstances": [{"name": "storm", "description": "a storm", "time": 2012.5, "quote": "a storm sank it"}],
        "numbers": [{"name": "price", "description": "boat", "value": 12500, "unit": "crowns", "quote": "12 500 crowns"}],
        "failures": [{"name": "house", "description": "house sold", "time": 2013.5, "quote": "I had to sell the house"}],
        "topics": [{"name": "boats", "question": "What did boats cost in 2010?", "informs": "boat"}],
    } | kw  # fmt: skip


def read(tmp_path, log, replies, **kw):
    provider = Scripted(story=replies)
    llm = LLM(provider, 100_000, log, tmp_path / "llm_calls")
    return reader.read(TEXT, date(2024, 1, 1), llm, tmp_path, **kw), provider, (tmp_path / "timeline.md").read_text()


def test_a_story_becomes_a_timeline(tmp_path, log):
    story, provider, page = read(tmp_path, log, reading())
    assert LifeStory.model_validate_json((tmp_path / "story.json").read_text()) == story
    assert "| 2010.5 | how to get a boat | bought a boat | rent one |" in page and "12,500 crowns" in page
    assert "Left out" not in page and len(provider.prompts) == 1


def test_what_the_person_did_not_say_is_taken_out(tmp_path, log):
    made_up = reading(
        circumstances=[{"name": "flood", "description": "a flood", "quote": "a flood came"}],
        numbers=[{"name": "price", "description": "the price", "value": 13000, "unit": "crowns", "quote": "12 500 crowns"}],
    )
    made_up["decisions"][0]["options"][1]["quote"] = "I dreamt of renting"
    made_up["decisions"].append({"name": "job", "description": "a job", "time": 2009, "options": [
        {**TAKEN, "quote": "I left my job"}, {"name": "stay", "description": "stay", "source": "suggested"}]})  # fmt: skip
    story, _, page = read(tmp_path, log, made_up)
    assert not story.circumstances and not story.numbers and [d.name for d in story.decisions] == ["boat"]
    assert story.decisions[0].options[1].source == "suggested" and "(suggested here)" in page
    for gone in ("- a flood", "- the price", "- a job"):
        assert gone in page


def test_own_figures_stay_out_of_searches(tmp_path, log):
    topics = [{"name": "a", "question": "Were boats at 12,500 crowns dear in 2010?", "informs": "boat"}, *reading()["topics"]]
    story, _, _ = read(tmp_path, log, reading(topics=topics))
    assert [t.name for t in story.topics] == ["boats"]


def test_the_person_names_the_failure_answers_and_corrects(tmp_path, log):
    asked, shown = [], []
    question = {"question": "What did rent cost?", "why": "compares"}
    said = [{"name": "alone", "description": "alone", "time": 2013, "quote": "being alone"}]

    def answer(story, page):
        asked.append([q.question for q in story.questions])
        return ["being alone, in 2013", ""]

    def correct(story, page):
        shown.append(page)
        return "The boat was in 2011" if len(shown) == 1 else ""

    replies = [reading(failures=[], questions=[question]), reading(failures=said), reading(failures=said)]
    story, provider, page = read(tmp_path, log, replies, answer=answer, correct=correct)
    assert "counts as the failure" in asked[0][0] and asked[0][1] == question["question"]
    assert story.failures[0].name == "alone" and len(shown) == 2 and "Not said yet" not in page
    assert "(skipped)" in provider.prompts[1][1] and "Their correction: The boat was in 2011" in provider.prompts[2][1]


def test_it_stops_asking(tmp_path, log):
    endless = reading(questions=[{"question": "And then?", "why": "more"}])
    _, provider, page = read(tmp_path, log, endless, answer=lambda s, p: ["nothing"], rounds=3)
    assert len(provider.prompts) == 3 and "And then?" in page


@pytest.mark.parametrize(
    "value, quote, printed",
    [(12500, "12 500 crowns", True), (12500, "12.500 kr", True), (12500, "12,500", True), (12500, "12.5k", True), (2.5, "2,5 years", True),
     (3, "three children", True), (17, "17% of it", True), (13000, "12 500 crowns", False), (150, "1500 a week", False)],
)  # fmt: skip
def test_figures_must_stand_in_the_quote(value, quote, printed):
    assert reader._printed(value, quote) == printed


def test_the_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "make_provider", lambda *_: Scripted(story=reading()))
    (tmp_path / "mine.txt").write_text(TEXT)
    command = ["story", str(tmp_path / "mine.txt"), "--out", str(tmp_path / "out"), "--no-interactive"]
    assert cli.main(command) == 0 and "timeline.md" in capsys.readouterr().out
    assert cli.main(command) == 1 and "already exists" in capsys.readouterr().err
    assert cli.main(["story", str(tmp_path / "none.txt"), "--out", str(tmp_path / "x")]) == 1
