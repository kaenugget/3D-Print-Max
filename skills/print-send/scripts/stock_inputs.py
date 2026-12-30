"""Validate persisted roll data and slicer weights before making stock decisions."""

from datetime import datetime
import json
from math import isfinite
from pathlib import Path
from typing import Literal, NotRequired, TypedDict, cast


class Roll(TypedDict):
    material: str
    colour: str
    remaining_g: float
    per_kg: float
    reserve_g: NotRequired[float]
    startup_g: NotRequired[float]
    tare_g: NotRequired[float]
    confidence: NotRequired[Literal["declared", "estimated", "measured", "uncertain"]]
    latest: NotRequired[str | None]
    logged_usage_g: NotRequired[float]


class Extrusion(TypedDict, total=False):
    startup_positive_e_mm: dict[str, float]
    labelled_mm: dict[str, dict[str, float]]


class UsageRecord(TypedDict):
    hours: NotRequired[float]
    run: NotRequired[str | None]
    sources: NotRequired[list[str]]
    id: NotRequired[str]
    action: str
    at: str
    printer: NotRequired[str]
    before: NotRequired[dict[str, float]]
    rates: NotRequired[dict[str, float]]
    evidence: NotRequired[Extrusion]
    through_layer: NotRequired[int]
    partial_estimate: NotRequired[str]
    used: dict[str, float]
    actual: NotRequired[dict[str, float]]
    slice: NotRequired[dict[str, float]]
    context: NotRequired[list[str] | None]
    result: str


class Ledger(TypedDict):
    spools: dict[str, Roll]
    printers: dict[str, dict[str, object]]
    jobs: dict[str, UsageRecord]
    events: list[dict[str, object]]
    slots: NotRequired[dict[str, dict[str, str]]]


def slot_key(label: str) -> str:
    if not isinstance(label, str) or not label.strip():
        raise ValueError("Missing filament slot")
    return label.strip().upper()


def quantity(value: object) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and 0 <= value <= 1e8 and isfinite(value))


def valid_weights(weights: object, tools: set[str]) -> bool:
    """Require exactly one mapping for every positive weight, allowing unused tools."""
    return (isinstance(weights, list) and bool(tools)
            and all(quantity(g) for g in weights)
            and {str(i) for i, g in enumerate(weights) if g > 0} == tools)


def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON field. Check the saved records before continuing.")
    return record


def read_ledger(path: Path) -> Ledger:
    if not path.exists():
        return Ledger(spools={}, printers={}, jobs={}, events=[])
    db = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if isinstance(db, dict):
        normalize_slots(db.get("slots"))
    return validate_ledger(db)


def normalize_slots(slots: object) -> None:
    """Trim and uppercase legacy labels in memory unless two would become the same slot."""
    if not isinstance(slots, dict):
        return
    for printer, mapping in slots.items():
        if not isinstance(mapping, dict):
            continue
        clean: dict[str, object] = {}
        for label, roll in mapping.items():
            if not label.strip():
                raise ValueError(f"Blank slot on printer {printer!r}. Verify physical slot assignments.")
            key = slot_key(label)
            if key in clean:
                raise ValueError(f"Ambiguous slot {key!r} on printer {printer!r}. Verify physical slot assignments.")
            clean[key] = roll
        slots[printer] = clean


def validate_ledger(db: object) -> Ledger:
    """Check a whole ledger, both when read and before it replaces the saved copy."""
    if (not isinstance(db, dict) or not isinstance(db.get("events"), list)
            or not all(isinstance(db.get(k), dict) for k in ("spools", "printers", "jobs"))
            or not isinstance(db.get("slots", {}), dict)):
        raise ValueError("Invalid shop ledger. Restore a verified backup.")
    for roll in db["spools"].values():
        if (not isinstance(roll, dict)
                or not all(isinstance(roll.get(k), str) and roll[k].strip() for k in ("material", "colour"))
                or not all(quantity(roll.get(k)) for k in ("remaining_g", "per_kg"))
                or not all(quantity(roll[k]) for k in ("reserve_g", "startup_g", "tare_g") if k in roll)
                or roll.get("confidence", "declared") not in ("declared", "measured", "estimated", "uncertain")):
            raise ValueError("Invalid roll data. Check stock, allowances and confidence before continuing.")
    assigned: set[str] = set()
    for printer, slots in db.get("slots", {}).items():
        if not isinstance(slots, dict):
            raise ValueError(f"Invalid slot table on printer {printer!r}")
        for label, key in slots.items():
            where = f"slot {label!r} on printer {printer!r}. Verify physical slot assignments."
            if label != slot_key(label) or not isinstance(key, str) or key in assigned:
                raise ValueError("Ambiguous slot or duplicate roll at " + where)
            roll = db["spools"].get(key)
            if not roll or not {"reserve_g", "startup_g"} <= roll.keys():
                raise ValueError("Missing roll or allowances at " + where)
            assigned.add(key)
    if not all(isinstance(item, dict) for item in db["printers"].values()):
        raise ValueError("Invalid printer record")
    for event in db["jobs"].values():
        if (not isinstance(event, dict) or "used" not in event
                or not timestamp(event.get("at"))
                or not all(isinstance(event.get(field), str) and event[field].strip()
                           for field in ("action", "result"))):
            raise ValueError("Invalid usage record")
        for field in ("used", "slice", "actual"):
            values = event.get(field, {})
            if not isinstance(values, dict) or any(
                k not in db["spools"] or not quantity(g) for k, g in values.items()
            ):
                raise ValueError("Invalid recorded filament weight")
        if not event.get("actual", {}).keys() <= event.get("slice", {}).keys():
            raise ValueError("Measured usage is missing its sliced weight")
    if not all(isinstance(item, dict) for item in db["events"]):
        raise ValueError("Invalid stock event")
    return cast(Ledger, db)


LIVE = ("reserved", "active")
ENDED = ("ok", "finished", "failed", "stopped")


def validate_history(history: object) -> None:
    """An unknown state, duplicate ID or damaged roll row cannot safely establish availability."""
    seen: set[str] = set()
    if not isinstance(history, list):
        raise ValueError("Invalid job history")
    for index, job in enumerate(history):
        where = f"at history index {index}"
        if not isinstance(job, dict):
            raise ValueError(f"Invalid job record {where}")
        key, printer = job.get("id"), job.get("printer")
        if (not isinstance(key, str) or not key.strip() or key in seen
                or not isinstance(printer, str) or not printer.strip()
                or job.get("state") not in ("hold", "ready", "never-sent", *LIVE, *ENDED)):
            raise ValueError(f"Invalid job identity or state {where}. Verify active jobs before proceeding.")
        seen.add(key)
        problem = job_problem(job)
        if problem:
            raise ValueError(f"Invalid job {problem} {where}. Verify active jobs and rolls before proceeding.")


def job_problem(job: dict[str, object]) -> str | None:
    """Name the first damaged stock field. Older jobs may have no inventory record at all."""
    sent = job["state"] in (*LIVE, *ENDED)
    if "inventory" in job:
        stock = job["inventory"]
        if not isinstance(stock, dict) or not isinstance(stock.get("tracked", True), bool):
            return "inventory"
        rows = stock.get("rolls", [])
        if (not isinstance(rows, list) or (stock.get("tracked") is False and rows)
                or (sent and stock.get("tracked") is True and not rows)):
            return "inventory rolls"
        problem = rows_problem(rows, sent)
        if problem:
            return problem
    if "finished_at" in job and not timestamp(job["finished_at"]):
        return "finished_at"
    through = job.get("through_layer", 0)
    if not isinstance(through, int) or isinstance(through, bool) or through < 0:
        return "through_layer"
    tools = job.get("layer_e", {})
    if not isinstance(tools, dict):
        return "layer_e"
    for tool, layers in tools.items():
        if (not number_label(tool) or not isinstance(layers, dict)
                or not all(number_label(n) and quantity(e) for n, e in layers.items())):
            return "layer_e"
    return None


def rows_problem(rows: list[object], sent: bool) -> str | None:
    used: dict[str, set[str]] = {"tool": set(), "slot": set(), "roll": set()}
    for number, row in enumerate(rows):
        if not isinstance(row, dict):
            return f"roll row {number}"
        for field, taken in used.items():
            value = row.get(field)
            if not isinstance(value, str) or not value.strip() or (field == "tool" and not number_label(value)):
                return f"{field} in roll row {number}"
            value = slot_key(value) if field == "slot" else value
            # A held preflight may record the conflict it was held for. A sent job cannot.
            if sent and value in taken:
                return f"duplicate {field} in roll row {number}"
            taken.add(value)
        for field in ("remaining_g", "slice_g", "extra_g", "reserve_g"):
            if not quantity(row.get(field)):
                return f"{field} in roll row {number}"
        for field in ("after_g", "margin_g"):
            value = row.get(field)
            # A shortage is negative, so check these for size only.
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not abs(value) <= 1e9:
                return f"{field} in roll row {number}"
        if not isinstance(row.get("context"), list):
            return f"context in roll row {number}"
    return None


def number_label(value: object) -> bool:
    return isinstance(value, str) and value.isascii() and value.isdigit()


def timestamp(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True
