"""Records beside a story. All tables and stories are invented."""

import json
from datetime import date, timedelta

import numpy as np
import pytest

from crossroads import cli, lookback, records
from crossroads.schemas import LifeProposal, LifeRecord, LifeStory

from .conftest import Scripted
from .test_lookback import ACCEPT, STORY, look, proposal


def table(tmp_path, text):
    (tmp_path / "t.csv").write_text(text, encoding="utf-8")
    return records.load(tmp_path / "t.csv")


def use(**kw):
    return LifeRecord(**({"state": "money", "add": ["left"], "how": "last", "tolerance": 1} | kw))


MONTHS = "month,in,out,left\n" + "".join(f"2010-{m:02d},{10 + m},{m},{100 - m}\n" for m in range(1, 13))


@pytest.mark.parametrize(
    "text, begin, end",
    [
        ("date,x\n2010-03-01,1\n2010-01-01,2\n", [2010, 2010 + 59 / 365], [2010 + 1 / 365, 2010 + 60 / 365]),  # sorted
        ("year,month,x\n2010,1,1\n2010,12,2\n", [2010, 2010 + 11 / 12], [2010 + 1 / 12, 2011]),
        ("Jahr;x\n2010;1\n2012;2\n", [2010, 2012], [2011, 2013]),  # the first column, whatever its name
        ("week\tx\n2010-01-04\t1\n2010-01-11\t2\n", [2010 + 3 / 365, 2010 + 10 / 365], [2010 + 3 / 365 + 7 / 365.25, 2010 + 10 / 365 + 7 / 365.25]),
    ],
)
def test_dates_are_found(tmp_path, text, begin, end):
    r = table(tmp_path, text)
    assert np.allclose(r.begin, begin) and np.allclose(r.end, end) and list(r.columns) == ["x"]


@pytest.mark.parametrize(
    "text, message",
    [
        ("date,x\n03/04/2010,1\n", "line 2 .* not a date"),  # March or April?
        ("date,x\n2010-13,1\n", "not a date"),
        ("date,x\n2010-02-30,1\n", "not a date"),
        ('date,x\n2010,"1,234"\n', "'1,234' in column 'x' is not a plain number"),  # a thousand, or one and a bit?
        ("date,x\n2010,about 5\n", "about 5"),
        ("date,x\n2010-01,1\n2010-01,2\n", "same time"),
        ("date,x\n2010,1,2\n", "line 2 .* 3 cells"),
        ("date,x,x\n2010,1,2\n", "name of its own"),
        ("date,x\n2010,\n", "no column with figures"),
        ("date,x\n", "at least one row"),
    ],
)
def test_what_could_mean_two_things_is_refused(tmp_path, text, message):
    with pytest.raises(records.RecordsError, match=message):
        table(tmp_path, text)


def test_columns_become_facts_for_each_step(tmp_path):
    r, times = table(tmp_path, MONTHS), [2010, 2010.25, 2010.5, 2010.75, 2011]

    def got(**kw):
        return [round(f["value"], 6) for f in records.facts(r, [use(**kw)], times, 2011)]

    assert got() == [97, 94, 91, 88]  # what was left at the end of each quarter
    assert got(add=["in"], how="mean") == [12, 15, 18, 21] and got(add=["in"], how="sum") == [36, 45, 54, 63]
    assert got(add=["in"], subtract=["out"], how="sum", times=0.001) == [0.03] * 4
    assert [f["time"] for f in records.facts(r, [use()], times, 2010.5)] == [2010.25, 2010.5]  # nothing after the failure
    assert records.facts(r, [use()], times, 2011)[0]["tolerance"] == 1
    assert records.facts(r, [use(tolerance=1e-9)], times, 2011)[0]["tolerance"] == pytest.approx(0.005 * 92.5)  # no model is that exact


def test_gaps_give_no_facts_and_no_false_ones(tmp_path):
    rows = [f"2010-{m:02d},{'' if m in (2, 4, 5, 6) else 10}" for m in range(1, 13) if m != 9]
    r, times = table(tmp_path, "month,x\n" + "\n".join(rows) + "\n"), [2010, 2010.25, 2010.5, 2010.75, 2011]
    found = {f["time"]: f["value"] for f in records.facts(r, [use(add=["x"], how="sum")], times, 2011)}
    assert found == pytest.approx({2010.25: 30, 2010.75: 30, 2011: 30})  # April to June are missing; two months out of three stand for a quarter
    last = {f["time"] for f in records.facts(r, [use(add=["x"])], times, 2011)}
    assert last == {2010.25, 2010.75, 2011}


def test_rows_longer_than_a_step_and_across_steps(tmp_path):
    yearly = table(tmp_path, "year,x\n2010,12\n2011,24\n")
    times = [2010, 2010.5, 2011, 2011.5, 2012]
    assert [f["time"] for f in records.facts(yearly, [use(add=["x"])], times, 2012)] == [2011, 2012]
    assert records.facts(yearly, [use(add=["x"], how="mean")], times, 2012) == []  # a whole year says little about its second half
    days = "".join(f"{date(2009, 12, 28) + timedelta(weeks=i)},10\n" for i in range(54))
    weekly = table(tmp_path, "week,x\n" + days)
    monthly = records.facts(weekly, [use(add=["x"], how="sum")], [2010 + i / 12 for i in range(13)], 2011)
    assert len(monthly) == 12 and all(f["value"] == pytest.approx(10 * 365.25 / 12 / 7, rel=0.02) for f in monthly)


def test_what_the_writer_sees_does_not_say_when(tmp_path):
    told = records.describe(table(tmp_path, MONTHS))
    assert "12 rows from 2010.00 to 2011.00, about 12 a year, 0 longer gaps" in told and "- left: 88.5, 93.5, 98.5" in told and "2010.5" not in told


def test_wrong_use_is_noticed(tmp_path):
    r = table(tmp_path, MONTHS)
    assert records.problems(r, [use()]) == [] and records.problems(None, []) == []
    assert "must be empty" in records.problems(None, [use()])[0]
    assert "no column gone" in records.problems(r, [use(add=["gone"])])[0]
    assert "both added and subtracted" in records.problems(r, [use(subtract=["left"])])[0]
    assert "once" in records.problems(r, [use(), use()])[0]
    ragged = table(tmp_path, "date,x\n" + "".join(f"2010-01-{d:02d},1\n" for d in (1, 2, 3, 9, 10, 11, 20, 21, 30)))
    assert "too irregular" in records.problems(ragged, [use(add=["x"], how="sum")])[0]


YEARS = "year,left\n2010,12\n2011,8.5\n2012,-4\n2013,-4\n"
TIED = [{"state": "money", "add": ["left"], "how": "last", "tolerance": 4}]


def test_a_story_with_records_from_start_to_page(tmp_path, store, budget, log):
    root = tmp_path / "exp"
    root.mkdir(exist_ok=True)
    (root / "records.csv").write_text(YEARS)
    verdict, root, provider = look(tmp_path, store, budget, log, life=proposal(records=TIED))
    job, alone = (json.loads((root / f / "job.json").read_text()) for f in ("simulation", "simulation-story-only"))
    assert [(f["time"], f["value"]) for f in job["facts"]] == [(2011, 12), (2012, 8.5), (2013, -4)]  # not the 10 that the story remembers for 2012
    assert [f["value"] for f in alone["facts"]] == [10]
    page = (root / "lookback.md").read_text()
    assert verdict.status == "estimate" and "What your records changed" in page and "Your records and the lives that fit" in page
    assert "| Costliest mistake | Story alone |" in page and (root / "figures" / "records.png").exists()
    prompts = dict(provider.prompts)
    for role in ("life", "life_critic"):
        assert "Records beside the story: 4 rows" in prompts[role] and "-4.0" not in prompts[role]
    assert "Records beside" not in prompts["research"] and "8.5" not in prompts["research"]


def test_records_must_be_used_and_exist(tmp_path):
    story, r = LifeStory.model_validate(STORY), table(tmp_path, YEARS)
    from crossroads.schemas import EvidenceRegistry

    def problems(t, tied):
        return " ".join(lookback.validate(LifeProposal.model_validate(proposal(records=tied)), story, EvidenceRegistry(), t))

    assert "no state is tied" in problems(r, []) and "must be empty" in problems(None, TIED)
    assert "'speed' is not a state" in problems(r, [TIED[0] | {"state": "speed"}])


def test_the_command_takes_records(tmp_path, monkeypatch, capsys):
    root = tmp_path / "told"
    root.mkdir()
    (root / "story.json").write_text(json.dumps(STORY | {"topics": []}))
    (tmp_path / "bad.csv").write_text("date,x\n03/04/2010,1\n")
    (tmp_path / "good.csv").write_text(YEARS)
    command = ["lookback", str(root), "--provider", "bridge", "--researcher", "loop", "--records"]
    assert cli.main([*command, str(tmp_path / "bad.csv")]) == 1 and "not a date" in capsys.readouterr().err
    assert cli.main([*command, str(tmp_path / "none.csv")]) == 1 and not (root / "records.csv").exists()
    monkeypatch.setattr(lookback, "TRIAL", {"versions": 200, "solves": 4, "lives": 100})
    monkeypatch.setattr(lookback, "FINAL", {"versions": 300, "solves": 10, "lives": 100, "map": True})
    from .test_pipeline import param

    model = proposal(records=TIED)
    model["spec"]["parameters"][1] = param("spread", "assumption", "uniform", low=5, high=20)
    monkeypatch.setattr(cli, "make_provider", lambda *_: Scripted(life=model, life_critic=ACCEPT))
    assert cli.main([*command, str(tmp_path / "good.csv")]) == 0 and (root / "records.csv").read_text() == YEARS


def test_records_that_no_life_follows_are_reported():
    facts = [{"state": "money", "time": t, "value": 0.0, "tolerance": 1.0, "matched": 3.0, "record": True} for t in (1, 2)]
    assert lookback.misses({"facts": [*facts, {"state": "money", "value": 1, "tolerance": 1, "matched": 9}]}) == {"money": 3.0}
