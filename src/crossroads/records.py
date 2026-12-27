"""A table of dated figures beside a life story: read it, describe it without giving it away, and turn it into facts.

No figure passes through an LLM. The model writer sees what `describe` says and names the columns; code does the rest.
"""

from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np

EMPTY = {"", "-", "–", "na", "n/a", "nan", "none", "null"}
WHOLE_YEAR, WHOLE_MONTH = re.compile(r"\d{4}(\.0)?"), re.compile(r"(\d{4})[-/.](\d{1,2})")
WHOLE_DAY = re.compile(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})([ T].*)?")
CLOSE = 1e-6
COVERED = 0.5  # share of a step that must have figures
CLOSEST = 0.005  # share of its usual size within which no figure is matched more closely: a model is never that exact


class RecordsError(ValueError):
    """The table cannot be read without guessing."""


@dataclass
class Records:
    """Rows in order of time. Each covers the time from `begin` to `end`, in decimal years."""

    begin: np.ndarray
    end: np.ndarray
    columns: dict[str, np.ndarray]


def decimal(day: date) -> float:
    first = date(day.year, 1, 1)
    return day.year + (day - first).days / (date(day.year + 1, 1, 1) - first).days


def span(year: int, month: int | None = None, day: int | None = None) -> tuple[float, float]:
    if day:
        at = date(year, month, day)
        return decimal(at), decimal(at + timedelta(days=1))
    if month:
        if not 1 <= month <= 12:
            raise ValueError
        return year + (month - 1) / 12, year + month / 12
    return float(year), year + 1.0


def when(text: str) -> tuple[float, float]:
    """The time that a date stands for. Raises ValueError for anything that could mean two dates."""
    text = text.strip()
    if WHOLE_YEAR.fullmatch(text):
        return span(int(text[:4]))
    if m := WHOLE_MONTH.fullmatch(text):
        return span(int(m[1]), int(m[2]))
    if m := WHOLE_DAY.fullmatch(text):
        return span(int(m[1]), int(m[2]), int(m[3]))
    raise ValueError


def load(path: Path) -> Records:
    """Read a table with one row for each date. Raises RecordsError with the line at which it does not make sense."""
    text = path.read_text(encoding="utf-8-sig")
    lines = text.splitlines()
    if len(lines) < 2:
        raise RecordsError("the records need a first line with the names of the columns, and at least one row")
    comma = max(",;\t", key=lines[0].count)
    rows = [[cell.strip() for cell in row] for row in csv.reader(lines, delimiter=comma)]
    names, rows = rows[0], [(i, row) for i, row in enumerate(rows[1:], 2) if any(row)]
    if len(set(names)) != len(names) or "" in names:
        raise RecordsError("every column of the records needs a name of its own")
    for i, row in rows:
        if len(row) != len(names):
            raise RecordsError(f"line {i} of the records has {len(row)} cells, the first line has {len(names)}")
    dated, spans = dates(names, rows)
    columns = {}
    for k, name in enumerate(names):
        if k not in dated:
            values = [number(row[k], i, name) for i, row in rows]
            if not all(v is None for v in values):
                columns[name] = np.array([np.nan if v is None else v for v in values])
    if not columns:
        raise RecordsError("the records have no column with figures")
    order = sorted(range(len(rows)), key=lambda k: spans[k])
    begin, end = (np.array([spans[k][j] for k in order]) for j in (0, 1))
    if len(late := np.flatnonzero(begin[1:] < end[:-1] - CLOSE)):
        raise RecordsError(f"two rows of the records cover the same time, near {begin[late[0] + 1]:.2f}; use one row for each date")
    return Records(begin, end, {name: v[order] for name, v in columns.items()})


def dates(names: list[str], rows: list) -> tuple[set[int], list[tuple[float, float]]]:
    """Which columns hold the dates, and the time of each row: columns `year` and `month`, or the first column."""
    lower = [n.lower() for n in names]
    if "year" in lower and "month" in lower:
        columns = [lower.index(n) for n in ("year", "month", "day") if n in lower]
    else:
        columns = [next((k for k, n in enumerate(lower) if n in ("date", "year", "month", "week", "day")), 0)]
    found = []
    for i, row in rows:
        cells = [row[k] for k in columns]
        try:
            found.append(span(*(int(float(c)) for c in cells)) if len(columns) > 1 else when(cells[0]))
        except (ValueError, OverflowError):
            raise RecordsError(
                f"line {i} of the records: {' '.join(cells)!r} is not a date that can be read safely; write 2015-03-31, 2015-03 or 2015"
            ) from None
    if len(columns) == 1 and len(found) > 1 and re.search(r"week", lower[columns[0]]):  # a day that stands for the week it begins
        found = [(begin, begin + 7 / 365.25) for begin, _ in found]
    return set(columns), found


def number(text: str, line: int, name: str) -> float | None:
    if text.lower() in EMPTY:
        return None
    plain = text.replace(" ", "").replace("\u00a0", "")
    if re.fullmatch(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?", plain) and not re.fullmatch(r"[+-]?\d{1,3},\d{3}", plain):
        plain = plain.replace(",", "")
    try:
        value = float(plain)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise RecordsError(f"line {line} of the records: {text!r} in column '{name}' is not a plain number; write it like -1234.5")
    return value


def rhythm(records: Records) -> float:
    """Years from one row to the next, as a rule."""
    return float(np.median(np.diff(records.begin))) if len(records.begin) > 1 else float(records.end[0] - records.begin[0])


def describe(records: Records) -> str:
    """What the model writer may know. Not how a figure moved, or it would be built into the model and then count twice."""
    gaps = int((records.begin[1:] > records.end[:-1] + 1.5 * rhythm(records)).sum())
    lines = [
        f"Records beside the story: {len(records.begin)} rows from {records.begin[0]:.2f} to {records.end[-1]:.2f}, about "
        f"{1 / rhythm(records):.0f} a year, {gaps} longer gaps. Columns, with the figures of 5%, 50% and 95% of all rows together:"
    ]
    for name, v in records.columns.items():
        known = v[np.isfinite(v)]
        low, middle, high = (f"{q:.3g}" for q in np.quantile(known, [0.05, 0.5, 0.95]))
        some = f", missing in {len(v) - len(known)} rows" if len(known) < len(v) else ""
        lines.append(f"- {name}: {low}, {middle}, {high}{some}")
    return "\n".join(lines)


def problems(records: Records | None, uses: list) -> list[str]:
    """What is wrong with how a model ties its states to the records."""
    if records is None:
        return ["there are no records beside this story, so 'records' must be empty"] if uses else []
    found, states = [], [u.state for u in uses]
    if len(set(states)) != len(states):
        found.append("records: name each state once")
    for u in uses:
        if unknown := [c for c in (*u.add, *u.subtract) if c not in records.columns]:
            found.append(f"records for {u.state}: no column {', '.join(unknown)}; choose from {', '.join(records.columns)}")
        if set(u.add) & set(u.subtract):
            found.append(f"records for {u.state}: a column cannot be both added and subtracted")
        steps = np.diff(records.begin)
        if u.how == "sum" and len(steps) and (np.abs(steps / rhythm(records) - 1) > 0.5).mean() > 0.2:
            found.append(f"records for {u.state}: the rows are too irregular for a sum")
    return found


def facts(records: Records, uses: list, times: list[float], until: float) -> list[dict]:
    """Facts for every step of the model for which the records say enough. A state at `t` is matched to the step that ends at `t`."""
    out = []
    for u in uses:
        rows = sum(records.columns[c] for c in u.add) - sum((records.columns[c] for c in u.subtract), np.zeros(len(records.begin)))
        rows, found, every = rows * u.times, [], rhythm(records)  # a row in which one of the columns is missing says nothing
        # A level belongs to the step in which its row ends, an amount to the one that holds the middle of its row
        at = records.end - every / 4 if u.how == "last" else (records.begin + records.end) / 2
        for before, t in zip(times[:-1], times[1:], strict=True):
            if t > until + CLOSE:
                break
            inside = np.isfinite(rows) & (at > before + CLOSE) & (at <= t + CLOSE)
            if u.how == "last":
                inside &= records.end >= (before + t) / 2  # an older one does not stand for the end of the step
            else:
                inside &= records.end - records.begin <= 1.5 * (t - before)  # a year says little about one of its months
            if not inside.any() or (u.how != "last" and inside.sum() * every < COVERED * (t - before)):
                continue
            value = rows[inside][-1] if u.how == "last" else rows[inside].mean()
            if u.how == "sum":
                value *= (t - before) / every  # also right if a row is missing, or lies across two steps
            found.append({"state": u.state, "time": t, "value": float(value), "record": True})
        if found:
            near = max(u.tolerance, CLOSEST * float(np.median(np.abs([f["value"] for f in found]))))
            out += [f | {"tolerance": near} for f in found]
    return out
