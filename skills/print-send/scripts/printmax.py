#!/usr/bin/env python3
"""Local Bambu preflight, job receipts and redacted feedback. Never operates a printer."""

import argparse
import hashlib
import json
import math
import re
import alert_help
import secrets
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

import printlog
import approval
import criteria
import profiles
import settings as slicer_settings
import hardware
import slices
import handedness
import support_review
import lessons
import studio_files
import workbench
import onboarding
import operations
import finishing
import print_hours
from stock_plan import check_runs, plate_sources
import prepare
import trials
import estimates
import shop
import inventory
import cosmetic
from stock_inputs import slot_key, unique_fields, validate_history
import intent
import advisor
import owner
import correction
import skill_install
import skill_update
import fleet
import shared_memory
import print_mcp
import model_check
import walkthrough
import community

HOME = Path(printlog.HOME)
STATE = HOME / "jobs.json"
WATCH = Path(__file__).resolve().parents[2] / "print-watch/scripts/watch.py"
EVENTS = {
    "preset-picked": "Check installed profile compatibility and the previous successful slot.",
    "studio-warning": "Review the factory script audit and the Studio warning with the owner.",
    "file-picker-failed": "Use the focused path field and verify its value.",
    "camera-failed": "Check local camera status and use Studio Live View if available.",
    "manual-reslice": "Compare the exported plate with the headless slice.",
    "startup-uncertain": "Verify the active job on Device before doing anything else.",
    "bed-contact": "Check contact area and the sliced brim.",
    "fit-warning": "Recheck critical sections against the final toolpaths.",
    "manual-override": "Review the intervention before reusing these settings.",
}


def machine(a):
    if not math.isfinite(a.nozzle) or a.nozzle <= 0:
        raise ValueError("Invalid nozzle")
    return hardware.machine_name(a.model, a.nozzle)


def headless(project, plate, *, foundations=False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "print-edit/scripts"))
    import printedit

    ok, _, _, out = printedit.run_slice(project)
    try:
        if not ok:
            raise ValueError("Studio CLI slice failed")
        result = Path(out) / "sliced.gcode.3mf"
        return slices.inspect(result if result.exists() else Path(out) / f"plate_{plate}.gcode", plate, foundations=foundations)
    finally:
        if out:
            shutil.rmtree(out)


def checksum(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def artwork_points(entries):
    if len(entries) > 50:
        raise ValueError("Use at most 50 artwork points")
    points = []
    for entry in entries:
        role, slot, shade, x, y, z, *depth = (field.strip() for field in entry.split(":"))
        minimum = float(depth[0]) if depth else 0.24
        if len(depth) > 1 or not math.isfinite(minimum) or minimum <= 0:
            raise ValueError("Expected one positive minimum depth in mm")
        xy, top = [float(x), float(y)], float(z)
        if not (role and slot and re.fullmatch(r"#[0-9A-Fa-f]{6}|black|white", shade.lower())
                and all(math.isfinite(n) for n in xy) and 0 < top <= 5000):
            raise ValueError("Use Role:Slot:#RRGGBB:X:Y:TopZ with finite bed coordinates")
        points.append(dict(role=role, expected_slot=slot_key(slot), expected_colour=profiles.colour(shade),
                           xy=xy, top=top, min_mm=minimum, samples=[]))
    return points


def check_artwork(points, gui, routes, issues):
    for point in points:
        samples = point.pop("samples")
        heights = [0] + [s["z"] for s in samples]
        hits = [s for s in samples if abs(s["z"] - point["top"]) < 1e-5]
        point["status"] = "unassessed"
        if (not gui["errors"] and len(hits) == 1 and len(hits[0]["tools"]) == 1
                and all(math.isfinite(z) and z > prev for prev, z in zip(heights, heights[1:]))
                and not any(s.get("unknown") or (s["z"] > hits[0]["z"] and s["tools"])
                            for s in samples if s["z"] >= hits[0]["z"])):
            # coverage uses one-based filament numbers while --map uses zero-based tools.
            tool = str(next(iter(hits[0]["tools"])) - 1)
            route = routes.get(tool)
            point.update(tool=tool, observed=route)
            if route and route["slice_colour"]:
                match = (point["expected_slot"] == slot_key(route["slot"])
                         and point["expected_colour"] == route["colour"]
                         and point["expected_colour"] == profiles.colour(route["slice_colour"]))
                point["status"] = "match" if match else "mismatch"
                if match:
                    spec = argparse.Namespace(top=point["top"], filament=int(tool)+1, min_mm=point["min_mm"])
                    depth = slices.measure_depth(spec, gui, [dict(xy=point["xy"], samples=samples)])["points"][0]
                    point["depth"] = depth
                    if depth["status"] != "meets-target":
                        point["status"] = "thin" if depth["status"] == "thin-or-wrong-colour" else "unassessed"
        if point["status"] != "match":
            issues.append("artwork-" + point["status"])


def preflight(a, catalog):
    evidence={str(Path(path).absolute()): checksum(path) for path in
              (a.mate,a.handed_spec,a.design,a.fit_spec,a.pocket_spec,a.support_report,a.finish_report,a.in_place_spec) if path}
    project_sha = checksum(a.project)
    audit = catalog.audit(a.project)
    gui_sha = checksum(a.gui)
    points = artwork_points(a.artwork)
    spec = json.loads(a.fit_spec.read_text()) if a.fit_spec else None
    landmarks = []
    hand_error = None
    if a.mate and a.handed_spec:
        try:
            hand_spec = json.loads(a.handed_spec.read_text())
            if not isinstance(hand_spec, dict):
                raise ValueError("Expected a directional assembly specification")
            landmarks = handedness.prepare(hand_spec, evidence[str(a.mate.absolute())])
        except (ValueError, OverflowError) as exc:
            hand_error = str(exc)
    gui = slices.inspect(a.gui, a.plate, spec, coverage=points, foundations=True, budget=True,
                         landmarks=landmarks)
    settings = gui["settings"]
    cli = slices.inspect(a.cli, a.plate) if a.cli else headless(a.project, a.plate)
    report = slices.compare(cli, gui)
    report["project_sha"] = project_sha
    report["evidence"] = evidence
    report["gui_sha"] = gui_sha
    report["audit"] = audit
    report["fleet"] = fleet.check()
    issues = list(gui["errors"])
    if hand_error:
        report["handedness_error"] = hand_error
        issues.append("handedness-invalid")
    if landmarks:
        report["handedness"] = handedness.check(landmarks)
        report["mate_targets"] = {
            part["name"]: profiles.fingerprint([hand_spec["reference_sha256"], part["anchors"],
                                                part["wanted"], part["forbidden"]])
            for part in hand_spec["parts"]
        }
        if any(not result["passed"] for result in report["handedness"]):
            issues.append("handedness-unverified")
    if not report["fleet"]["matches"]:
        issues.append("skill-version-mismatch")
    issues.extend(gui["foundations"]["holds"])
    report["support_checks"] = [support_review.entry("Studio export", gui)]
    if not machine(a).startswith("Bambu Lab "):
        issues.append("unsupported-device-workflow")
    if spec and spec.get("simplified"):
        issues.append("simplified-fit-review")
    if audit["status"] != "match":
        issues.append("script-review")
    if zipfile.is_zipfile(a.gui):
        with zipfile.ZipFile(a.gui) as z:
            if "Metadata/project_settings.config" in z.namelist():
                report["export_audit"] = catalog.audit(a.gui)
                if report["export_audit"]["status"] != "match":
                    issues.append("export-script-review")
    if cli["errors"] or set(report["unassessed"]) - {"overrides"}:
        issues.append("incomplete-comparison")
    if report["differences"]:
        issues.append("slice-discrepancy")
    if settings.get("printer_settings_id") != [machine(a)] or settings.get("nozzle_diameter") != [
        f"{a.nozzle:g}"
    ]:
        issues.append("machine-nozzle")
    with zipfile.ZipFile(a.project) as z:
        project = json.loads(z.read("Metadata/project_settings.config"))
        report["project_overrides"] = slices.overrides(z)
        names = intent.labels(z)
    for k in slices.SETTINGS:
        if k in project and k in settings and list(map(str, profiles.items(project[k]))) != settings[k]:
            issues.append("project-" + k)
    if project.get("printer_settings_id") != machine(a):
        issues.append("project-machine")
    report["settings_review"] = slices.review_settings(project, gui, a.wall_generator, report["project_overrides"], a.seam)
    issues.extend(report["settings_review"]["issues"])
    footprint=gui["footprint"]
    report["settings_review"]["footprint"]=footprint
    if footprint["narrow_rings"]:
        footprint["warning"]="Narrow ring contact. Inspect each first-layer loop and watch adhesion."
        if any(r["separate_brim"]!="observed" for r in footprint["narrow_rings"]):
            issues.append("ring-brim-unverified")
    if a.support_report:
        support = operations.verify_support(a.support_report, project, gui, report["project_overrides"])
        report["settings_review"]["supports"] = support
        issues.extend(support["holds"])
    if a.finish_report:
        trial = finishing.read(a.finish_report)
        report["settings_review"]["finish"] = trial
        issues.extend(finishing.check(trial, project, gui, report["project_overrides"]))
    if sorted(a.planned_pause) != sorted(p["layer"] for p in gui["pause_commands"]):
        issues.append("pause-plan-mismatch")
    routes = {}
    mappings = {}
    for arg in a.mapping:
        tool, slot, material, shade, *preset = arg.split(":", 4)
        slot = slot.strip()
        if (
            not tool.isdecimal()
            or tool in mappings
            or not all((slot, material, shade))
            or tool not in gui["targets"]
        ):
            raise ValueError("Provide one mapping per depositing tool")
        routes[tool] = dict(slot=slot, material=material, colour=profiles.colour(shade),
                            slice_colour=profiles.at(settings.get("filament_colour"), int(tool)))
        result = catalog.choose(a.printer, machine(a), material, shade, slot, preset[0] if preset else None, setup=a.setup)
        report.setdefault("profiles", {})[tool] = result
        choice = result["selected"]
        mappings[tool] = choice
        if not choice:
            issues.append("preset-unconfirmed")
            continue
        index = int(tool)
        for k, expected in [
            ("filament_settings_id", choice["preset"]),
            ("filament_type", material.upper()),
            ("filament_colour", profiles.colour(shade)),
            *zip(profiles.TEMPS, map(str, choice["temperatures"])),
        ]:
            actual = profiles.at(settings.get(k), index)
            if k == "filament_colour" and actual:
                actual = profiles.colour(actual)
            if actual != expected:
                issues.append("mapping-" + k)
        if any(
            actual and actual != [expected]
            for actual, expected in zip(gui["targets"][tool], choice["temperatures"])
        ):
            issues.append("deposition-temperature")
    external = [t for t, r in routes.items() if r["slot"].lower() in ("external", "ext", "spool")]
    if external and len(routes) > 1 and not a.confirm_native_swap:
        issues.append("mixed-external-feeds-review")
    report["changes"] = slices.sequence(gui, routes)
    if report["changes"]["possible_duplicate_layers"]:
        issues.append("possible-duplicate-pause")
    if any(route["slot"].lower() in ("unknown", "unavailable", "?") for route in routes.values()):
        issues.append("source-unverified")
    if not gui["targets"] or set(mappings) != set(gui["targets"]):
        issues.append("unmapped-tools")
    if len({m["key"][-1] for m in mappings.values() if m}) < sum(bool(m) for m in mappings.values()):
        issues.append("duplicate-slot")
    report["requirements"] = intent.requirements(a, gui, names, points, report, issues, routes)
    if (machine(a).startswith("Bambu Lab ") and audit["status"] == "match"
            and gui["settings"].get("printer_settings_id") == [machine(a)]
            and not report["requirements"]["in_place"]
            and not (intent.previous(a, jobs()) or {}).get("requirements", {}).get("in_place")):
        report["support_checks"].extend(support_review.trials(
            a.project, a.plate, gui, catalog, headless, checksum))
    if any(checksum(path)!=sha for path,sha in evidence.items()):
        issues.append("review-input-changed")
    if checksum(a.gui) != gui_sha:
        issues.append("changed-export")
    if checksum(a.project) != project_sha:
        issues.append("changed-project")
    check_artwork(points, gui, routes, issues)
    report["artwork"] = points
    report["routes"] = routes
    report["issues"] = sorted(set(issues))
    report["mappings"] = [mappings[k] for k in sorted(mappings, key=int) if mappings[k]]
    return report


def metrics(slice_info):
    return {k: slice_info[k] for k in ("layers", "seconds", "grams")}


def feedback(job):
    suggestions = [EVENTS[k] for k in sorted(set(job["events"])) if k in EVENTS]
    if "slice-discrepancy" in job["issues"]:
        suggestions.append("Compare layer schedules, settings inheritance and object overrides.")
    if any("temperature" in k or "preset" in k for k in job["issues"]):
        suggestions.append("Check preferred preset and actual deposition targets before sending.")
    if any("script" in k for k in job["issues"]):
        suggestions.append(EVENTS["studio-warning"])
    # Construct from numeric and enumerated fields only. Never serialize the job, notes or profiles.
    return dict(
        state=job["state"],
        slices=job["metrics"],
        differences=job["differences"],
        warnings=[w for w in job["issues"] if w not in job.get("inventory", {}).get("holds", [])],
        interventions_and_failures=job["events"],
        unassessed=job["unassessed"],
        suggestions=suggestions,
    )


def jobs():
    return json.loads(STATE.read_text(), object_pairs_hook=unique_fields) if STATE.exists() else []


def update(a, report=None):
    with printlog.locked():
        history = jobs()
        if a.cmd in ("preflight", "preview", "reserve", "clear", "active", "finish", "status"):
            validate_history(history)
        if a.cmd in ("review", "learn"):
            return lessons.run(a, history)
        if report is not None or a.cmd == "status":
            ledger = inventory.read()
            resolved = inventory.resolve_printer(ledger, history, a.printer)
            if report is not None and resolved != a.printer:
                raise ValueError("Printer records changed during preflight. Repeat preflight.")
            a.printer = resolved
        if a.cmd == "status":
            current = next((j for j in reversed(history) if j["printer"] == a.printer), None)
            if not current:
                raise ValueError("No known job for that printer")
            return dict(
                print_hours=print_hours.summary(ledger, history, resolved),
                id=current["id"],
                job=current["name"],
                state=current["state"],
                plate_confirmation_current=current["clear_until"] > time.time(),
            )
        if a.cmd == "feedback":
            if not history:
                raise ValueError("No preflight recorded yet")
            return feedback(history[-1])
        if report is not None:
            report["requirements"].update(
                case=criteria.normal(a.case or a.job), setup=a.setup, features=a.feature,
                design_criteria=criteria.current(a.case or a.job), batch_size=a.batch_size,
                sample=a.sample, pilot=a.pilot,
            )
            prior_review = intent.previous(a, history) or {}
            report["cosmetic"] = cosmetic.assess(a, report, prior_review, history)
            if report["cosmetic"]:
                if checksum(a.gui) != report["gui_sha"]:
                    raise ValueError("Export changed during surface inspection")
                a.feature = list(dict.fromkeys([*(a.feature or []), "finish"]))
                report["requirements"]["features"] = a.feature
            intent.bind(a, report, history)
            gui = report["gui"]
            report["inventory"] = inventory.plan(inventory.reconcile(ledger, history), a.printer, a.nozzle,
                report["routes"], gui, a.inventory_flow, history)
            report["issues"].extend(report["inventory"]["holds"])
            key = profiles.fingerprint(
                [a.printer, a.job, a.plate, gui["sha256"], report["project_sha"], report["mappings"],
                 report["routes"], report["artwork"], report["self_review"]]
            )
            job = next((j for j in reversed(history) if j["printer"] == a.printer), None)
            if any(j["printer"] == a.printer and j["state"] in ("reserved", "active") for j in history):
                raise ValueError("Existing send unresolved. Verify Device and finish that job first.")
            if job and job["key"] == key and job["state"] in ("ready", "hold"):
                history.remove(job)
            else:
                job = dict(
                    id=secrets.token_hex(8), printer=a.printer, name=a.job, key=key, events=[], clear_until=0
                )
            job.update(
                cosmetic=report["cosmetic"], inventory=report["inventory"], approval=None, items={}, nozzle=a.nozzle, checks_build=report["fleet"]["running"],
                live_warnings=prior_review.get("live_warnings", []),
                warning_history=prior_review.get("warning_history", []),
                joint_image=report.pop("_joint_image", None),
                support_digest=profiles.fingerprint(gui["foundations"]),
                support_checks=report["support_checks"],
                pause_layers=sorted(a.planned_pause),
                gui_sha=report["gui_sha"],
                metrics={k: metrics(report[k]) for k in ("cli", "gui")},
                differences=report["differences"],
                issues=report["issues"],
                unassessed=report["unassessed"],
                mappings=report["mappings"],
                evidence=report["evidence"], requirements=report["requirements"], self_review=report["self_review"],
                artwork=report["artwork"], routes=report["routes"],
                plate=a.plate,
                sha=gui["sha256"],
                project=str(Path(a.project).resolve()),
                project_sha=report["project_sha"],
                state="hold" if report["issues"] else "ready",
                bed=profiles.at(gui["settings"].get("curr_bed_type")),
            )
            lessons.context(job, gui, a)
            criteria.bind(a, job, report, history)
            job["brief"] = approval.brief(report)
            report["learning"] = lessons.recall(job, history)
            report["print_hours"] = print_hours.summary(ledger, history, a.printer, gui.get("seconds"))
        else:
            job = next((j for j in reversed(history) if j["id"] == a.id), None)
            if job and a.cmd in ("preview", "reserve", "clear"):
                ledger = inventory.read()
                inventory.resolve_printer(ledger, history, job["printer"])
                if any(j["printer"] == job["printer"] and j["state"] in ("reserved", "active")
                       and j is not job for j in history):
                    raise ValueError("Existing send unresolved. Verify Device and finish that job first.")
            if not job or any(j["printer"] == job["printer"] for j in history[history.index(job) + 1 :]):
                raise ValueError("Unknown or superseded job")
            history.remove(job)
            state = job["state"]
            if a.cmd == "preview":
                result = approval.create(a, job, history, checksum, ledger)
                history.append(job)
                printlog.atomic(STATE, json.dumps(history))
                return result
            if a.cmd == "event":
                job["events"].append(a.reason)
            elif a.cmd == "clear" and state in ("ready", "hold"):
                job["clear_until"] = time.time() + 900 if a.observed == "clear" else 0
                if a.observed != "clear":
                    job["approval"] = None
            elif a.cmd == "reserve" and state == "ready":
                if not job.get("checks_build") or not fleet.check(expected=job["checks_build"])["matches"]:
                    raise ValueError("Skill copies changed or differ. Refresh them and repeat preflight.")
                approval.verify(a, job, history, checksum)
                if "evidence" not in job or any(checksum(path)!=sha for path,sha in job["evidence"].items()):
                    raise ValueError("Review files changed or preflight is outdated. Repeat preflight.")
                if not job.get("self_review") or job["self_review"]["status"] == "hold":
                    raise ValueError("Repeat current preflight and review before reserving")
                if not a.go or job["clear_until"] <= time.time() or not a.idle:
                    raise ValueError("Requires a current plate check, idle printer and explicit go")
                if checksum(a.gui) != job["gui_sha"]:
                    raise ValueError("Slice changed. Repeat preflight and plate check.")
                inspected = slices.inspect(a.gui, job["plate"], foundations=True, budget=True)
                stock = inventory.plan(inventory.reconcile(ledger, history), job["printer"], job["nozzle"],
                                       job["routes"], inspected, a.flow_cal, history)
                if stock["holds"] or stock != job.get("inventory"):
                    raise ValueError("Roll assignment or balance changed. Repeat preflight and review.")
                support_review.verify(inspected["foundations"], job, require_clear=True)
                if checksum(a.gui) != job["gui_sha"]:
                    raise ValueError("Export changed during support verification.")
                if checksum(job["project"]) != job["project_sha"]:
                    raise ValueError("Project changed. Repeat preflight.")
                current = profiles.Catalog()
                if current.audit(job["project"])["status"] != "match":
                    raise ValueError("Factory audit changed. Repeat preflight.")
                for m in job["mappings"]:
                    selected = current.choose(*m["key"], confirm=m["preset"])["selected"]
                    if not selected or selected["digest"] != m["digest"]:
                        raise ValueError("Installed preset changed. Repeat preflight.")
                # A large all-layer scan may outlive the approval or the bed observation.
                if job["clear_until"] <= time.time():
                    raise ValueError("Plate check expired during verification. Recheck the bed.")
                if any(checksum(path) != sha for path, sha in job["evidence"].items()):
                    raise ValueError("Review files changed during verification. Repeat preflight.")
                approval.verify(a, job, history, checksum)
                job.update(
                    state="reserved",
                    updates=job["approval"]["watch"] if job["approval"]["watch"]!="off" else None,
                    leveling=a.leveling,
                    flow_cal=a.flow_cal,
                    bed_temp=a.bed_temp,
                    clear_until=0,
                )
            elif a.cmd == "active" and state == "reserved":
                if a.observed_job != job["name"] or a.device_state not in (
                    "preparing",
                    "printing",
                    "running",
                ):
                    raise ValueError("No matching active job. Do not resend.")
                check_runs(inventory.read(), history, job["printer"], a.run)
                job.update(state="active", active_epoch=time.time(), observe_only=a.observe_only,
                           run=a.run, sources=plate_sources(a.source, a.run))
                entries = printlog.read()
                if not any(e.get("job_id") == job["id"] for e in entries):
                    entries.append(
                        dict(
                            time=printlog.now(),
                            job=job["name"],
                            job_id=job["id"],
                            nozzle=job["nozzle"],
                            setup=job["setup"],
                            printer=job["printer"],
                            filaments=[m["preset"] for m in job["mappings"]],
                            mappings=job["mappings"],
                            plate=job["bed"],
                            bed_temp=job["bed_temp"],
                            leveling=job["leveling"],
                            flow_cal=job["flow_cal"],
                            outcome="sent",
                            note="",
                        )
                    )
                    printlog.write(entries)
            elif a.cmd == "finish" and state == "active" and a.outcome != "never-sent":
                entries = printlog.read()
                entry = next(e for e in entries if e.get("job_id") == job["id"])
                entry["outcome"] = job["state"] = a.outcome
                if a.through_layer is not None:
                    if a.outcome not in ("failed","stopped") or not 0 <= a.through_layer <= job["metrics"]["gui"]["layers"]:
                        raise ValueError("Provide a valid last completed layer for a failed or stopped job")
                    job["through_layer"] = a.through_layer
                if a.hours is not None:
                    job["print_hours"] = print_hours.valid_hours(a.hours)
                job["finish_epoch"] = time.time()
                job["finished_at"] = printlog.now()
                printlog.write(entries)
            elif (
                a.cmd == "finish" and state == "reserved" and a.outcome == "never-sent" and a.verified_unsent and a.hours is None
            ):
                job["state"] = "never-sent"
            else:
                raise ValueError("Transition refused. Verify printer status. Never retry an uncertain send.")
        history.append(job)
        printlog.atomic(STATE, json.dumps(history))
        response = dict(
            id=job["id"], state=job["state"], plate_confirmation_current=job["clear_until"] > time.time()
        )
        if a.cmd=="active":
            response["next_step"] = ("Start the requested watch, then verify it is active." if job.get("updates")
                                     else "Offer monitoring. Wait for consent before starting a watch.")
            response["watch_policy"]="observe-only" if job["observe_only"] or not (HOME/"watch-policy").is_file() or (HOME/"watch-policy").read_text()!="pause-confirmed" else "pause-confirmed"
            response["monitoring_requested"] = bool(job.get("updates"))
            response["monitoring_started"] = False
            response["watch_command"]="printmax watch start --job "+job["id"]+(" --observe-only" if job["observe_only"] else "")
        if a.cmd == "finish" and job["state"] in lessons.TERMINAL:
            if job.get("inventory", {}).get("tracked"):
                try:
                    response["usage"] = inventory.current(history)["jobs"][job["id"]]
                except (ValueError, OSError, KeyError, TypeError):
                    response["inventory_warning"] = "Outcome saved. Check inventory status before reuse."
            try:
                response["print_hours"] = print_hours.summary(inventory.read(), history, job["printer"])
            except (ValueError, TypeError, KeyError, OSError):
                response["hours_warning"] = "Outcome saved. Check shop hours before relying on reminders."
            response["physical_review"] = lessons.record(job, [])
            response["sources"] = job.get("sources", [])
            response["items"] = job.get("items", {})
            response["physical_yield"] = "unknown"
            response["estimated_material_cost"] = (job.get("approval") or {}).get("cost")
            response["studio_estimate"] = job.get("metrics", {}).get("gui")
        return response


WORKSHOP = Path(__file__).resolve().parents[2] / "print-edit/scripts/workshop"
DESIGN = {
    "photo": "Compare an overhead photo, mesh and sliced layer",
    "orient": "Compare six orientations and optionally slice them in Studio",
    "coupon": "Extract a real pocket or selected window from an existing part",
    "proof": "Map face-up artwork and compare every grid cell with the intended design",
    "sample": "Generate finish, calibration and mechanism samples",
    "calibrate": "Generate colour, fit, thread and snap test pieces",
    "assemble": "Cut keyed joints, add hardware seats or generate a hinge",
    "trace": "Rebuild a flat part from a calibrated silhouette",
    "recover": "Pack outstanding replacement pieces by spool",
    "joint": "Sample a rigid insertion and its reverse orientation",
    "in-place": "Check moving shells, travel and clearance in deposited paths",
    "revision": "Archive a project and compare matched views",
    "surface": "Assess cosmetic faces, seams, ironing and layer choices",
    "pieces": "Map disconnected mesh pieces in a top view",
    "analyze": "Locate functional risks in a mesh",
    "layout": "Orient and pack models onto printable plates",
}


def parser():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--version", action="version", version=skill_install.VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    cosmetic.configure(sub)

    sub.add_parser("assembly", help="Review assembly paths and generate an interactive build sequence")
    sub.add_parser("strength", help="Compare planar clip and bracket stress under load")
    skill_install.configure(sub)
    skill_update.configure(sub)
    sync = sub.add_parser("sync", help="Refresh managed clients from this exact source build")
    sync.add_argument("--expect", required=True, help="Trusted checks fingerprint")
    sync.add_argument("--dry-run", action="store_true")
    f = sub.add_parser("fleet", help="Compare installed skills with this build, another machine or GitHub main")
    f.add_argument("--online", action="store_true")
    f.add_argument("--expect", help="Checks fingerprint from another machine")
    print_mcp.configure(sub)
    model_check.configure(sub)
    shared_memory.configure(sub)
    walkthrough.configure(sub)
    owner.configure(sub)
    advisor.configure(sub)
    correction.configure(sub)
    support_review.configure(sub)

    def context(p):
        for name in ("printer", "model", "nozzle"):
            p.add_argument("--" + name, required=True, type=float if name == "nozzle" else str)

    p = sub.add_parser("presets", help="Find installed filament and successful slot settings")
    context(p)
    p.add_argument("--setup", help="Restrict prior successful mappings to the same setup")
    for k in ("material", "colour", "slot", "confirm"):
        p.add_argument("--" + k, required=k != "confirm")
    sub.add_parser("audit", help="Compare embedded and installed scripts with factory").add_argument(
        "project"
    )
    for verb in ("compare", "preflight", "fit", "inspect"):
        p = sub.add_parser(verb)
        p.add_argument("--plate", type=int, default=1)
        if verb in ("compare", "preflight"):
            p.add_argument("--gui", required=True)
            p.add_argument(
                "--cli", required=verb == "compare", help="Omit for fresh headless preflight slice"
            )
        else:
            p.add_argument("file")
        if verb == "preflight":
            p.add_argument("--inventory-flow", choices=("auto","on","off","none"), default="auto", help="Expected calibration option for estimating learned overhead. Preview rechecks the selected option.")
            context(p)
            intent.configure(p)
            p.add_argument("--batch-size", type=int, help="Total pieces requested across the order")
            stage = p.add_mutually_exclusive_group()
            stage.add_argument("--pilot", action="store_true", help="Single first article")
            stage.add_argument("--sample", help="Owner-reviewed first piece or representative plate job ID")
            p.add_argument("--confirm-native-swap", action="store_true", help="Owner confirmed the observed Studio external/AMS transition")
            p.add_argument("--support-report", help="Approved support-lock JSON from a reference plate")
            p.add_argument("--show-face", choices=cosmetic.SIDES, action="append")
            p.add_argument("--surface-review", help="Record seam location, speed transitions and mitigation after inspecting the slice")
            p.add_argument("--finish-report", help="Require the finish settings from a prepared mesh review.json")
            p.add_argument("--seam", choices=slices.SEAMS, help="Require the same explicit seam policy as prepare")
            p.add_argument("--wall-generator", choices=("arachne", "classic"), help="Required project and slice wall generator")
            p.add_argument("--planned-pause", type=int, action="append", default=[], help="Expected G-code pause layer. Repeat per pause.")
            p.add_argument("--artwork", action="append", default=[],
                           help="Top surface check Role:ExpectedSlot:#RRGGBB:X:Y:TopZ[:MinMM] in mm. Repeat per point.")
            p.add_argument("--brief", action="store_true", help="Compact send review with Studio estimates")
            p.add_argument("--job", required=True)
            p.add_argument("--case", help="Reusable design or test name for physical feedback")
            p.add_argument("--setup", help="Spool lot, hardware, orientation and conditions")
            p.add_argument(
                "--feature", action="append", choices=lessons.QUESTIONS, help="Checks to ask after cooling"
            )
            p.add_argument("--project", required=True)
            p.add_argument(
                "--map",
                dest="mapping",
                required=True,
                action="append",
                help="Tool:Slot:Material:Colour[:OwnerConfirmedPreset]",
            )
        if verb == "fit":
            p.add_argument("--spec", required=True)
    for cmd in ("event", "clear", "reserve", "active", "finish"):
        p = sub.add_parser(cmd)
        p.add_argument("id")
        if cmd == "event":
            p.add_argument("reason", choices=EVENTS)
        elif cmd == "clear":
            p.add_argument("observed", choices=["clear", "unknown"])
        elif cmd == "reserve":
            p.add_argument("--gui", required=True)
            p.add_argument("--approval", help="Fresh visual receipt key from preview")
            p.add_argument("--go", action="store_true")
            p.add_argument("--idle", action="store_true")
            p.add_argument("--leveling", choices=["on", "off", "auto"], required=True)
            p.add_argument("--flow-cal", choices=["on", "off", "auto", "none"], required=True)
            p.add_argument("--bed-temp", type=int, required=True)
        elif cmd == "active":
            p.add_argument("--observe-only",action="store_true")
            p.add_argument("--source", action="append", default=[], help="Repeat for local project labels on a combined plate")
            p.add_argument("--run",help="Verified unique Device run identifier or start timestamp")
            p.add_argument("--observed-job", required=True)
            p.add_argument("--device-state", required=True)
        else:
            p.add_argument("outcome", choices=["ok", "finished", "failed", "stopped", "never-sent"])
            p.add_argument("--hours", type=float, help="Actual run hours, otherwise estimate from active to finish")
            p.add_argument("--through-layer", type=int, help="Last fully completed layer on a stopped or failed job")
            p.add_argument("--verified-unsent", action="store_true")
    for name, help_text in DESIGN.items():
        sub.add_parser(name, help=help_text)
    p = sub.add_parser("coverage", help="Measure contiguous artwork depth at selected sliced XY points")
    p.add_argument("file", type=Path)
    p.add_argument("--plate", type=int, default=1)
    p.add_argument("--top", type=float, required=True)
    p.add_argument("--min-mm", type=float, default=0.24)
    p.add_argument("--xy", nargs=2, type=float, action="append", required=True)
    p.add_argument("--filament", type=int, required=True)
    workbench.configure(sub)
    onboarding.configure(sub)
    prepare.configure(sub)
    sub.add_parser("check", help="Check a model for mesh and printing defects")
    sub.add_parser("repair", help="Repair a copy of a mesh with Blender. See repair --help.")
    slicer_settings.configure(sub)
    studio_files.configure(sub)
    sub.add_parser("report", help="Review a completed plate, monitoring and cooled-part results").add_argument("id")
    approval.configure(sub)
    criteria.configure(sub)
    lessons.configure(sub)
    trials.configure(sub)
    estimates.configure(sub)
    alert = sub.add_parser("alert", help="Explain a printer warning without controlling the device")
    alert.add_argument("--model", required=True)
    alert.add_argument("--warning", required=True)
    alert.add_argument("--check-link", action="store_true", help="Check the official page title online")
    shop.configure(sub)
    inventory.configure(sub)
    operations.configure(sub)
    sub.add_parser("plan", help="Plan tests, design checks and a plate budget. See plan --help.")
    sub.add_parser("gauge", help="Make a dimensioned bore test strip. See gauge --help.")
    sub.add_parser("watch", help="Record timestamped checks and a local timelapse. See watch --help.")
    sub.add_parser("status").add_argument("--printer", required=True)
    community.configure(sub)
    return ap


def main():
    if sys.argv[1:2] in (["strength"], ["assembly"]):
        command = sys.argv[1]
        script = Path(__file__).resolve().parents[2] / f"print-{command}/scripts/{command}.py"
        return subprocess.call([sys.executable, "-B", str(script), *sys.argv[2:]])
    if sys.argv[1:2] in (["check"], ["repair"]):
        return subprocess.call([sys.executable, "-B", str(WORKSHOP.parent / "printedit.py"), *sys.argv[1:]])
    if len(sys.argv) > 1 and sys.argv[1] in DESIGN:
        uv = shutil.which("uv")
        runner = (
            [
                uv,
                "run",
                "--no-project",
                "--python",
                "3.11",
                "--with-requirements",
                str(WORKSHOP / "requirements.txt"),
                "python",
            ]
            if uv
            else [sys.executable]
        )
        return subprocess.call([*runner, "-B", str(WORKSHOP / "main.py"), *sys.argv[1:]])
    if sys.argv[1:2] in (["plan"], ["gauge"]):
        script = Path(__file__).resolve().parents[2] / "print-guide/scripts" / (sys.argv[1] + ".py")
        return subprocess.call([sys.executable, "-B", str(script), *sys.argv[2:]])
    if sys.argv[1:2] == ["watch"] and sys.platform == "win32":
        raise ValueError("Camera monitoring needs the macOS capture host. Offline demo and planning work here.")
    if sys.argv[1:2] == ["watch"]:
        return subprocess.call([sys.executable, "-B", str(WATCH), *sys.argv[2:]])
    a = parser().parse_args()
    if a.cmd in ("clients", "install", "uninstall"):
        skill_install.run(a)
        return 0
    if a.cmd == "sync":
        fleet.sync(a.expect, a.dry_run)
        return 0
    if a.cmd == "finish-check":
        result = cosmetic.run(a)
        print(json.dumps(result, indent=2))
        return 2 if result["errors"] or not result["starts"] else 0
    if a.cmd == "fleet":
        result = fleet.check(a.online, a.expect)
        print(json.dumps(result, indent=2))
        return 0 if result["matches"] else 2
    if a.cmd == "chat-pack":
        model_check.chat_pack(a.out)
        return 0
    if a.cmd == "benchmark":
        return model_check.run(a)
    if a.cmd == "update":
        skill_update.run(a)
        return 0
    if a.cmd == "mcp":
        print_mcp.server(a.slice, check_artwork).run(transport="stdio")
        return 0
    if a.cmd == "demo":
        return walkthrough.run(a, check_artwork)
    ok = True
    if a.cmd in ("requirements","test-plan"):
        result = criteria.run(a)
    elif a.cmd == "report":
        with printlog.locked():
            result = lessons.completion(a.id, jobs())
        if (HOME / "watches" / a.id / "state.json").is_file():
            try:
                result["monitoring"] = json.loads(subprocess.check_output(
                    [sys.executable, "-B", str(WATCH), "report", a.id],
                    stderr=subprocess.DEVNULL, timeout=30
                ))
            except (OSError, ValueError, subprocess.SubprocessError):
                result["monitoring"] = "Watch report unavailable. Check the local archive."
    elif a.cmd == "preview":
        result = update(a)
        ok = bool(result["approval"])
    elif a.cmd == "memory":
        result = shared_memory.summary(a)
    elif a.cmd == "recipes":
        result = dict(recipes=community.recipes(a.material, a.goal, a.tested_only),
                      scope="Reported trials only. Null means unknown. Test with your own setup before reuse.")
    elif a.cmd == "feedback" and a.anonymous:
        result = community.card(a, jobs() if a.last_job else [])
    elif a.cmd == "feedback" and (not a.last_job or a.topic or a.result or a.recipe or a.outcome):
        raise ValueError("Choose feedback --last-job or feedback --anonymous --topic TOPIC --result RESULT")
    elif a.cmd in ("choose","doctor"):
        result = getattr(advisor,a.cmd)(a)
        ok = not result["holds"]
    elif a.cmd == "correct":
        result = correction.run(a, profiles.Catalog(), headless, checksum)
        ok = not result["holds"]
    elif a.cmd == "support-check":
        result = support_review.run(a, headless, checksum)
        ok = not result["holds"]
    elif a.cmd == "owner":
        result = owner.run(a)
    elif a.cmd in operations.COMMANDS:
        result = operations.run(a)
        ok = not result.get("holds")
    elif a.cmd == "prepare":
        result = prepare.run(a)
        ok = not result["holds"]
    elif a.cmd in ("onboard", "filament"):
        result = onboarding.run(a)
    elif a.cmd in ("library", "diagnose", "supports"):
        result = workbench.run(a)
    elif a.cmd == "printers":
        result = hardware.inventory(a.model)
    elif a.cmd == "settings":
        result = slicer_settings.run(a)
        ok = "unresolved" not in result
    elif a.cmd == "discover":
        result = studio_files.discover(a, jobs())
        ok = not result["gui"]["errors"] and result["job_matches"] is not False
    elif a.cmd == "coverage":
        result = slices.coverage_depth(a)
        ok = all(v["status"] == "meets-target" for v in result["points"])
    elif a.cmd == "estimate":
        result = estimates.read(a.file, a.plate, a.density, a.diameter)
        ok = result["status"] == "estimate"
    elif a.cmd == "inventory":
        with printlog.locked():
            result = inventory.run(a, jobs())
    elif a.cmd == "alert":
        result = alert_help.explain(a.model, a.warning, online=a.check_link)
    elif a.cmd == "shop":
        result = shop.run(a)
    elif a.cmd == "trial":
        result = trials.run(a)
    elif a.cmd == "presets":
        a.printer = inventory.resolve_printer(inventory.read(), jobs(), a.printer)
        result = hardware.catalog_for(machine(a)).choose(a.printer, machine(a), a.material, a.colour, slot_key(a.slot), a.confirm, setup=a.setup)
        ok = bool(result["selected"])
    elif a.cmd == "audit":
        result = profiles.Catalog().audit(a.project)
        ok = result["status"] == "match"
    elif a.cmd == "compare":
        result = slices.compare(slices.inspect(a.cli, a.plate), slices.inspect(a.gui, a.plate))
        ok = (
            not result["differences"]
            and not result["cli"]["errors"]
            and not result["gui"]["errors"]
            and not set(result["unassessed"]) - {"overrides"}
        )
    elif a.cmd == "preflight":
        a.printer = inventory.resolve_printer(inventory.read(), jobs(), a.printer)
        result = preflight(a, profiles.Catalog())
        result["job"] = update(a, result)
        result["support_checks"] = support_review.compact(result["support_checks"])
        result["gui"]["foundations"] = result["support_checks"][0]["check"]
        ok = not result["issues"]
        if a.brief:
            result = dict(job=result["job"], fleet=result["fleet"], name=a.job, printer=a.printer, plate=a.plate,
                          studio=metrics(result["gui"]), print_hours=result["print_hours"], inventory=result["inventory"], routes=result["routes"], changes=result["changes"],
                          settings_review=result["settings_review"], audit=result["audit"],
                          support_checks=support_review.brief(result["support_checks"]),
                          cosmetic=result.get("cosmetic"), in_place=result.get("in_place"),
                          regions=result["regions"], bed_targets=result["gui"]["bed_targets"],
                          targets=result["gui"]["targets"], constraints=result["constraints"],
                          batch=result["batch"], test_plan=result["test_plan"],
                          proof=result.get("proof"), self_review=result["self_review"], owner=result["owner"],
                          artwork=result["artwork"] or "unchecked", issues=result["issues"],
                          differences=result["differences"], unassessed=result["unassessed"],
                          next_step="Run printmax preview for this job and verify live spools, bed and options before asking for go"
                          if ok else "Hold. Resolve issues and repeat full preflight")
    elif a.cmd in ("fit", "inspect"):
        spec = json.loads(Path(a.spec).read_text()) if a.cmd == "fit" else None
        result = slices.inspect(a.file, a.plate, spec)
        ok = not result["errors"]
        if spec is not None:
            if not result["probes"]:
                raise ValueError("Provide at least one fit probe")
            ok = ok and all(p["status"] == "within-range" for p in result["probes"])
            if spec.get("simplified"):
                result["warning"] = (
                    "Check wall loops, flex length, ribs and infill. Simplification may change stiffness and retention."
                )
                ok = False
    else:
        result = update(a)
        if a.cmd == "finish" and (HOME / "watches" / a.id / "state.json").is_file():
            # Finish after the print log is durable and outside its lock. Media failures
            # must never change the print outcome or invite another send.
            try:
                movie = subprocess.run(
                    [sys.executable, "-B", str(WATCH), "finish", a.id], capture_output=True, text=True
                )
                result["watch"] = json.loads(movie.stdout)
            except (OSError, ValueError):
                result["watch"] = {"notice": f"Print logged. Retry printmax watch finish {a.id}."}
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if ok else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        StopIteration,
        OverflowError,
        subprocess.TimeoutExpired,
        zipfile.BadZipFile,
        ET.ParseError,
    ) as error:
        sys.exit(f"Unassessed. {error}")
