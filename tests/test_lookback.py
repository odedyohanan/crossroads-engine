"""From a story to where the failure started, with scripted replies. Story, numbers and evidence are invented."""

import json
import re
from datetime import date

import pytest

from crossroads import cli, lookback
from crossroads.llm import LLM
from crossroads.lookback_report import headline, when
from crossroads.schemas import EvidenceRegistry, LifeProposal, LifeRevision, LifeStory

from .conftest import Scripted
from .test_pipeline import param

ACCEPT = {"main_diagnosis": "fine", "issues": [], "decision": "accept"}


def option(name, source, quote=None):
    return {"name": name, "description": f"did {name}", "source": source, "quote": quote}


STORY = {
    "decisions": [
        {"name": "early", "description": "childhood", "time": 1990, "options": [option("a", "taken", "x y z"), option("b", "suggested")]},
        {"name": "boat", "description": "which boat", "time": 2010, "options": [
            option("dear", "taken", "a dear boat"), option("cheap", "considered", "a cheap one")]},
        {"name": "crew", "description": "hire a crew", "time": 2011, "options": [option("no", "taken", "no crew"), option("yes", "suggested")]},
    ],
    "numbers": [
        {"name": "savings", "description": "savings", "value": 50, "unit": "crowns", "time": 2010, "quote": "50 crowns"},
        {"name": "left_over", "description": "left in 2012", "value": 10, "unit": "crowns", "time": 2012, "quote": "10 crowns"},
    ],
    "circumstances": [{"name": "storm", "description": "a storm came", "time": 2010.5, "quote": "a storm"},
                      {"name": "shy", "description": "always shy", "quote": "shy"}],
    "failures": [{"name": "broke", "description": "no money left", "time": 2013, "quote": "nothing left"}],
    "topics": [{"name": "rates", "question": "What were the rates?", "informs": "boat"}],
    "questions": [{"question": "What did the crew cost?", "why": "cost"}],
}  # fmt: skip
CODE = """
import numpy as np
def start(p, data):
    return {"money": p["savings"], "owned": 0}
def luck(t, p, data):
    return {"catch": ("normal", 0, p["spread"])}
def step(t, dt, state, choice, luck, p, data):
    price = p["dear"] if choice == "boat.dear" else p["dear"] / 4 if choice == "boat.cheap" else 0
    paid = 1 if choice == "crew.yes" else 0
    return {"money": state["money"] - price - paid + luck["catch"], "owned": np.maximum(state["owned"], price > 0)}
def failed(state, p):
    return {"broke": state["money"] < 0}
"""


def proposal(code=CODE, **kw):
    spread = param("spread", "evidence", "uniform", ["leave_share"], low=5, high=20)
    return {
        "spec": {
            "title": "boat", "approach": "money only", "start": 2010, "step": 1,
            "states": [{"name": "money", "description": "money", "unit": "crowns", "low": -60, "high": 140, "points": 81},
                       {"name": "owned", "description": "has a boat", "unit": "yes or no", "low": 0, "high": 1, "points": 2}],
            "parameters": [param("savings", "personal", "fixed", value=50), spread, param("dear", "assumption", "uniform", low=20, high=48) | {"question": "How dear was the boat?"}],
            "facts": [{"state": "money", "time": 2012, "value": 10, "tolerance": 4, "number": "left_over"}],
            "left_out": {"early": "nothing is known about it"}, "limitations": ["only money"],
        } | kw,
        "code": code,
    }  # fmt: skip


@pytest.fixture(autouse=True)
def small(monkeypatch):
    monkeypatch.setattr(lookback, "TRIAL", {"versions": 200, "solves": 4, "lives": 100})
    monkeypatch.setattr(lookback, "FINAL", {"versions": 600, "solves": 30, "lives": 100, "map": True})


def look(tmp_path, store, budget, log, **replies):
    from .conftest import research

    provider = Scripted(**({"life": proposal(), "life_critic": ACCEPT, "research": research()} | replies))
    root, story = tmp_path / "exp", LifeStory.model_validate(STORY)
    llm = LLM(provider, 1_000_000, log, root / "llm_calls")
    registry = lookback.research(story, root, llm, store, budget, date(2024, 1, 1), log, "loop", None)
    return lookback.look_back(story, registry, root, llm, budget, log), root, provider


def test_a_story_is_traced_to_the_costly_choice(tmp_path, store, budget, log):
    verdict, root, provider = look(tmp_path, store, budget, log)
    page = (root / "lookback.md").read_text()
    result = json.loads((root / "simulation" / "result.json").read_text())
    rows = {r["name"]: r for r in result["failures"][0]["rows"] if r["kind"] == "decision"}
    assert verdict.status == "estimate" and rows["boat"]["costliest"] > 0.9 and rows["crew"]["change"] < 0.05
    assert "One choice stands out" in page and "did dear" in page and "did cheap" in page and "nothing is known about it" in page
    assert "| Costliest mistake | " in page and "| First mistake | " in page and "| Turning point: " in page and "| Point of no return: " in page and " → 100% |" in page
    assert "in a time with: a storm came |" in page and "always shy" not in page
    assert "What did the crew cost?" in page and (root / "figures" / "risk_1.png").exists() and (root / "figures" / "branches_1.png").exists()
    chart = (root / "lifemap.html").read_text()
    assert "(lifemap.html)" in page and "/*DATA*/" not in chart and '"ask": true' in chart and '"taken": true' in chart
    data = json.loads(re.search(r"^const D = (.*);$", chart, re.M)[1])
    view = data["failures"][0]["views"]["own"]
    assert data["warn"] is None and data["met"] == [[2010.5, "a storm came"]] and data["unknowns"]["dear"]["text"] == "How dear was the boat?"
    assert set(view["lines"][0]) == {"boat.cheap"} and view["order"][0] == ["boat.dear", "boat.cheap"] and view["beyond"][0]["boat.cheap"]
    asked = dict(provider.prompts)
    assert "crowns" not in asked["research"] and "What were the rates?" in asked["research"]  # agents never see the story
    assert "costliest" not in asked["life_critic"] and "lowest risk" not in asked["life_critic"]  # nor the critic the result


def test_a_rejected_model_is_repaired_and_a_criticised_one_revised(tmp_path, store, budget, log):
    broken = proposal(CODE.replace("p[\"dear\"] / 4", "p[\"dear\"] / 4 + 17.3"))
    major = {"main_diagnosis": "m", "issues": [{"severity": "major", "location": "l", "problem": "too narrow", "fix": "f"}], "decision": "revise"}
    fix = {"code_edits": [{"old": " + 17.3", "new": ""}], "changes": ["a"]}
    wider = {"set_parameters": [param("dear", "assumption", "uniform", low=10, high=48)], "changes": ["b"]}
    verdict, root, provider = look(tmp_path, store, budget, log, life=broken, life_revise=[fix, wider], life_critic=[major, ACCEPT])
    roles = [r for r, _ in provider.prompts if r.startswith("life")]
    assert roles == ["life", "life_revise", "life_critic", "life_revise", "life_critic"] and verdict.status == "estimate"
    assert "undeclared number 17.3" in dict(provider.prompts[:4]).get("life_revise", "") or "17.3" in str(provider.prompts)
    assert (root / "model" / "v2" / "result.json").exists()


def test_fatal_objections_block_the_answer(tmp_path, store, budget, log):
    budget.model_rounds = 1
    fatal = {"main_diagnosis": "m", "issues": [{"severity": "fatal", "location": "l", "problem": "sees the future", "fix": "f"}], "decision": "revise"}
    verdict, root, _ = look(tmp_path, store, budget, log, life_critic=fatal)
    page = (root / "lookback.md").read_text()
    assert verdict.status == "insufficient_evidence" and "sees the future" in page and "Do not take it as an answer" in page
    assert "No reliable answer. This page" in (root / "lifemap.html").read_text()  # a page that opens with an answer must say so too


def test_without_a_working_model_there_is_no_answer(tmp_path, store, budget, log):
    useless = {"code_edits": [{"old": "not there", "new": ""}], "changes": []}
    verdict, root, _ = look(tmp_path, store, budget, log, life=proposal("def start(p, data):\n    return 1\n"), life_revise=useless)
    assert verdict.status == "insufficient_evidence" and "missing function" in (root / "lookback.md").read_text()


@pytest.mark.parametrize(
    "change, message",
    [
        ({"left_out": {}}, "decision early at 1990 is before the start"),
        ({"left_out": {"early": "r", "ship": "r"}}, "unknown decision 'ship'"),
        ({"left_out": {"early": "r", "boat": "r", "crew": "r"}}, "every decision is left out"),
        ({"facts": [{"state": "money", "time": 2012, "value": 33, "tolerance": 4, "number": "left_over"}]}, "is not the 10 of the story"),
        ({"facts": [{"state": "money", "time": 2012, "value": 10, "tolerance": 4, "number": "luck"}]}, "no number 'luck'"),
        ({"parameters": [param("savings", "personal", "fixed", value=70)]}, "the story says 50"),
        ({"parameters": [param("health", "personal", "fixed", value=3)]}, "cannot be fixed"),
        ({"parameters": [param("spread", "evidence", "uniform", ["nothing"], low=5, high=20)]}, "does not exist or was rejected"),
        ({"datasets": ["none"]}, "dataset 'none'"),
    ],
)
def test_models_that_break_the_rules_are_refused(change, message):
    story = LifeStory.model_validate(STORY)
    problems = lookback.validate(LifeProposal.model_validate(proposal(**change)), story, EvidenceRegistry())
    assert any(message in p for p in problems), problems


def test_an_option_the_code_forgets_is_noticed():
    model = LifeProposal.model_validate(proposal(CODE.replace("crew.yes", "crew.maybe")))
    assert any("never mentions 'crew.yes'" in p for p in lookback.validate(model, LifeStory.model_validate(STORY), EvidenceRegistry()))


def test_a_revision_replaces_only_what_it_names():
    old = LifeProposal.model_validate(proposal())
    new = LifeRevision(step=0.5, drop_parameters=["spread"], changes=["c"]).apply(old)
    assert new.spec.step == 0.5 and [p.name for p in new.spec.parameters] == ["savings", "dear"] and new.spec.states == old.spec.states


@pytest.mark.parametrize("change, message", [({"failures": []}, "what counts as the failure"), ({"decisions": []}, "no decision before")])
def test_a_story_must_be_traceable(change, message):
    with pytest.raises(ValueError, match=message):
        lookback.ready(LifeStory.model_validate(STORY | change))


def test_the_command_reuses_evidence(tmp_path, store, budget, log, monkeypatch, capsys):
    _, first, _ = look(tmp_path, store, budget, log)
    second = tmp_path / "second"
    second.mkdir()
    (second / "story.json").write_text(json.dumps(STORY))
    monkeypatch.setattr(cli, "make_provider", lambda *_: Scripted(life=proposal(), life_critic=ACCEPT))  # no research reply
    command = ["lookback", str(second), "--evidence", str(first), "--provider", "bridge"]
    assert cli.main(command) == 0 and "estimate: " in capsys.readouterr().out
    assert cli.main(command) == 1 and "already has a result" in capsys.readouterr().err
    assert cli.main(["lookback", str(tmp_path / "nowhere")]) == 1


def test_without_evidence_the_answer_has_reservations(tmp_path, store, budget, log):
    model = proposal()
    model["spec"]["parameters"][1] = param("spread", "assumption", "uniform", low=5, high=20)
    verdict, root, _ = look(tmp_path, store, budget, log, life=model)
    page = (root / "lookback.md").read_text()
    assert verdict.status == "conditional_estimate" and "No number comes from verified evidence" in page


def test_a_life_without_mistakes_is_called_bad_luck():
    row = {"kind": "decision", "name": "boat", "time": 2010, "real": "boat.dear", "change": 0.01, "costliest": 0.1, "options": []}
    text = headline({"rows": [row], "start": 0.3, "no_mistake": 0.9}, LifeStory.model_validate(STORY))
    assert text.startswith("**Most likely no mistake, but bad luck.** In 90%")


def test_the_range_comes_before_the_average():
    options = [{"name": "boat.dear", "chance": 0.6}, {"name": "boat.cheap", "chance": 0.2}]
    row = {"kind": "decision", "name": "boat", "time": 2010, "real": "boat.dear", "change": 0.4, "low": 0.0, "high": 0.9, "blamed": 0.55,
           "costliest": 0.7, "options": options}  # fmt: skip
    failure, story = {"rows": [row], "start": 0.1, "no_mistake": 0.3}, LifeStory.model_validate(STORY)
    text = headline(failure, story)
    assert "by 0 to 90 points in 90% of the versions, and by about 55 where it was the costliest mistake. The average over all versions is 40." in text
    row |= {"low": 0.4, "high": 0.4, "blamed": 0.4}
    assert "by 40 points." in headline(failure, story) and "uncertain" not in headline(failure, story)


def test_dates_are_words():
    assert [when(t) for t in (2016, 2018.5, 2021.75)] == ["early 2016", "mid 2018", "late 2021"]


def test_options_the_story_names_come_first(tmp_path, store, budget, log):
    _, root, _ = look(tmp_path, store, budget, log)
    own = json.loads((root / "simulation" / "result.json").read_text())["own"]["failures"][0]
    options = [[o["name"] for o in r["options"]] for r in own["rows"] if r["kind"] == "decision"]
    assert options == [["boat.dear", "boat.cheap"], ["crew.no"]]
    page = (root / "lookback.md").read_text()
    assert page.index("Among the options you named") < page.index("If options you did not name count as well")
    assert "did no (you named no alternative)" in page
