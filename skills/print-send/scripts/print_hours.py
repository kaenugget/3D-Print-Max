"""Derive independent maintenance meters from closed runs, never from slice predictions."""
import argparse
from datetime import datetime, timezone
from typing import Any

from stock_inputs import Ledger, quantity
from stock_plan import HistoryJob, check_runs, printer_key

Record = dict[str, Any]
CLOSED = {"finished", "ok", "failed", "stopped"}


def configure(actions: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    p = actions.add_parser("hours", help="Show printer hours or start/reset a named maintenance meter")
    p.add_argument("printer")
    p.add_argument("--meter", help="New meter name, e.g. mintion")
    p.add_argument("--interval", type=float, help="Reminder interval in hours")
    p.add_argument("--since", type=float, help="Hours already used at setup")
    p.add_argument("--reset", action="store_true", help="Record replacement and restart this meter")
    p.add_argument("--job", help="Correct a closed tracked job using --hours")
    p.add_argument("--hours", type=float)


def valid_hours(value: object) -> float:
    if not isinstance(value, (int, float)) or not quantity(value):
        raise ValueError("Provide finite nonnegative printing hours")
    return float(value)


def duration(job: HistoryJob) -> tuple[float | None, str]:
    if "print_hours" in job:
        return valid_hours(job["print_hours"]), "reported"
    start, end = job.get("active_epoch"), job.get("finish_epoch")
    if isinstance(start, (float, int)) and isinstance(end, (float, int)) and 0 < start <= end:
        return valid_hours((end - start) / 3600), "elapsed"
    return None, "unknown"


def records(db: Ledger, history: list[HistoryJob], printer: str) -> dict[str, tuple[float | None, str]]:
    check_runs(db, history)
    key = printer_key(printer)
    runs = {j["id"]: duration(j) for j in history
            if j["state"] in CLOSED and printer_key(j["printer"]) == key}
    for ident, event in db["jobs"].items():
        if event["action"] == "log" and printer_key(event["printer"]) == key:
            if ident in runs:
                raise ValueError("Duplicate manual and tracked print ID")
            runs[ident] = (valid_hours(event["hours"]), "reported")
    for correction in db["events"]:
        if correction.get("action") == "hours-correction" and correction["printer"] == key:
            job_id = correction["job"]
            if isinstance(job_id, str) and job_id in runs:
                runs[job_id] = (valid_hours(correction["hours"]), "reported")
    return runs


def summary(db: Ledger, history: list[HistoryJob], printer: str, seconds: float | None = None) -> Record:
    runs = records(db, history, printer)
    meters: Record = {}
    for event in db["events"]:
        if event.get("action") == "hours-meter" and event["printer"] == printer_key(printer):
            name = event["name"]
            if not isinstance(name, str):
                raise ValueError("Invalid meter name")
            meters[name] = event
    result: Record = {}
    for name, meter in meters.items():
        baseline = set(meter["excluded"])
        if not baseline.issubset(runs):
            raise ValueError("Missing maintenance history. Check the saved jobs and shop ledger.")
        ids = runs.keys() - baseline
        used = valid_hours(meter["since"]) + sum(runs[i][0] or 0 for i in sorted(ids))
        missing = sorted(i for i in ids if runs[i][0] is None)
        left = round(valid_hours(meter["interval"]) - used, 8)
        state = "due" if left <= 0 else "unknown" if missing else "tracking"
        if state == "tracking" and seconds is not None and seconds / 3600 >= left:
            state = "due_during_plate"
        result[name] = dict(state=state, used_h=round(used, 4), interval_h=meter["interval"],
                            remaining_h=None if missing else max(0, round(left, 4)),
                            unknown_jobs=missing, started=meter["at"])
    return dict(printer=printer, closed_runs=len(runs),
                estimated_jobs=[i for i, (_, kind) in runs.items() if kind == "elapsed"],
                logged_h=round(sum(h or 0 for h, _ in runs.values()), 4),
                elapsed_estimate_h=round(sum(h or 0 for h, kind in runs.values() if kind == "elapsed"), 4),
                unknown_jobs=[i for i, (h, _) in runs.items() if h is None], meters=result,
                basis="Closed runs only. Elapsed estimates include pauses and reporting delays. No filter sensor.")


def change(a: argparse.Namespace, db: Ledger, history: list[HistoryJob], printer: str) -> bool:
    key = printer_key(printer)
    at = datetime.now(timezone.utc).isoformat()
    if a.job is not None or a.hours is not None:
        if (a.meter is not None or a.reset or a.interval is not None or a.since is not None
                or not any(j["id"] == a.job and j["state"] in CLOSED
                           and printer_key(j["printer"]) == key for j in history)):
            raise ValueError("Use --job ID --hours H for a closed tracked job on this printer")
        event = dict(action="hours-correction", printer=key, at=at, job=a.job, hours=valid_hours(a.hours))
    elif a.meter is not None:
        name = printer_key(a.meter)
        old = summary(db, history, printer)["meters"].get(name)
        if a.reset:
            if not old or a.since is not None or a.interval is not None:
                raise ValueError("Reset an existing meter with --meter NAME --reset only")
            interval, since = old["interval_h"], 0.0
        else:
            if old:
                raise ValueError("Meter already exists. Reset only after replacement.")
            interval = valid_hours(a.interval)
            if interval == 0:
                raise ValueError("Use a positive reminder interval")
            since = valid_hours(a.since if a.since is not None else 0)
        if any(printer_key(j["printer"]) == key and j["state"] in ("active", "reserved") for j in history):
            raise ValueError("Set up or reset meters between jobs")
        event = dict(action="hours-meter", printer=key, name=name, at=at, since=since,
                     interval=interval, excluded=sorted(records(db, history, printer)))
    elif a.reset or a.interval is not None or a.since is not None:
        raise ValueError("Specify --meter NAME")
    else:
        return False
    db["events"].append(event)
    return True
