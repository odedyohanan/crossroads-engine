"""From a checked life story to where the failure started: research, a step model, the backward solver, the report."""

from __future__ import annotations

import json
import math
import shutil
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import backward, gpu, prompts, records, runner, shader
from .config import Budget
from .llm import LLM, BudgetExceeded, LLMError, explain
from .log import Log
from .lookback_report import write_report
from .modeling import SCALES, _supports, check_parameters, describe_evidence
from .pipeline import look_up, save
from .records import Records
from .sandbox import MODEL_IMPORTS, CodeRejected, SandboxError, check_code, run_python
from .schemas import Critique, EvidenceRegistry, LifeProposal, LifeRevision, LifeStory, ResearchTask, Verdict
from .web import DocumentStore

SECONDS = 900  # for one stage of the solver; ten times that in quiet mode
TRIAL = {"versions": 1500, "solves": 8, "lives": 200}  # while the model is still being reviewed
FINAL = {"versions": 6000, "solves": 160, "lives": 300, "map": True}
FINER = 4  # times the usual work for a grid that turned out too coarse, on the GPU
OFF_GRID = 0.05  # share of the time that lives may spend outside the grid
STEADY = 0.25  # how far two searches may differ on the shares of the costliest mistake
FOLLOWS = 2.0  # tolerances by which the lives that fit may typically miss the records
TABLE = "records.csv"  # in the folder of the story


@dataclass
class Version:
    number: int
    proposal: LifeProposal
    result: dict
    folder: Path
    critique: Critique | None = None
    without: dict | None = None  # the result from the story alone, if there are records

    @property
    def own(self) -> dict | None:
        """The result with only the options that the story itself names, if that is another one."""
        return self.result.get("own")


def research(story: LifeStory, root: Path, llm: LLM, store: DocumentStore, budget: Budget, as_of: date, log: Log,
             researcher: str, agent_model: str | None) -> EvidenceRegistry:  # fmt: skip
    """Look up the story's topics. The agents see only the questions, never the story."""
    registry = EvidenceRegistry()
    tasks = [
        ResearchTask(id=t.name, question=t.question, informs=[t.name], expected="either", priority="critical")
        for t in story.topics[: budget.max_tasks]
    ]
    if tasks:
        look_up(tasks, 1.0, registry, root, llm, store, budget, as_of, log, researcher, agent_model)
    return registry


def ready(story: LifeStory) -> None:
    """Raises ValueError if there is nothing to trace yet."""
    if not story.failures:
        raise ValueError("the story does not say yet what counts as the failure; add it with crossroads story")
    if undated := [f.description for f in story.failures if f.time is None]:
        raise ValueError(f"say in which year this was reached: {'; '.join(undated)}")
    if not any(d.time < max(f.time for f in story.failures) for d in story.decisions):
        raise ValueError("the story has no decision before the failure")


def taken(decision) -> str:
    return next(o.name for o in decision.options if o.source == "taken")


def kept(root: Path) -> Records | None:
    """The records beside the story, if there are any."""
    return records.load(root / TABLE) if (root / TABLE).exists() else None


def build_job(proposal: LifeProposal, story: LifeStory, registry: EvidenceRegistry, seed: int, size: dict,
              table: Records | None = None) -> dict:  # fmt: skip
    spec, evidence = proposal.spec, registry.verified()
    last = max(f.time for f in story.failures)
    count = math.ceil((last + backward.WINDOW - spec.start) / spec.step - 1e-9)
    open_ones = [d for d in story.decisions if d.name not in spec.left_out and d.time < last]
    times = [round(spec.start + k * spec.step, 6) for k in range(count + 1)]
    facts = [f.model_dump(include={"state", "time", "value", "tolerance"}) for f in spec.facts]
    if table:
        told = records.facts(table, spec.records, times, last)
        # The same figure must not count twice, once from memory and once from the records
        facts = [f for f in facts if not any(r["state"] == f["state"] and abs(r["time"] - f["time"]) <= spec.step for r in told)] + told
    suggested = [f"{d.name}.{o.name}" for d in open_ones for o in d.options if o.source == "suggested"]
    return {
        "model": "model.py",
        "data": {d: evidence[d].path for d in spec.datasets},
        "time_columns": {d: evidence[d].time_column for d in spec.datasets if evidence[d].time_column},
        "times": times,
        "states": {s.name: {"low": s.low, "high": s.high, "points": s.points} for s in spec.states},
        "parameters": [{"name": p.name, "distribution": p.distribution.model_dump()} for p in spec.parameters],
        "correlations": [c.model_dump(exclude={"rationale"}) for c in spec.correlations],
        "decisions": [
            {"name": d.name, "time": d.time, "options": [f"{d.name}.{o.name}" for o in d.options], "real": f"{d.name}.{taken(d)}"}
            for d in open_ones
        ],
        "failures": [{"name": f.name, "time": f.time} for f in story.failures],
        "facts": facts,
        # Where the story names no alternative at all, there is only the answer that includes the suggested ones
        "suggested": suggested if any(len(d.options) - sum(o.source == "suggested" for o in d.options) > 1 for d in open_ones) else [],
        "seed": seed,
        **size,
    }


def validate(proposal: LifeProposal, story: LifeStory, registry: EvidenceRegistry, table: Records | None = None) -> list[str]:
    spec, evidence, numbers = proposal.spec, registry.verified(), {n.name: n for n in story.numbers}
    problems = check_parameters(spec.parameters, evidence, spec.datasets)
    if len(spec.parameters) > prompts.MAX_PARAMETERS:
        problems.append(f"{len(spec.parameters)} parameters, at most {prompts.MAX_PARAMETERS} allowed")
    for p in spec.parameters:
        if p.kind == "estimated" or p.ask or p.uncertainty != "epistemic":
            problems.append(f"{p.name}: 'estimated', 'ask' and aleatory parameters do not exist in this kind of model")
        elif p.kind == "personal" and p.name in numbers:
            if not _supports(p, numbers[p.name].value):
                problems.append(f"{p.name}: the story says {numbers[p.name].value:g}, which its distribution does not contain")
        elif p.kind == "personal" and p.distribution.family == "fixed":
            problems.append(f"{p.name}: the story does not give this number, so it cannot be fixed; name it after the number or widen it")
    for f in spec.facts:
        if f.number not in numbers:
            problems.append(f"fact about {f.state}: the story has no number '{f.number}'; choose from {sorted(numbers)}")
        elif not any(math.isclose(abs(f.value), abs(numbers[f.number].value) * s, rel_tol=0.02) for s in SCALES):
            problems.append(f"fact about {f.state}: {f.value:g} is not the {numbers[f.number].value:g} of the story")
    names, last = {d.name for d in story.decisions}, max(f.time for f in story.failures)
    problems += records.problems(table, spec.records)
    problems += [f"records: '{u.state}' is not a state" for u in spec.records if u.state not in {s.name for s in spec.states}]
    if table and not spec.records:
        problems.append("no state is tied to the records under 'records'")
    problems += [f"left_out names an unknown decision '{d}'" for d in sorted(set(spec.left_out) - names)]
    for d in story.decisions:
        if d.name not in spec.left_out and d.time < last:
            if d.time < spec.start - 1e-6:
                problems.append(f"decision {d.name} at {d.time:g} is before the start; start earlier or give a reason in left_out")
            problems += [f"the code never mentions '{d.name}.{o.name}'" for o in d.options
                         if f"{d.name}.{o.name}" not in proposal.code and o.source != "taken"]  # fmt: skip
    if all(d.name in spec.left_out for d in story.decisions if d.time < last):
        problems.append("every decision is left out, so there is nothing to trace")
    if spec.start >= min(f.time for f in story.failures):
        problems.append("the simulation starts after a failure")
    if table and not problems:
        job = build_job(proposal, story, registry, 0, {}, table)
        problems += [f"records for {u.state}: they say nothing at any step of the model; choose another step or 'how'"
                     for u in spec.records if not any(f["state"] == u.state and f.get("record") for f in job["facts"])]  # fmt: skip
    problems += [f"dataset '{d}' does not exist or was rejected" for d in spec.datasets
                 if d not in evidence or evidence[d].kind != "dataset"]  # fmt: skip
    try:
        check_code(proposal.code, MODEL_IMPORTS, {"start", "luck", "step", "failed"}, literals=True)
    except CodeRejected as exc:
        problems.append(f"code: {exc}")
    return problems


def solve(proposal: LifeProposal, job: dict, root: Path, folder: Path, unsafe: bool) -> dict:
    """Write a folder that runs without the engine, and run it."""
    (folder / "data").mkdir(parents=True, exist_ok=True)
    (folder / "model.py").write_text(proposal.code)
    for module in (runner, backward, shader):
        shutil.copy(module.__file__, folder / Path(module.__file__).name)
    save(folder / "spec.json", proposal.spec)
    save(folder / "job.json", job)
    for path in job["data"].values():
        shutil.copy(root / path, folder / path)
    (folder / "result.json").unlink(missing_ok=True)  # an old one must not pass for the new one
    if not (gpu.ready() and on_gpu(folder, unsafe)):
        run_python("backward.py", ["job.json", "result.json"], folder, timeout=SECONDS, unsafe=unsafe, long=True)
    return json.loads((folder / "result.json").read_text())


def on_gpu(folder: Path, unsafe: bool) -> bool:
    """Solve with the GPU. The model runs in the sandbox only; what runs here are the shaders it was turned into."""
    left = ["fits.npz", "plan.npz", "plan.json", "solved-*.npy"]
    try:
        said = run_python("backward.py", ["job.json", "result.json", "plan"], folder, timeout=SECONDS, unsafe=unsafe, long=True)
        if said.strip():
            print(said.strip(), file=sys.stderr)
        if (folder / "plan.json").exists():
            gpu.Gpu().solve(folder)
            run_python("backward.py", ["job.json", "result.json", "solved"], folder, timeout=SECONDS, unsafe=unsafe, long=True)
        return (folder / "result.json").exists()  # without a plan there may still be a result: that the model does not fit
    except SandboxError:
        raise  # the model itself failed, and would again
    except Exception as exc:  # no GPU, or one that gave up: the processor can still do it
        print(f"The GPU could not be used ({type(exc).__name__}: {str(exc)[:200]}); using the processor.", file=sys.stderr)
        return False
    finally:
        for pattern in left:
            for path in folder.glob(pattern):
                path.unlink()


def misses(result: dict) -> dict[str, float]:
    """By how many tolerances the lives that fit typically miss the records, for each state."""
    off = {}
    for f in result["facts"]:
        if f.get("record") and "matched" in f:
            off.setdefault(f["state"], []).append(((f["matched"] - f["value"]) / f["tolerance"]) ** 2)
    return {state: round(math.sqrt(sum(v) / len(v)), 2) for state, v in off.items()}


def blind(version: Version) -> str:
    """Diagnostics for the author and the reviewer, without any verdict on a choice, and without the figures of the records."""
    r = version.result
    tied = {f["state"]: [g for g in r["facts"] if g.get("record") and g["state"] == f["state"]] for f in r["facts"] if f.get("record")}
    shown = {} if not tied else {
        "facts_from_the_records": {s: {
            "count": len(fs), "tolerance": fs[0]["tolerance"],
            "share_within_90_percent_of_lives_simulated_without_them": round(sum(f["low"] <= f["value"] <= f["high"] for f in fs) / len(fs), 2),
        } for s, fs in tied.items()},
        "typical_miss_of_the_lives_that_fit_in_tolerances": misses(r),
    }  # fmt: skip
    return json.dumps(shown | {
        "problem": r["problem"],
        "versions_of_the_unknowns_that_fit_the_real_life": f"{r['fitting']:.0f} of {r['tried']}",
        "facts_against_lives_simulated_without_them": [
            {k: v for k, v in f.items() if k != "matched"} for f in r["facts"] if not f.get("record")
        ],
        "states_with_the_real_choices_q05_q50_q95_by_year": r["spread"],
        "share_of_time_outside_the_grid": r["outside"],
        "largest_gap_between_solver_and_direct_simulation": r["solver_gap"],
        "choices_that_change_nothing": [
            row["name"] for f in r["failures"] for row in f["rows"] if row["kind"] == "decision"
            and max(o["chance"] for o in row["options"]) - min(o["chance"] for o in row["options"]) < 1e-6
        ],
    })  # fmt: skip


def told(story: LifeStory) -> str:
    return story.model_dump_json(exclude={"topics", "questions"})


def propose(story: LifeStory, registry: EvidenceRegistry, llm: LLM, root: Path, budget: Budget, log: Log, number: int,
            previous: Version | None) -> Version:  # fmt: skip
    """Ask for a model and repair it until it passes validation and runs."""
    table = kept(root)
    base = f"The story, sorted:\n{told(story)}\n\n{describe_evidence(registry)}" + (f"\n\n{records.describe(table)}" if table else "")
    more = prompts.RECORDS if table else ""
    if previous:
        base += (
            f"\n\nDiagnostics of version {previous.number}:\n{blind(previous)}\n\nReview:\n{previous.critique.model_dump_json()}\n\n"
            "Revise the model to resolve the review. Also correct anything that breaks the rules you were given."
        )
    broken = False  # a rule was broken or the program crashed: the engine checks the repair, so a smaller model may do it
    proposal, problem, problems = previous.proposal if previous else None, "", []
    for attempt in range(budget.model_repairs + 1):
        if proposal is None:
            proposal = llm.complete("life", prompts.LIFE + more, base, LifeProposal)
            problems = validate(proposal, story, registry, table)
        else:
            rejected = f"\n\nThe current model was rejected:\n{problem}\n\nFix this." if problem else ""
            prompt = f"{base}\n\nCurrent spec:\n{proposal.spec.model_dump_json()}\n\nCurrent code:\n{proposal.code}{rejected}"
            revision = llm.complete("life_revise", prompts.LIFE_REVISE + more, prompt, LifeRevision,
                                    routine=broken and attempt < budget.model_repairs)  # fmt: skip
            try:
                proposal = revision.apply(proposal)
                problems = validate(proposal, story, registry, table)
            except ValueError as exc:
                problems = [p for p in problems if not p.startswith("the revision could not")]
                problems = [f"the revision could not be applied, so nothing changed:\n{explain(exc)}", *problems]
        broken = bool(problems)
        if not problems:
            folder = root / "model" / f"v{number}"
            try:
                result = solve(proposal, build_job(proposal, story, registry, budget.seed, TRIAL, table), root, folder, budget.unsafe)
                version = Version(number, proposal, result, folder)
                if not result["problem"] or attempt == budget.model_repairs:
                    log.event("model_ran", version=number, problem=result["problem"] or "none")
                    return version
                problems = [f"{result['problem']}\nDiagnostics:\n{blind(version)}"]
            except SandboxError as exc:
                problems, broken = [f"the program failed when run:\n{exc}"], True
        problem = "\n".join(f"- {p}" for p in problems)
        log.event("model_rejected", version=number, attempt=attempt, problems=problem[-600:])
    raise LLMError(f"no working model: {problem[-1500:]}")


def review(story: LifeStory, registry: EvidenceRegistry, version: Version, llm: LLM, past: list[Version],
           table: Records | None = None) -> Critique:  # fmt: skip
    earlier = "\n".join(f"v{v.number}: {v.critique.model_dump_json()}" for v in past if v.critique) or "none"
    prompt = (
        f"The story, sorted:\n{told(story)}\n\n{describe_evidence(registry)}\n\n"
        + (f"{records.describe(table)}\n\n" if table else "")
        + f"Model, version {version.number}:\n"
        f"{version.proposal.spec.model_dump_json()}\n\nCode:\n{version.proposal.code}\n\nDiagnostics:\n{blind(version)}\n\n"
        f"Earlier reviews:\n{earlier}"
    )
    return llm.complete("life_critic", prompts.LIFE_CRITIC + (prompts.RECORDS_CRITIC if table else ""), prompt, Critique)


def judge(version: Version | None, notes: list[str]) -> Verdict:
    """Whether the result may be believed at all. Fixed rules, no LLM."""
    if version is None:
        return Verdict(status="insufficient_evidence", reasons=notes or ["No working model could be built."])
    results = [version.result] + ([version.own] if version.own else [])
    blocking = list(dict.fromkeys(r["problem"] for r in results if r["problem"]))
    if version.critique is None:
        blocking.append("The model was never reviewed.")
    else:
        if version.critique.decision == "insufficient":
            blocking.append(f"The reviewer judged the evidence insufficient: {version.critique.main_diagnosis}")
        blocking += [f"Unresolved fatal issue: {i.problem}" for i in version.critique.issues if i.severity == "fatal"]
    for state, share in version.result["outside"].items():
        if share > OFF_GRID:
            blocking.append(f"Lives leave the range the solver covers for {state} {share:.0%} of the time.")
    if blocking:
        return Verdict(status="insufficient_evidence", reasons=blocking)
    open_points = [f"The reviewer still objects: {i.problem}" for i in version.critique.issues if i.severity == "major"]
    spec = version.proposal.spec
    if any(((r.get("search") or {}).get("apart") or 0) > STEADY for r in results):
        open_points.append("Two separate searches for lives like the real one did not agree on the costliest mistake, so the shares are not steady.")
    open_points += [f"No simulated life follows the records of {s} closely: they are typically off by {m:.1f} times what the model allows."
                    for s, m in misses(version.result).items() if m > FOLLOWS]  # fmt: skip
    if not spec.datasets and all(p.kind != "evidence" for p in spec.parameters):
        open_points.append("No number comes from verified evidence. The answer follows from the story and from assumptions.")
    if open_points:
        return Verdict(status="conditional_estimate", reasons=open_points)
    return Verdict(status="estimate", reasons=["All reliability rules passed."])


def look_back(story: LifeStory, registry: EvidenceRegistry, root: Path, llm: LLM, budget: Budget, log: Log) -> Verdict:
    """Build and review a step model, solve it backwards, and write the report."""
    versions: list[Version] = []
    notes = []
    try:
        for number in range(1, budget.model_rounds + 1):
            versions.append(propose(story, registry, llm, root, budget, log, number, versions[-1] if versions else None))
            current = versions[-1]
            current.critique = review(story, registry, current, llm, versions[:-1], kept(root))
            save(current.folder / "critique.json", current.critique)
            log.event("reviewed", version=number, decision=current.critique.decision, issues=len(current.critique.issues))
            if current.critique.decision != "revise":
                break
    except (BudgetExceeded, LLMError) as exc:
        notes.append(f"Modelling stopped early: {exc}")
        log.event("modelling_stopped", reason=str(exc)[:500])
    final = next((v for v in reversed(versions) if v.critique), versions[-1] if versions else None)
    verdict = finish(story, registry, root, final, budget, notes)
    log.event("done", verdict=verdict.status, tokens=llm.used, report=str(root / "lookback.md"))
    return verdict


def finish(story: LifeStory, registry: EvidenceRegistry, root: Path, final: Version | None, budget: Budget, notes: list[str]) -> Verdict:
    """The full run of the chosen model, the verdict and the pages. Needs no model calls."""
    if final:
        table = kept(root)
        job = build_job(final.proposal, story, registry, budget.seed, FINAL, table)
        try:
            final.result = solve(final.proposal, job, root, root / "simulation", budget.unsafe)
            if any(r.get("coarse") for r in (final.result, final.own) if r):  # nothing is wrong but the precision, which costs only time
                job["finer"] = FINER if gpu.ready() else 1
                final.result = solve(final.proposal, job, root, root / "simulation", budget.unsafe)
        except SandboxError as exc:
            notes.append(f"The full run failed, so this shows a smaller trial run: {str(exc)[-200:]}")
        if table:  # what the story alone would have said, to show what the records changed
            job = build_job(final.proposal, story, registry, budget.seed, FINAL | {"map": False} | {k: v for k, v in job.items() if k == "finer"})
            try:
                final.without = solve(final.proposal, job, root, root / "simulation-story-only", budget.unsafe)
            except SandboxError as exc:
                notes.append(f"The run without the records failed, so there is nothing to compare with: {str(exc)[-200:]}")
    verdict = judge(final, notes)
    save(root / "verdict.json", verdict)
    write_report(root, story, registry, final, verdict, notes)
    return verdict
