"""Versioned owner design goals, physical test plans and first-article checks."""

import hashlib
import json
import re
from pathlib import Path

import geometry
import lessons
import printlog
import profiles

TASKS = {
    "travel": "Cool the joint. Stop if fused. Record actual travel both ways, binding and whether it stays captive after cycling.",
    "insertion": "Try seating straight and at each intended orientation. Record catches, depth and insertion force separately.",
    "play": "With the joint fully seated, measure lateral movement in mm. Repeat after cycling.",
    "release": "Measure release force along the intended axis and note any sticking or damage.",
    "grip": "Check retention during normal use over repeated cycles. Record slip and grip setting.",
    "load": "On a supported bench, record the intended load, duration, initial deflection and residual sag after unloading. Stop at damage.",
    "magnet": "Check both polarities and full seating. Repeat engagement and record any loosening.",
    "opacity": "Check the thinnest strokes and backing visibility under normal light after cooling.",
    "adhesion": "Check corners, first-layer contact and lift after cooling.",
    "plate": "Inspect a centre and an edge copy. Count usable pieces and note any inconsistent surfaces or fits.",
}
PATTERNS = (
    (r"print(?:ed)?[ _-]*in[ _-]*place|hinge|captive|articulated|\bflexi\b", ("travel", "play")),
    (
        r"magnet|connector|socket|plug|snap|friction|cap\b|sleeve",
        ("insertion", "play", "release"),
    ),
    (r"magnet", ("magnet", "slow-pull", "fast-pull")),
    (r"grip|sleeve", ("grip",)),
    (r"rail|drawer|bracket|load|sag|shelf|mount", ("load",)),
    (r"logo|artwork|coaster|bookmark|inlay", ("opacity",)),
    (r"support", ("supports",)),
    (r"texture|fuzzy", ("texture",)),
)


def configure(sub):
    p = sub.add_parser(
        "requirements", help="Show or revise private design requirements"
    )
    p.add_argument("case")
    p.add_argument(
        "--require", action="append", default=[], metavar="FEATURE=CRITERION"
    )
    p.add_argument("--min-colour", action="append", default=[], metavar="ROLE=MM")
    p.add_argument("--reason", help="Why the owner chose or changed these constraints")
    p = sub.add_parser(
        "test-plan", help="Plan separate checks on a cooled functional sample"
    )
    p.add_argument("case")
    p.add_argument("--feature", action="append", choices=lessons.QUESTIONS, default=[])


def normal(text):
    name = text.strip().casefold()
    if not name or len(name) > 160:
        raise ValueError("Give a stable design name of 1–160 characters")
    return name


def file():
    return Path(printlog.HOME) / "design-requirements.json"


def revisions(case):
    return (
        json.loads(file().read_text()).get(normal(case), []) if file().exists() else []
    )


def current(case):
    entries = revisions(case)
    return entries[-1] if entries else {}


def run(a):
    case = normal(a.case)
    with printlog.locked():
        if a.cmd == "test-plan":
            return test_plan(case, a.feature, current(case))
        history = revisions(case)
        if a.require or a.min_colour or a.reason:
            why = (a.reason or "").strip()
            if not 0 < len(why) <= 600 or not (a.require or a.min_colour):
                raise ValueError(
                    "Provide the owner's --reason and at least one constraint"
                )
            previous = current(case)
            rules = dict(previous.get("checks", {}))
            minima = dict(previous.get("min_colour", {}))
            seen = set()
            for entry in a.require:
                key, _, value = entry.partition("=")
                if (
                    key not in lessons.QUESTIONS
                    or key in seen
                    or not 0 < len(value.strip()) <= 500
                ):
                    raise ValueError(
                        "Use unique FEATURE=criterion entries from printmax review --help"
                    )
                rules[key] = value.strip()
                seen.add(key)
            seen.clear()
            for entry in a.min_colour:
                key, _, value = entry.partition("=")
                key, mm = normal(key), float(value)
                if not 0 < mm <= 5000 or key in seen:
                    raise ValueError("Provide a positive mm threshold once per region")
                minima[key] = mm
                seen.add(key)
                rules.setdefault("opacity", lessons.QUESTIONS["opacity"])
            history.append(
                {
                    "revision": len(history) + 1,
                    "at": printlog.now(),
                    "reason": why,
                    "checks": rules,
                    "min_colour": minima,
                }
            )
            book = json.loads(file().read_text()) if file().exists() else {}
            book[case] = history
            printlog.atomic(file(), json.dumps(book))
        return {
            "case": case,
            "current": history[-1] if history else {},
            "history": history,
        }


def test_plan(case, features, saved, *, infer=True):
    checks = list(features) + list(saved.get("checks", {}))
    for pattern, extra in PATTERNS if infer else ():
        if re.search(pattern, case, re.IGNORECASE):
            checks.extend(extra)
    return {
        "case": case,
        "reason": saved.get("reason"),
        "minimum_colour_mm": saved.get("min_colour", {}),
        "control": "Keep mating walls, orientation, material and texture representative. Change one variable and repeat on the final part.",
        "tests": [
            {
                "feature": k,
                "procedure": TASKS.get(k, lessons.QUESTIONS[k]),
                "owner_criterion": saved.get("checks", {}).get(k),
                "record": f"--check {k}=RESULT",
            }
            for k in dict.fromkeys(checks or ["function"])
        ],
        "limits": "Record measured values in the owner note. Unknown is valid. This is a test plan only.",
    }


def regions(report):
    result = []
    for pt in report["artwork"]:
        route = pt.get("observed") or {}
        result.append(
            {
                "role": pt["role"],
                "location": pt["xy"],
                "coverage": "present" if "tool" in pt else "unverified",
                "slot": pt["expected_slot"],
                "colour": pt["expected_colour"],
                "observed_slot": route.get("slot"),
                "observed_colour": route.get("slice_colour"),
                "assignment": {"mismatch": "wrong", "unassessed": "unknown"}.get(
                    pt["status"], "match"
                )
                if not pt.get("depth")
                else "match",
                "minimum_mm": pt["min_mm"],
                "measured_mm": pt.get("depth", {}).get("assigned_mm"),
                "depth": {"match": "meets target", "thin": "thin"}.get(
                    pt["status"], "unknown"
                ),
            }
        )
    for r in report.get("proof", {}).get("checks", []):
        route = report["routes"].get(str(r["tool"]), {})
        correct = (
            r["slot"].strip().upper() == route.get("slot", "").strip().upper()
            and r["colour"] == route.get("colour")
            and route.get("slice_colour")
            and profiles.colour(route["slice_colour"]) == r["colour"]
        )
        wrong = r["wrong_or_missing"]
        if r["wrong_tool"] or (route.get("slice_colour") and not correct):
            assignment = "wrong"
        elif correct and r["cells"] > wrong:
            assignment = "match"
        else:
            assignment = "unknown"
        coverage = (
            "missing"
            if r["no_path"]
            else ("unverified" if not r["cells"] or r["ambiguous"] else "present")
        )
        result.append(
            {
                "role": r["role"],
                "slot": r["slot"],
                "colour": r["colour"],
                "observed_slot": route.get("slot"),
                "observed_colour": route.get("slice_colour"),
                "assignment": assignment,
                "coverage": coverage,
                "missing_cells": r["no_path"],
                "ambiguous_cells": r["ambiguous"],
                "wrong_cells": r["wrong_tool"],
                "minimum_mm": r["min_mm"],
                "cells": r["cells"],
                "wrong_or_missing": wrong,
                "thin_cells": r["thin"],
                "depth": "thin"
                if r["thin"]
                else "unknown"
                if wrong or not r["cells"] or not correct
                else "meets target",
            }
        )
    return result


def shapes(project):
    """Compare whole printable instances allowing XY translation and repeated copies."""
    groups = {}
    for name, points, faces in geometry.parts(project):
        groups.setdefault(name.split("/")[0], []).append((points, faces))
    result = []
    for parts in groups.values():
        origin = parts[0][0][0]
        h = hashlib.sha256()
        for points, faces in parts:
            coords = [
                (round(x - origin[0], 6), round(y - origin[1], 6), round(z, 6))
                for x, y, z in points
            ]
            h.update(str((coords, faces)).encode())
        result.append(h.hexdigest())
    return sorted(set(result))


def physical(job):
    _, notes = lessons.notebook()
    events = notes.get(job["id"], [])
    record = lessons.record(job, events)
    return (
        job["state"] in ("finished", "ok")
        and (record.get("usable") or 0) == sum(job.get("items", {}).values()) > 0
        and not record["pending"]
        and all(x["result"] == "pass" for x in record["checks"].values())
        and record.get("clean") != "no"
    )


def check_batch(job, history):
    sample = job.get("sample")
    if not sample:
        return []
    source = next((j for j in history if j["id"] == sample), None)
    if not source or not physical(source):
        return ["sample-needs-owner-pass"]
    if (
        not job.get("setup")
        or not job.get("process")
        or not job.get("shapes")
        or any(
            source.get(k) != job.get(k)
            for k in ("case", "setup", "printer", "process", "shapes", "constraints")
        )
        or not set(lessons.prompts(job)) - {"plate"} <= set(lessons.prompts(source))
    ):
        return ["sample-setup-changed"]
    parent = source
    visited = set()
    while parent.get("sample"):
        if parent["id"] in visited:
            return ["invalid-sample-history"]
        visited.add(parent["id"])
        parent = next((j for j in history if j["id"] == parent["sample"]), None)
        if not parent or not physical(parent):
            return ["sample-ancestor-needs-owner-pass"]
    if parent.get("stage") != "pilot":
        return ["sample-stage-unverified"]
    if source.get("stage") == "pilot":
        for old in history:
            if (
                old.get("sample") == source["id"]
                and old["state"] in ("finished", "ok")
                and old["sha"] == job["sha"]
            ):
                return ["review-first-plate-before-repeat"]
    if source.get("stage") not in ("pilot", "first-plate", "repeat"):
        return ["sample-stage-unverified"]
    if source.get("stage") != "pilot" and source["sha"] != job["sha"]:
        return ["representative-plate-changed"]
    if (
        source.get("stage") != "pilot"
        and source.get("items") != job.get("items")
        and job.get("items")
    ):
        return ["plate-quantity-changed"]
    return []


def bind(a, job, report, history):
    case = job["case"]
    saved = current(case)
    report["regions"] = regions(report)
    job.update(constraints=saved, sample=a.sample, batch_size=a.batch_size)
    issues = report["issues"]
    for role, mm in saved.get("min_colour", {}).items():
        matches = [r for r in report["regions"] if normal(r["role"]) == role]
        if not matches or any(r["minimum_mm"] < mm for r in matches):
            issues.append("saved-colour-requirement")
    if not issues and any(
        r["assignment"] != "match"
        or r["coverage"] != "present"
        or r["depth"] != "meets target"
        for r in report["regions"]
    ):
        issues.append("region-needs-review")
    stage = "single"
    batch = bool(
        a.batch_size or a.pilot or a.sample or "batch" in job["requirements"]["goals"]
    )
    if (
        not batch
        and a.case
        and any(
            old.get("case") == case
            and old.get("stage") in ("pilot", "first-plate", "repeat")
            and old["printer"] == job["printer"]
            and old.get("setup") == job["setup"]
            and old.get("state") in ("ok", "finished")
            for old in history
        )
    ):
        # A single replacement is still possible. Never downgrade a batch to an unguarded repeat.
        stage = "single-replacement"
    if batch:
        if not a.batch_size or a.batch_size < 2 or not a.case or not job["setup"]:
            issues.append("batch-needs-size-case-setup")
        if not (a.sample or a.pilot):
            issues.append("first-piece-required")
        source = next((j for j in history if j["id"] == a.sample), {})
        stage = (
            "pilot"
            if a.pilot
            else "first-plate"
            if source.get("stage") == "pilot"
            else "repeat"
        )
        try:
            job["shapes"] = shapes(a.project) if report["geometry_evidence"] else []
        except (KeyError, ValueError, TypeError, IndexError):
            job["shapes"] = []
        if not job["shapes"]:
            issues.append("sample-shape-unverified")
    job["stage"] = stage
    tests = list(lessons.prompts(job))
    if report["gui"].get("support_layers"):
        tests.append("supports")
    if not a.feature:
        inferred = test_plan(case, tests, saved)
        tests = [t["feature"] for t in inferred["tests"]]
    if batch and stage != "pilot":
        tests.append("plate")
    if job["requirements"].get("in_place"):
        tests.extend(["travel", "play"])
    job["features"] = list(dict.fromkeys(tests + list(saved.get("checks", {}))))
    issues.extend(check_batch(job, history))
    report["batch"] = {
        "stage": stage,
        "order_size": a.batch_size,
        "evidence_job": a.sample,
    }
    report["constraints"] = saved
    report["test_plan"] = test_plan(case, job["features"], saved, infer=False)
    report["issues"] = job["issues"] = sorted(set(issues))
    if issues:
        job["state"] = report["self_review"]["status"] = "hold"
