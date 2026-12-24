"""Read the same local notebook from any client, without copying history into skills."""

import hashlib
import json
from pathlib import Path

import onboarding
import owner
import printlog
import trials


def configure(sub):
    p = sub.add_parser("memory", help="Check shared local history and recall selected measurements")
    p.add_argument("--list", action="store_true", help="Include local spool, hardware and case labels")
    p.add_argument("--spool", help="Recall a spool by local name and recheck its calibration context")
    p.add_argument("--hardware", help="Recall the measurement for one local hardware label")
    p.add_argument("--case", help="Recall grouped physical results for a named test")


def read(name, default):
    path = Path(printlog.HOME) / name
    result = json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    if not isinstance(result, type(default)):
        raise TypeError("Invalid notebook format in " + name)
    return result


def summary(a):
    profile = owner.read()
    spools = read("spools.json", {})
    measurements = read("trials.json", [])
    requirements = read("design-requirements.json", {})
    cases = sorted({t["case"] for t in measurements} | set(requirements))
    hardware = profile["hardware"]
    counts = {
        "spools": len(spools),
        "hardware": len(hardware),
        "trials": len(measurements),
        "presets": len(read("preferences.json", [])),
        "physical_reviews": len(read("physical-reviews.json", {})),
        "logged_events": len(printlog.read()),
    }
    result = {
        "local_store": hashlib.sha256(str(Path(printlog.HOME).resolve()).encode()).hexdigest()[:16],
        "mode": profile["mode"],
        "counts": counts,
        "scope": "Local observations. Recheck setup and physical spools before reuse. No print approval carries over.",
    }
    if a.list:
        result["labels"] = {"spools": sorted(spools), "hardware": sorted(hardware), "cases": cases}
    if a.hardware:
        if a.hardware not in hardware:
            raise ValueError("Unknown hardware. Check memory --list.")
        result["hardware"] = hardware[a.hardware]
    if a.case:
        groups = trials.summary(measurements, case=a.case)["groups"]
        if a.case.strip().casefold() in requirements:
            result["requirements"] = requirements[a.case.strip().casefold()][-1]
        elif not groups:
            raise ValueError("Unknown trial. Check memory --list.")
        result["trials"] = [
            {
                k: g[k]
                for k in (
                    "setting",
                    "value",
                    "passed",
                    "mixed",
                    "failed",
                    "observed_fields_sha256",
                    "action",
                )
            }
            for g in groups
        ]
    if a.spool:
        if a.spool not in spools:
            raise ValueError("Unknown spool. Check memory --list.")
        entry = spools[a.spool]
        fields = entry["setup"]
        plan = onboarding.plan(entry, onboarding.resolve(fields))
        result["spool"] = {
            k: fields[k] for k in ("material", "colour", "model", "nozzle", "slot", "condition")
        }
        result["spool"].update(
            {k: plan[k] for k in ("owner_reported_settings", "next_test", "historical_results", "holds")}
        )
        selected = plan["selected"]
        result["spool"]["preset"] = (
            {k: selected[k] for k in ("preset", "temperatures", "reason")} if selected else None
        )
        result["spool"]["context_matches"] = plan["context_id"] == entry["context_id"]
    return result
