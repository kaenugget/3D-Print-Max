"""Local visual readback. Approval is given by the owner in chat, never by this file."""

import argparse
from collections.abc import Callable, Iterable, Mapping
from typing import Literal, overload
import json
import math
import re
import alert_help
import secrets
import time
from pathlib import Path

from approval_view import Record, problems_for, render
from stock_inputs import Ledger
from stock_plan import HistoryJob
import criteria
import preview_notes
import print_card
import plate_image
import printlog
import profiles
import slices
import support_review


Checksum = Callable[[str | Path], str]


def configure(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    p = sub.add_parser(
        "preview", help="Build a private visual approval from the exact Studio export"
    )
    p.add_argument("id")
    p.add_argument("--gui", required=True)
    p.add_argument("--layer", type=int, default=1, help="Show this sliced layer (1-based)")
    p.add_argument(
        "--brief",
        action="store_true",
        help="Keep detailed evidence in the local report",
    )
    p.add_argument(
        "--item",
        required=True,
        action="append",
        metavar="NAME=COUNT",
        help="Name and quantity checked in Studio on this plate, repeat per item",
    )
    p.add_argument(
        "--decision",
        action="append",
        default=[],
        metavar="SETTING=WHY",
        help="Reason for a chosen setting. Values come from this slice.",
    )
    p.add_argument("--trial", action="append", default=[], choices=("support", "brim", "texture"),
                   help="Show optional trials without applying them. Repeat for multiple goals.")
    p.add_argument("--warning", action="append", default=[], help="Unresolved live warning or check. Repeat for each. Blocks approval.")
    p.add_argument("--warnings-resolved", help="Record fresh evidence resolving previous live warnings. Repeat --warning for anything still open.")
    p.add_argument("--price-kg", type=float, help="Blended filament price per kg")
    p.add_argument(
        "--currency",
        default=None,
        help="Three-letter currency code for the material estimate",
    )
    p.add_argument(
        "--watch", choices=("off", "quiet", "smart", "detailed"), default="off"
    )
    p.add_argument("--leveling", choices=("on", "off", "auto"), required=True)
    p.add_argument("--flow-cal", choices=("on", "off", "auto", "none"), required=True)
    p.add_argument("--bed-temp", type=int, required=True)


def brief(report: Record) -> Record:
    gui = report["gui"]
    return {
        "settings": gui["settings"],
        "support_layers": len(gui.get("support_layers", [])),
        "in_place": report.get("in_place"),
        "targets": gui["targets"],
        "bed_targets": gui["bed_targets"],
        "printable_area": gui["printable_area"],
        "tool_changes": len(gui["tool_changes"]),
        "object_ids": sorted(gui["object_layers"]),
        "partial_object_ids": gui["unmapped_deposition"],
        "regions": report["regions"],
        "plate_audit": report["audit"]["status"],
        "preset_overrides": report["audit"]["installed_changes"],
        "profile_temperatures": report["audit"]["temperatures"],
        "process_overrides": report["audit"]["process_overrides"],
        "object_overrides": report["project_overrides"],
        "export_audit": report.get("export_audit", {}).get("status"),
        "layer_steps": gui["layer_steps"],
        "previous_adhesion_issue": report["settings_review"].get("previous_adhesion_issue"),
        "stability": gui["footprint"]["stability"],
        "first_layer": gui["footprint"].get("warning"),
        "reasons": {
            k: (p["selected"] or {}).get("reason")
            for k, p in report["profiles"].items()
        },
    }


@overload
def pairs(items: Iterable[str], counts: Literal[True]) -> dict[str, int]: ...


@overload
def pairs(items: Iterable[str], counts: Literal[False] = False) -> dict[str, str]: ...


def pairs(items: Iterable[str], counts: bool = False) -> Mapping[str, str | int]:
    out: dict[str, str | int] = {}
    for item in items:
        k, sep, v = item.partition("=")
        k, v = k.strip(), v.strip()
        if not k or len(k) > 160 or not sep or not v or len(v) > 500 or k in out:
            raise ValueError("Supply distinct name=value entries")
        if counts and (not v.isdecimal() or not 1 <= int(v) <= 1000000):
            raise ValueError("Use positive whole item quantities")
        out[k] = int(v) if counts else v
    return out


def options(a: argparse.Namespace) -> dict[str, str | float]:
    return {"leveling": a.leveling, "flow_cal": a.flow_cal, "bed_temp": a.bed_temp}


def create(a: argparse.Namespace, job: Record, history: list[HistoryJob], checksum: Checksum, ledger: Ledger) -> Record:
    if job["state"] not in ("ready", "hold") or not job.get("brief"):
        raise ValueError("Run a fresh preflight before generating an approval")
    reviews = job.get("support_checks") or []
    support_review.verify(reviews and reviews[0].get("check"), job)
    if (
        job["gui_sha"] != checksum(a.gui)
        or job["project_sha"] != checksum(job["project"])
        or any(checksum(k) != v for k, v in job["evidence"].items())
        or job["constraints"] != criteria.current(job["case"])
    ):
        raise ValueError("A reviewed input changed. Repeat preflight.")
    info = job["brief"]
    if "in_place" not in job.get("requirements", {}):
        raise ValueError("Run current preflight to check for moving joints")
    settings = info["settings"]
    image = plate_image.Views(
        info["printable_area"], settings.get("filament_colour", []), a.layer
    )
    gui = slices.inspect(a.gui, job["plate"], drawing=image, budget=True)
    model = plate_image.thumbnail(a.gui, job["plate"])
    if not 1 <= a.layer <= gui["layers"]:
        raise ValueError(f"Choose a layer from 1 to {gui['layers']}")
    layer = image.section.png() if image.number == gui["layers"] and image.section.drawn else None
    if gui["sha256"] != job["sha"] or job["gui_sha"] != checksum(a.gui):
        raise ValueError("Plate changed during review")
    items = pairs(a.item, True)
    choices = pairs(a.decision)
    decisions = []
    for k, reason in choices.items():
        if k not in settings:
            raise ValueError("Decision needs a setting recorded in this slice: " + k)
        decisions.append({"setting": k, "value": settings[k], "reason": reason})
    price = a.price_kg
    if (price is None) != (a.currency is None) or (
        price is not None
        and (
            not re.fullmatch("[A-Z]{3}", a.currency)
            or not math.isfinite(price)
            or not 0 <= price <= 1000000
        )
    ):
        raise ValueError(
            "Use a nonnegative --price-kg and three-letter --currency together"
        )
    grams = gui["grams"]
    cost = (
        {
            "amount": round(price * grams / 1000, 2),
            "currency": a.currency,
            "per_kg": price,
        }
        if price is not None and grams is not None
        else None
    )
    import inventory
    stock = inventory.plan(inventory.reconcile(ledger, history), job["printer"], job["nozzle"],
                           job["routes"], gui, a.flow_cal, history)
    job["inventory"] = stock
    if stock["tracked"]:
        job["layer_e"] = gui["layer_e_mm"]
        job["extrusion"] = dict(labelled_mm=gui["labelled_extrusion_mm"], startup_positive_e_mm=gui["startup_positive_e_mm"])
    holds = list(stock["holds"]) + list(job["issues"]) + gui["errors"] + reviews[0]["check"]["holds"]
    if info.get("stability") != gui["footprint"]["stability"]:
        raise ValueError("Repeat preflight with the current stability checks")
    if not image.drawn:
        holds.append("no-plate-paths")
    initial = gui["bed_targets"][0]
    if not 0 <= a.bed_temp <= 200 or (initial and initial != [a.bed_temp]):
        holds.append("bed-target-mismatch")
    item_count = sum(items.values())
    if (
        not gui["unmapped_deposition"]
        and gui["object_layers"]
        and len(gui["object_layers"]) != item_count
    ):
        holds.append("object-count-review")
    if job.get("batch_size") and item_count > job["batch_size"]:
        holds.append("plate-exceeds-order")
    if job["stage"] == "single-replacement" and item_count != 1:
        holds.append("batch-evidence-required")
    if job["stage"] == "pilot" and item_count != 1:
        holds.append("pilot-must-be-one-piece")
    if job["stage"] == "first-plate" and item_count < 2:
        holds.append("check-representative-plate")
    job["items"] = items
    holds.extend(criteria.check_batch(job, history))
    if any(not w.strip() or len(w) > 500 for w in a.warning):
        raise ValueError("Use a nonempty warning of up to 500 characters")
    if a.warnings_resolved is not None and not a.warnings_resolved.strip():
        raise ValueError("Explain how the previous warnings were resolved")
    previous = job.get("live_warnings", [])
    if a.warnings_resolved:
        job.setdefault("warning_history", []).append({"warnings": previous, "resolution": a.warnings_resolved})
        previous = []
    job["live_warnings"] = list(dict.fromkeys(previous + a.warning))
    if job["live_warnings"]:
        holds.append("live-warning")
    unknown = list(job["unassessed"])
    if job["requirements"]["in_place"]:
        unknown.append("cooled travel, play and retention")
        motion = info.get("in_place") or {}
        if not motion.get("joints") or motion.get("gcode_sha256") != gui["sha256"]:
            holds.append("in-place-unassessed")
        holds.extend(motion.get("holds", []))
    if not initial:
        unknown.append("bed target absent from paths, verify the dialog value")
    if not image.known:
        unknown.append("bed dimensions absent, map uses a 320 mm window")
    if image.missing or image.unknown:
        unknown.append("incomplete path map, check the actual Studio Preview")
    if not job["clear_until"] > time.time():
        unknown.append("plate clearance")
    if job["stage"] in ("pilot", "first-plate", "repeat") and (
        not gui["object_layers"] or gui["unmapped_deposition"]
    ):
        unknown.append("object grouping, count all copies in Studio")
    if not cost:
        unknown.append("material cost")
    card = {
        "job": job["name"],
        "printer": job["printer"],
        "plate": job["plate"],
        "items": items,
        "studio": job["metrics"]["gui"],
        "cosmetic": job.get("cosmetic"),
        "inventory": stock,
        "filament_grams": gui.get("filament_grams"),
        "cli": job["metrics"]["cli"],
        "differences": job["differences"],
        "material_cost": cost,
        "options": options(a),
        "monitoring": a.watch,
        "pause_layers": job["pause_layers"],
        "routes": job["routes"],
        "presets": [
            {"name": m["preset"], "reason": m["reason"], "slot": m["key"][-1]}
            for m in job["mappings"]
        ],
        "decisions": decisions,
        "comparison": preview_notes.comparison(job, history, decisions),
        "trials": preview_notes.trials(job, a.trial),
        "evidence": info,
        "projection": image.evidence(),
        "embedded_model_preview": model is not None,
        "layer_view": {"number": a.layer, "z_mm": image.height,
                       "available": layer is not None, **image.section.evidence()},
        "support_checks": support_review.compact(reviews),
        "constraints": job["constraints"],
        "self_review": job["self_review"],
        "sample": job["sample"],
        "stage": job["stage"],
        "holds": sorted(set(holds)),
        "unverified": unknown,
        "warnings": job["live_warnings"],
        "warning_help": [alert_help.explain((settings.get("printer_settings_id") or [""])[0], w)
                         for w in job["live_warnings"]],
        "warning_history": job.get("warning_history", []),
        "gcode_sha256": job["sha"],
        "gui_sha256": job["gui_sha"],
        "project_sha256": job["project_sha"],
    }
    folder = Path(printlog.HOME) / "approvals" / job["id"] / secrets.token_hex(8)
    folder.mkdir(mode=0o700, parents=True)
    png = image.png()
    if model:
        (folder / "model.png").write_bytes(model)
    if layer:
        (folder / "layer.png").write_bytes(layer)
    for name, payload in (
        ("plate.png", png),
        ("summary.html", print_card.render(card, png, problems_for(card), model=model, layer=layer, playback=image.playback(gui["layers"])).encode()),
        ("review.html", render(card, png, reviews, job.get("joint_image")).encode()),
        ("review.json", json.dumps(card, indent=2, allow_nan=False).encode()),
    ):
        (folder / name).write_bytes(payload)
    hashes = {str(p): checksum(p) for p in folder.iterdir()}
    key = profiles.fingerprint([job["key"], card, hashes]) if not holds else None
    job.update(
        approval={
            "key": key,
            "support_digest": job["support_digest"],
            "filament_grams": gui.get("filament_grams"),
            "options": options(a),
            "files": hashes,
            "watch": a.watch,
            "created": time.time(),
            "cost": cost,
        }
        if key
        else None
    )
    return {
        "approval": key,
        "report": str(folder / "review.html"),
        "visual": str(folder / "summary.html"),
        "image": str(folder / "plate.png"),
        "model_image": str(folder / "model.png") if model else None,
        "layer_image": str(folder / "layer.png") if layer else None,
        "receipt": str(folder / "review.json"),
        "summary": (
            {
                k: card[k]
                for k in (
                    "job",
                    "printer",
                    "plate",
                    "items",
                    "cosmetic",
                    "inventory",
                    "studio",
                    "material_cost",
                    "options",
                    "monitoring",
                    "pause_layers",
                    "routes",
                    "decisions", "comparison", "trials",
                    "stage",
                    "warnings", "warning_help",
                    "holds",
                    "unverified",
                )
            }
            | {"stability": info["stability"], "regions": info["regions"], "support_checks": support_review.brief(card["support_checks"]),
               "in_place": info.get("in_place")}
        )
        if a.brief
        else card,
        "next_step": "Resolve holds and repeat review."
        if holds
        else "Show the plate and choices. Check Studio Preview, live slots, printer, bed and start options. Wait for explicit go.",
    }


def verify(a: argparse.Namespace, job: Record, history: list[HistoryJob], checksum: Checksum) -> None:
    receipt = job.get("approval")
    if (
        not receipt
        or "stability" not in (job.get("brief") or {})
        or "in_place" not in job.get("requirements", {})
        or not job.get("support_digest")
        or receipt.get("support_digest") != job["support_digest"]
        or not a.approval
        or a.approval != receipt["key"]
        or receipt["options"] != options(a)
        or not 0 <= time.time() - receipt["created"] <= 900
        or any(checksum(p) != h for p, h in receipt["files"].items())
        or criteria.current(job["case"]) != job["constraints"]
        or criteria.check_batch(job, history)
    ):
        raise ValueError(
            "Missing, changed or stale approval evidence. Repeat review and obtain a fresh go."
        )
