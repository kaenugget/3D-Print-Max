"""Read-only roll allocation and startup estimates for an upcoming print."""

from collections.abc import Mapping
from statistics import median
from typing import NotRequired, TypedDict

import profiles
from stock_inputs import Extrusion, Ledger, Roll, slot_key, valid_weights


class RollEstimate(TypedDict):
    roll: str
    slot: str
    tool: str
    remaining_g: float
    slice_g: float
    extra_g: float
    reserve_g: float
    after_g: float
    margin_g: float
    last_weighed: NotRequired[str | None]
    confidence: str
    samples: int
    context: list[str]
    backup_candidates: list[str]


class StockPlan(TypedDict):
    tracked: bool
    rolls: list[RollEstimate]
    holds: list[str]
    notice: NotRequired[str]


class HistoryJob(TypedDict):
    active_epoch: NotRequired[float]
    finish_epoch: NotRequired[float]
    print_hours: NotRequired[float]
    run: NotRequired[str | None]
    sources: NotRequired[list[str]]
    id: str
    finished_at: NotRequired[str]
    through_layer: NotRequired[int]
    layer_e: NotRequired[dict[str, dict[str, float]]]
    extrusion: NotRequired[Extrusion]
    printer: str
    state: str
    inventory: NotRequired[StockPlan]


class SliceWeights(TypedDict, total=False):
    filament_grams: list[float]
    first_tool: dict[str, int | str] | None


def printer_key(name: str) -> str:
    key = " ".join(name.split()).casefold()
    if not key:
        raise ValueError("Printer name cannot be blank")
    return key


def resolve_printer(db: Ledger, history: list[HistoryJob], name: str) -> str:
    """Keep the unique stored spelling, never merge conflicting device records."""
    key = printer_key(name)
    labels = set(db.get("printers", {})) | set(db.get("slots", {}))
    labels.update(job["printer"] for job in history)
    matches = [label for label in labels if printer_key(label) == key]
    if len(matches) > 1:
        raise ValueError("Ambiguous printer names. Check registered printers, roll slots and job history "
                         "and resolve duplicate labels before proceeding.")
    return matches[0] if matches else " ".join(name.split())


def busy(history: list[HistoryJob]) -> set[str]:
    return {
        row["roll"]
        for job in history
        if job["state"] in ("reserved", "active")
        if "inventory" in job
        for row in job["inventory"].get("rolls", [])
    }


def startup_samples(db: Ledger, key: str, context: list[str]) -> list[float]:
    """Only completed single-tool receipts can attribute extra use to this roll."""
    samples: list[float] = []
    for event in reversed(db["jobs"].values()):
        actual = event.get("actual", {})
        if (event.get("context") == context and key in actual
                and event.get("result") in ("ok", "finished")):
            samples.append(actual[key] - event["slice"][key])
            if len(samples) == 10:
                break
    return samples


def backup_candidates(db: Ledger, roll: Roll, unavailable: set[str | None],
                      grams: float, extra: float) -> list[str]:
    return [
        key for key, spare in db["spools"].items()
        if key not in unavailable
        and spare.get("confidence") != "uncertain"
        and spare["material"].casefold() == roll["material"].casefold()
        and profiles.colour(spare["colour"]) == profiles.colour(roll["colour"])
        and spare["remaining_g"] >= grams + max(extra, spare.get("startup_g", 0))
        + spare.get("reserve_g", 20)
    ]


def plan(db: Ledger, printer: str, nozzle: float, routes: Mapping[str, Mapping[str, str]],
         gui: SliceWeights, flow: str, history: list[HistoryJob]) -> StockPlan:
    printer = resolve_printer(db, history, printer)
    slots = db.get("slots", {}).get(printer)
    if slots is None:
        return dict(tracked=False, rolls=[], holds=[])
    holds: list[str] = []
    rows: list[RollEstimate] = []
    weighed = {event["id"]: event["at"] for event in db.get("events", [])
               if event.get("action") == "weigh" and isinstance(event.get("id"), str)
               and isinstance(event.get("at"), str)}
    weights = gui.get("filament_grams") or []
    if not valid_weights(weights, set(routes)):
        return dict(
            tracked=True, rolls=[], holds=["Unresolved per-tool sliced weights"]
        )
    first = str((gui.get("first_tool") or {}).get("tool"))
    if first not in routes:
        if len(routes) == 1:
            first = next(iter(routes))
        else:
            holds.append("Unknown starting tool")
    allocated = busy(history)
    routed = {slots.get(slot_key(r["slot"])) for r in routes.values()}
    for t, route in routes.items():
        slot = slot_key(route["slot"])
        key = slots.get(slot)
        if not key:
            holds.append(f"{slot} has no assigned roll")
            continue
        s = db["spools"][key]
        grams = weights[int(t)]
        if key in allocated or any(row["roll"] == key for row in rows):
            holds.append(f"{key} already allocated")
        if s.get("confidence") == "uncertain":
            holds.append(f"Weigh {key} after interrupted or untracked use")
        if s["material"].casefold() != route["material"].casefold() or profiles.colour(
            s["colour"]
        ) != profiles.colour(route["colour"]):
            holds.append(f"{key} material or colour mismatch")
        context = [printer, str(nozzle), s["material"].casefold(), s["colour"].casefold(), flow]
        samples = startup_samples(db, key, context) if len(routes) == 1 else []
        learned = max(0, median(samples)) if len(samples) >= 3 else 0
        extra = max(s["startup_g"] if t == first else 0, learned)
        left = round(s["remaining_g"] - grams - extra, 6)
        margin = round(left - s["reserve_g"], 6)
        if margin < 0:
            holds.append(f"{key} short by {-margin:g} g including reserve")
        backups = backup_candidates(db, s, routed | allocated, grams, extra)
        rows.append(
            dict(
                roll=key,
                slot=slot,
                tool=t,
                remaining_g=s["remaining_g"],
                last_weighed=str(weighed[key]) if key in weighed else None,
                slice_g=grams,
                extra_g=extra,
                reserve_g=s["reserve_g"],
                after_g=left,
                margin_g=margin,
                confidence=s.get("confidence", "declared"),
                samples=len(samples),
                context=context,
                backup_candidates=backups,
            )
        )
    return dict(
        tracked=True,
        rolls=rows,
        holds=holds,
        notice="Reserve stays on the roll. Extra is a supplied or learned allowance. Verify actual rolls and backup settings.",
    )

def run_key(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Use a verified Device run ID or full start timestamp")
    return " ".join(value.split()).casefold()


def check_runs(db: Ledger, history: list[HistoryJob], printer: str | None = None,
               run: str | None = None) -> None:
    """A physical run belongs to one printer and one job, regardless of thread."""
    seen: dict[tuple[str, str], str] = {}

    def claim(machine: str, token: str | None, job: str) -> None:
        if token is None:
            return
        key = (printer_key(machine), run_key(token))
        if key in seen:
            raise ValueError(f"Device run already recorded as job {seen[key]}. "
                             "Use shop runs to check the original. Do not resend or log again.")
        seen[key] = job

    for row in history:
        claim(row["printer"], row.get("run"), row["id"])
    for ident, event in db["jobs"].items():
        if event["action"] == "log":
            claim(event["printer"], event.get("run"), ident)
    if printer is not None:
        claim(printer, run, "new")


def plate_sources(labels: list[str], run: str | None) -> list[str]:
    if labels and run is None:
        raise ValueError("For a shared plate supply --run with the verified Device run ID or full start timestamp")
    clean = [" ".join(label.split()) for label in labels]
    if any(not label or len(label) > 100 for label in clean):
        raise ValueError("Use short local source labels")
    return list(dict.fromkeys(clean))
