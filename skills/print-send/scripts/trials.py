"""Local observations about cooled parts. Never select a preset or approve a job."""

import hashlib
import math
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import printlog
import slices


def configure(sub):
    p = sub.add_parser("trial", help="Recall or record a physical fit, finish or function test")
    p.add_argument("case", nargs="?", help="Reusable test name. Omit to list local names.")
    p.add_argument("--slice", type=Path, help="Actual Bambu sliced plate for comparison")
    p.add_argument("--plate", type=int, default=1)
    p.add_argument("--setup", help="Physical context, e.g. printer, spool lot, orientation, actual hardware")
    p.add_argument(
        "--result", choices=("pass", "fail", "mixed"), help="Save a physical observation. Omit for lookup."
    )
    p.add_argument("--setting", help="Tested parameter name with units, e.g. pocket_diameter_mm")
    p.add_argument("--value", type=float, help="Tested parameter value")
    p.add_argument(
        "--summary", action="store_true", help="Group outcomes by case, setup and filament evidence"
    )
    p.add_argument("--note", help="Observed measurement, method and limitation, without personal details")


def context(a):
    if not a.slice:
        if a.plate != 1 or a.result:
            raise ValueError("Recording requires --slice with the actual plate")
        return {}
    if a.plate < 1 or (not zipfile.is_zipfile(a.slice) and a.plate != 1):
        raise ValueError("Invalid plate")
    return slice_context(slices.inspect(a.slice, a.plate))


def slice_context(doc):
    if doc["errors"]:
        raise ValueError("Inconclusive slice: " + ", ".join(doc["errors"]))
    required = (
        "printer_settings_id",
        "nozzle_diameter",
        "filament_type",
        "filament_colour",
        "layer_height",
        "curr_bed_type",
    )
    missing = [k for k in required if not any(s.strip() for s in doc["settings"].get(k, []))]
    if missing:
        raise ValueError("Missing slice context: " + ", ".join(missing))
    ctx = {key: doc[key] for key in ("settings", "targets", "layer_schedule", "overrides")}
    # Compare the fields we can verify. Keep filenames and raw toolpaths out of the notebook.
    signature = hashlib.sha256(json.dumps(ctx, sort_keys=True, allow_nan=False).encode()).hexdigest()
    filaments = {
        key: doc["settings"].get(key) for key in ("filament_type", "filament_colour", "filament_settings_id")
    }
    return dict(gcode_sha256=doc["sha256"], observed_fields_sha256=signature, filaments=filaments)


def summary(records, case=None, current=None, setup=None):
    grouped = {}
    for r in records:
        if case and r["case"] != case.strip().casefold():
            continue
        key = (r["case"], r["setup"], r["observed_fields_sha256"], r.get("setting"), r.get("value"))
        g = grouped.setdefault(
            key,
            dict(
                case=r["case"],
                setup=r["setup"],
                filaments=r.get("filaments"),
                observed_fields_sha256=key[2],
                setting=key[3],
                value=key[4],
                passed=0,
                failed=0,
                mixed=0,
            ),
        )
        g[{"pass": "passed", "fail": "failed", "mixed": "mixed"}[r["result"]]] += 1
    for g in grouped.values():
        same = bool(
            current
            and setup
            and current["observed_fields_sha256"] == g["observed_fields_sha256"]
            and setup.strip() == g["setup"]
        )
        g["context_matches"] = same
        if g["failed"] or g["mixed"]:
            g["action"] = "Review failures before reuse"
        elif same and g["passed"] >= 2 and g["setting"]:
            g["action"] = "Candidate for a repeat trial"
        else:
            g["action"] = "Retest in context"
    return dict(
        groups=list(grouped.values()),
        notice="Counts are owner observations, not independent evidence or automatic preset changes. Legacy records may lack filament labels.",
    )


def recall_slice(case, setup, doc):
    """Return counts for a named case without exposing notebook text."""
    if not case.strip() or (setup is not None and not setup.strip()):
        raise ValueError("Supply a nonempty case and setup")
    path = Path(printlog.HOME) / "trials.json"
    records = json.loads(path.read_text()) if path.exists() else []
    return summary(records,case,slice_context(doc),setup)


def run(a):
    if (a.setting is None) != (a.value is None) or (
        a.setting is not None and (not a.result or not a.setting.strip() or not math.isfinite(a.value))
    ):
        raise ValueError("Record --setting and finite --value with a physical result")
    if a.summary and a.result:
        raise ValueError("Summary is read-only")
    path = Path(printlog.HOME) / "trials.json"
    if any(
        v is not None and (not v.strip() or len(v) > limit)
        for v, limit in ((a.case, 120), (a.note, 1000), (a.setup, 300))
    ):
        raise ValueError("Use a nonempty case (120 characters), setup (300) and note (1000) when supplied")
    if not a.case and (a.slice or a.setup or a.result or a.note or a.plate != 1):
        raise ValueError("Provide a test name")
    if a.result and not (a.setup and a.note):
        raise ValueError("Saving a test requires --setup and --note")
    if a.note and not a.result:
        raise ValueError("Specify --result to save a note")
    info = context(a)
    with printlog.locked():
        records = json.loads(path.read_text()) if path.exists() else []
        if a.summary:
            return summary(records, a.case, info, a.setup)
        if not a.case:
            return dict(cases=sorted(set(r["case"] for r in records)))
        key = a.case.strip().casefold()
        if a.result:
            record = dict(
                case=key,
                at=datetime.now(timezone.utc).isoformat(),
                setup=a.setup.strip(),
                result=a.result,
                setting=a.setting,
                value=a.value,
                note=a.note.strip(),
                **info,
            )
            records.append(record)
            printlog.atomic(path, json.dumps(records, indent=2, allow_nan=False) + "\n")
            return dict(recorded=record)
    results = []
    for r in reversed(records):
        if r["case"] != key:
            continue
        comparison = "context missing"
        if info and a.setup:
            if r["setup"] != a.setup.strip() or info["observed_fields_sha256"] != r["observed_fields_sha256"]:
                comparison = "changed setup or slice fields"
            elif info["gcode_sha256"] == r["gcode_sha256"]:
                comparison = "same G-code and declared setup"
            else:
                comparison = "same observed fields, different G-code"
        results.append(dict(**r, comparison=comparison))
    return dict(
        observations=results,
        learning=summary(records, key, info, a.setup)["groups"],
        notice="Historical observations only. Recheck geometry, actual spool, process and use. No automatic approval.",
    )
