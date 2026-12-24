"""Resolve owner intent independently from the slicer's chosen tool."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import geometry
import operations
import owner
import profiles

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "print-guide/scripts"))
import plan


def configure(parser):
    parser.add_argument("--design", type=Path, help="Independent colour design in bed coordinates")
    parser.add_argument(
        "--intent", default="", help="Owner's description, including functional constraints"
    )
    parser.add_argument(
        "--generated", action="store_true", help="New or edited geometry requires a bound review"
    )
    parser.add_argument("--review-key", help="Current self-review key after inspecting the listed evidence")
    parser.add_argument("--geometry", help="What you checked on the saved model")
    parser.add_argument("--function", help="What you checked against the intended purpose in Preview")
    parser.add_argument("--fit-spec", type=Path, help="Run fit probes on the final slice")
    parser.add_argument("--pocket-spec", type=Path, help="Run pocket and pause checks on the final slice")
    parser.add_argument(
        "--relocate", help="Explain a changed sample location after re-layout. Requires fresh review"
    )
    parser.add_argument("--plain", help="Explain why this job has no surface artwork")


def labels(archive):
    path = "Metadata/model_settings.config"
    if path not in archive.namelist():
        return ""
    root = ET.fromstring(archive.read(path))
    return " ".join(m.get("value", "") for m in root.findall(".//metadata[@key='name']"))


COLOURS = r"black|white|red|orange|yellow|green|teal|blue|purple|violet|pink|magenta|cyan|grey|gray|brown|gold|silver|navy|beige|maroon|turquoise|lime|coral|lavender|#[0-9a-f]{6}"


def colour_words(text):
    return set(re.findall(r"(?<![a-z0-9])(?:" + COLOURS + r")(?![a-z0-9])", text.lower()))


def verify_design(a, gui, routes, issues):
    # Recompute rather than trusting a supplied screenshot or editable report.
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "proof"
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(Path(__file__).with_name("printmax.py")),
                "proof",
                str(a.gui),
                "--plate",
                str(a.plate),
                "--design",
                str(a.design),
                "--out",
                str(out),
                *(
                    ["--reference", str(a.project)]
                    if any("part" in x for x in json.loads(a.design.read_text())["regions"])
                    else []
                ),
            ],
            capture_output=True,
            text=True,
            timeout=180,
        )
        if result.returncode not in (0, 2) or not (out / "report.json").is_file():
            raise ValueError("Cannot verify design. Run printmax proof separately and check doctor.")
        proof = json.loads((out / "report.json").read_text())
    if proof["gcode_sha256"] != gui["sha256"]:
        issues.append("design-slice-changed")
    issues.extend(proof["holds"])
    for region in proof["checks"]:
        route = routes.get(str(region["tool"]), {})
        if route.get("slot") != region["slot"] or route.get("colour") != region["colour"]:
            issues.append("design-mapping")
    return {
        k: proof[k] for k in ("design_sha256", "gcode_sha256", "checks", "holds", "tools", "thin_cells")
    }


def requirements(a, gui, names, points, report, issues, routes):
    text = " ".join((a.job, a.intent, Path(a.project).stem, names))
    goals = plan.classify(text)
    colours = colour_words(" ".join([a.job, a.intent, names]))
    if a.design or len(colours) > 1:
        goals.add("art")
    try:
        report["geometry_evidence"] = geometry.audit(a.project)
    except (ValueError, KeyError, ET.ParseError):
        report["geometry_evidence"] = None
    if a.design:
        report["proof"] = verify_design(a, gui, routes, issues)
    if a.plain and (a.design or len(colours) > 1):
        issues.append("conflicting-colour-intent")
    if (
        points
        or "opacity" in (a.feature or [])
        or len(gui["targets"]) > 1
        or "art" in plan.classify(a.case or "")
    ):
        goals.add("art")
    if (
        points
        and "art" in goals
        and all(re.search(r"\b(background|backing|base)\b", p["role"], re.I) for p in points)
        and not a.design
    ):
        issues.append("foreground-unverified")
    if len({(p["role"], *p["xy"], p["top"]) for p in points}) != len(points):
        raise ValueError("Use distinct artwork samples for each role")
    if a.plain is not None and (not a.plain.strip() or points):
        raise ValueError("Use --plain only with a reason and no artwork points")
    prefs = owner.read()
    report["owner"] = dict(
        mode=prefs["mode"],
        hardware={k: v for k, v in prefs["hardware"].items() if v["kind"] in goals},
        related_trials=owner.related(gui, goals, plan.classify, a.setup),
    )
    if a.fit_spec:
        report["fit_probes"] = gui["probes"]
        if not gui["probes"] or any(p["status"] != "within-range" for p in gui["probes"]):
            issues.append("fit-unverified")
    if a.pocket_spec:
        result = operations.pockets(argparse.Namespace(spec=a.pocket_spec, file=a.gui, plate=a.plate))
        report["pockets"] = result
        issues.extend(result["holds"])
        if result["sha256"] != gui["sha256"]:
            issues.append("pocket-slice-changed")
    enclosed = "magnet" in goals and bool(
        plan.match(r"enclosed|embedded|sealed inside|pause for", text.lower())
    )
    return dict(
        goals=sorted(goals),
        colour_words=sorted(colours),
        design_needed=bool(
            a.design
            or len(colours) > 1
            or (("art" in goals and colours - {"white", "black"}) or len(gui["targets"]) > 1)
            and not a.plain
        ),
        design_sha=report.get("proof", {}).get("design_sha256"),
        generated=a.generated,
        enclosed=enclosed,
        fit=bool(a.fit_spec),
        pockets=bool(a.pocket_spec),
        artwork=[
            {k: p[k] for k in ("role", "expected_colour", "expected_slot", "xy", "top", "min_mm")}
            for p in points
        ],
    )


def bind(a, report, history):
    """Retain checks until the job is resolved, including failed attempts."""
    current = report["requirements"]
    issues = report["issues"]
    for prior in reversed(history):
        if prior["printer"] != a.printer or prior.get("plate") != a.plate:
            continue
        if prior["name"] != a.job and prior.get("project") != str(Path(a.project).resolve()):
            continue
        if prior["state"] not in ("hold", "ready"):
            break
        old = prior.get("requirements", {})
        current["colour_words"] = sorted(set(current["colour_words"]) | set(old.get("colour_words", [])))
        if old.get("design_sha") and current["design_sha"] != old["design_sha"]:
            current["generated"] = True
        if old.get("batch_size") and not current.get("batch_size"):
            issues.append("batch-size-required")
            current["batch_size"] = old["batch_size"]
        if old.get("design_criteria") and current.get("case") != old.get("case"):
            issues.append("design-case-changed")
            current.update(case=old["case"], design_criteria=old["design_criteria"])
        for key in ("generated", "enclosed", "fit", "pockets", "design_needed"):
            current[key] |= old.get(key, False)
        current["goals"] = sorted(set(current["goals"]).union(old.get("goals", [])))
        if "requirements" not in prior and prior.get("artwork"):
            old = dict(
                artwork=[
                    {
                        **{k: p[k] for k in ("role", "expected_colour", "expected_slot", "xy", "top")},
                        "min_mm": p.get("min_mm", 0.24),
                    }
                    for p in prior["artwork"]
                ]
            )
            current["goals"] = sorted(set(current["goals"]) | {"art"})
        remaining = current["artwork"].copy()
        for point in sorted(old.get("artwork", []), key=lambda p: -p["min_mm"]):
            if a.relocate and a.relocate.strip():
                replacement = next(
                    (
                        p
                        for p in remaining
                        if p["min_mm"] >= point["min_mm"]
                        and all(p[k] == point[k] for k in ("role", "expected_colour", "expected_slot"))
                    ),
                    None,
                )
                if replacement:
                    remaining.remove(replacement)
                    continue
            if not any(
                all(p[k] == v for k, v in point.items() if k != "min_mm") and p["min_mm"] >= point["min_mm"]
                for p in current["artwork"]
            ):
                issues.append("artwork-retry-missing")
                current["artwork"] = [
                    p
                    for p in current["artwork"]
                    if any(p[k] != v for k, v in point.items() if k != "min_mm")
                ]
                current["artwork"].append(point)
        break
    goals = set(current["goals"])
    if a.relocate or a.plain:
        current["generated"] = True
    if current["design_needed"] and not a.design:
        issues.append("design-required")
    if a.design:
        palette = {r["colour"] for r in report["proof"]["checks"]}
        aliases = {name.strip().lower() for r in report["proof"]["checks"] for name in r["names"]}
        if len(current["colour_words"]) > 1 and len(palette) < 2:
            issues.append("missing-intended-colour")
        for name in current["colour_words"]:
            if profiles.colour(name) not in palette and (
                name.startswith("#") or name in ("black", "white") or name not in aliases
            ):
                issues.append("missing-intended-colour")
    elif "art" in goals and not a.plain:
        if not set(current["colour_words"]).issubset({p["expected_colour"] for p in report["artwork"]}):
            issues.append("missing-intended-colour")
    if "art" in goals and not report["artwork"] and not a.plain and not a.design:
        issues.append("artwork-required")
    if current["fit"] and not a.fit_spec:
        issues.append("fit-spec-required")
    if (current["pockets"] or current["enclosed"]) and not a.pocket_spec:
        issues.append("pocket-spec-required")
    needed = (
        bool(a.design)
        or bool(current.get("design_criteria"))
        or current["generated"]
        or bool(goals - {"art", "batch"})
        or current["fit"]
        or current["pockets"]
    )
    if needed and not report["geometry_evidence"]:
        issues.append("saved-geometry-unverified")
    key = profiles.fingerprint(
        [
            a.printer,
            a.job,
            report["project_sha"],
            report["gui_sha"],
            report["evidence"],
            a.plate,
            a.intent,
            a.relocate,
            current,
            report["routes"],
            report.get("fit_probes"),
            report.get("pockets"),
            a.plain,
        ]
    )
    reviewed = a.review_key == key and all(s and s.strip() for s in (a.geometry, a.function))
    if (needed or a.review_key or a.geometry or a.function) and not reviewed:
        issues.append("self-review-required")
    report["self_review"] = dict(
        key=key,
        measured_parts=len(report["geometry_evidence"] or []),
        required=needed,
        geometry=a.geometry if reviewed else None,
        function=a.function if reviewed else None,
        plain=a.plain,
        relocation=a.relocate,
        goals=current["goals"],
        slice_sha256=report["gui"]["sha256"],
        checks={k: plan.TESTS[k][3] for k in current["goals"]},
        status="hold" if issues else "reviewed" if reviewed else "slice-checked",
    )
    report["issues"] = sorted(set(issues))
