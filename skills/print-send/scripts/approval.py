"""Local visual readback. Approval is given by the owner in chat, never by this file."""

import base64
import html
import json
import math
import re
import secrets
import time
from pathlib import Path

import criteria
import print_card
import plate_image
import printlog
import profiles
import slices
import support_review


def configure(sub):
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


def brief(report):
    gui = report["gui"]
    return {
        "settings": gui["settings"],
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


def pairs(items, counts=False):
    out = {}
    for item in items:
        k, sep, v = item.partition("=")
        k, v = k.strip(), v.strip()
        if not k or len(k) > 160 or not sep or not v or len(v) > 500 or k in out:
            raise ValueError("Supply distinct name=value entries")
        if counts and (not v.isdecimal() or not 1 <= int(v) <= 1000000):
            raise ValueError("Use positive whole item quantities")
        out[k] = int(v) if counts else v
    return out


def options(a):
    return {"leveling": a.leveling, "flow_cal": a.flow_cal, "bed_temp": a.bed_temp}


def create(a, job, history, checksum, ledger):
    if job["state"] not in ("ready", "hold") or not job.get("brief"):
        raise ValueError("Run a fresh preflight before generating an approval")
    reviews = job.get("support_checks")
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
    if (
        not gui["unmapped_deposition"]
        and gui["object_layers"]
        and len(gui["object_layers"]) != sum(items.values())
    ):
        holds.append("object-count-review")
    if job.get("batch_size") and sum(items.values()) > job["batch_size"]:
        holds.append("plate-exceeds-order")
    if job["stage"] == "single-replacement" and sum(items.values()) != 1:
        holds.append("batch-evidence-required")
    if job["stage"] == "pilot" and sum(items.values()) != 1:
        holds.append("pilot-must-be-one-piece")
    if job["stage"] == "first-plate" and sum(items.values()) < 2:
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
                    "decisions",
                    "stage",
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


def verify(a, job, history, checksum):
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


MOTION_HOLDS = {
    "in-place-support-access": "Support removal is uncertain. Check the blocked approach on the indicated layer.",
    "in-place-support-near-joint": "Support paths approach the joint. Check that you can remove them without locking it.",
    "in-place-brim-near-joint": "The brim reaches a moving part. Inspect the gap on the first layer.",
    "in-place-skirt-near-joint": "The skirt may touch the assembly. Check its spacing.",
    "in-place-first-layer": "First-layer spread could close the gap.",
    "in-place-small-gap": "The sliced gap is smaller than requested.",
    "in-place-fused-path": "Paths from separate parts touch or overlap.",
    "in-place-rest-gap": "The parts are too close at rest.",
    "in-place-travel": "The joint loses clearance during movement.",
    "in-place-capture-unverified": "The lift test missed the intended retainer.",
    "in-place-stop-unverified": "Check the end stops. The model moves beyond a specified stop.",
    "in-place-spec-required": "Identify the moving parts and required clearance.",
    "in-place-unassessed": "Joint clearance remains unverified.",
    "in-place-unassigned-path": "A path crosses or misses a part boundary. Verify alignment and inspect for fused parts.",
    "in-place-missing-island": "A section of the design has no matching paths.",
    "in-place-outline-unverified": "The sliced perimeter differs from the design.",
}


def motion_section(motion, image):
    if not motion:
        return ""
    lines = []
    for row in motion.get("joints", []):
        span, unit = (row["slide_mm"], " mm") if "slide_mm" in row else (row["swing_deg"], "°")
        lines.append(f'{row["name"]} · {span[0]:g} to {span[1]:g}{unit} · {row["samples"]} poses · '
                     f'{row["failing_samples"]} below target')
        worst = row["worst"]
        if row["failing_samples"]:
            lines.append(f'Tightest pose at {worst["at"]:g}{unit} · shell {row["moving"]} against '
                         f'{worst["other"]} · {worst["gap_mm"]:.3f} mm')
    if "min_gap_mm" in motion:
        lines.append(f'Minimum required gap {motion["min_gap_mm"]:g} mm')
    for key, title in (("closest", "Closest paths"), ("first_layer", "First layer after spread"),
                       ("stacked", "Vertical gap")):
        hit = motion.get("minima", {}).get(key)
        if hit:
            gap = hit["after_spread_mm"] if key == "first_layer" else hit["gap_mm"]
            lines.append(f'{title} · {gap:.3f} mm at layers {hit["layers"][0]} and {hit["layers"][1]}')
    for reason, event in motion.get("first_events", {}).items():
        xy = event.get("witness", {}).get("xy_mm") or event.get("xy_mm")
        label = reason.removeprefix("in-place-").replace("-", " ").capitalize()
        lines.append(f'{label} · first seen on layer {event["layer"]}' + (f' at X {xy[0]:.2f}, Y {xy[1]:.2f}' if xy else ""))
    summary = ("<div><ul>" + "".join(f"<li>{html.escape(s)}</li>" for s in lines) +
               "</ul><p>" + html.escape(motion["next_step"]) + "</p></div>")
    title = "<h2>Print-in-place joints</h2>"
    hit = motion.get("detail")
    if not image or not hit:
        return title + summary
    x, y = hit["xy_mm"]
    i, j = hit["layers"]
    layers = f"layer {i}" if i == j else f"layers {i} and {j}"
    caption = f'Circled gap {hit["gap_mm"]:.3f} mm on {layers} at X {x:.2f}, Y {y:.2f}.'
    if any(isinstance(part, str) for part in hit["pair"]):
        caption += " Orange marks temporary material."
    figure = (f'<figure><img src="data:image/png;base64,{html.escape(image)}" '
              f'alt="Circled toolpath gap"><figcaption>{caption}</figcaption></figure>')
    return title + "<section>" + figure + summary + "</section>"


def problems_for(card):
    explanations = {
        **MOTION_HOLDS,
        "skill-version-mismatch": "Run printmax fleet and refresh stale skills before sending.",
        "bridge-finish-review-required": "Inspect short bridges and partially backed walls. Compare orientation and local support before accepting finish risk.",
        "surface-review-required": "Inspect wall starts and speed transitions with finish-check. Record the surface review against this slice.",
        "show-faces-required": "Specify each visible side using --show-face in plate coordinates.",
        "outer-wall-paths-unverified": "Export a labelled slice with outer walls before approval.",
        "stability-review-required": "Review adhesion risk. Compare orientation and adhesion aids. Verify first-layer paths and joint clearance before approval.",
        "self-review-required": "Complete the model and function review.",
        "design-required": "Compare the artwork with the intended design.",
        "missing-intended-colour": "Verify the intended colours against the loaded spools.",
        "artwork-required": "Check the thin strokes in Studio.",
        "artwork-mismatch": "The selected spool or surface colour is wrong. Fix the assignment first.",
        "artwork-thin": "The colour is shallower than requested.",
        "artwork-unassessed": "An artwork point could not be verified.",
        "project-filament_scarf_seam_type": "Resolve the scarf seam difference between project and slice.",
        "object-count-review": "The quantity differs from the sliced object IDs. Check grouping in Studio.",
        "bed-target-mismatch": "The first bed target differs from the selected temperature.",
        "slice-discrepancy": "Review the Studio and CLI estimates and settings below.",
    }
    return list(card.get("warnings", [])) + [
        explanations.get(k, k.replace("-", " ").replace("_", " ").capitalize() + ".")
        for k in card["holds"] if k != "live-warning"
    ]


def render(card, png, reviews, joint_image=None):
    def esc(value):
        return html.escape(str(value))

    def show(value):
        return " · ".join(map(str, value)) if isinstance(value, list) else str(value)

    def rows(pairs):
        return "".join(f"<li><b>{esc(k)}</b> {esc(show(v))}</li>" for k, v in pairs)

    def temp(phases):
        first, later = (" / ".join(f"{v:g}" for v in phase) for phase in phases)
        if not first and not later:
            return "Target unavailable"
        if not first:
            return later + " °C on later layers"
        if not later:
            return first + " °C on layer 1"
        return (first if first == later else first + " → " + later) + " °C"

    e, s, studio = card["evidence"], card["evidence"]["settings"], card["studio"]

    def setting(k, suffix=""):
        return show(s[k]) + suffix if s.get(k) else "Unknown"

    secs = studio["seconds"]
    duration = f"{secs // 3600}h {secs // 60 % 60:02d}m" if secs else "Time unknown"
    cost = card["material_cost"]
    price = f" · {cost['currency']} {cost['amount']:.2f} in filament" if cost else ""
    src = base64.b64encode(png).decode()
    items = " · ".join(f"{qty} × {esc(name)}" for name, qty in card["items"].items())
    title = (
        "Hold for review" if card["holds"] else "Check live settings before approval"
    )
    colours = []
    for tool, route in card["routes"].items():
        shade = route["slice_colour"] or "unknown"
        swatch = (
            f'<i style="background:{shade}"></i>'
            if re.fullmatch(r"#[0-9A-Fa-f]{6}", shade)
            else ""
        )
        preset = next(
            (
                p
                for p in card["presets"]
                if p["slot"].casefold() == route["slot"].casefold()
            ),
            {},
        )
        phases = temp(e["targets"][tool])
        weights = card.get("filament_grams") or []
        if int(tool) < len(weights):
            phases += f" · {weights[int(tool)]:g} g"
        colours.append(
            f"<li>{swatch} <b>{esc(route['slot'])}</b> {esc(shade)} · {esc(phases)}<br><small>{esc(preset.get('name', 'Preset unverified'))} · {esc(preset.get('reason', 'unknown'))}</small></li>"
        )
    regions = []
    for r in e["regions"]:
        location = ""
        if "location" in r:
            x, y = r["location"]
            location = f" · XY {x:g}, {y:g} mm"
        status = "Unverified"
        if r["assignment"] == "wrong":
            status = "Wrong filament"
        elif r["coverage"] == "missing":
            status = "Missing paths"
        elif r["depth"] == "thin":
            status = "Too thin"
        elif (
            r["depth"] == "meets target"
            and r["coverage"] == "present"
            and r["assignment"] == "match"
        ):
            status = "Meets target"
        note = f"Expected {r['slot']} {r['colour'].upper()}"
        if r["assignment"] == "match":
            note = f"{r['slot']} matches"
        elif r["assignment"] == "wrong" and "location" in r:
            note += f" · observed {r.get('observed_slot') or '?'} {r.get('observed_colour') or '?'}"
        if "cells" in r:
            note += (
                f" · {r['thin_cells']} thin, {r['wrong_cells']} wrong tool, "
                f"{r['missing_cells']} missing, {r['ambiguous_cells']} ambiguous of {r['cells']} samples"
            )
        depth = r["depth"]
        if r.get("measured_mm") is not None:
            depth = f"{r['measured_mm']:g} mm"
        result = f"{note} · coverage {r['coverage']} · depth {depth} · minimum {r['minimum_mm']:g} mm"
        style = "met" if status == "Meets target" else "issue"
        regions.append(
            f'<li><strong class="{style}">{status}</strong> <b>{esc(r["role"])}</b>'
            f"<small>{esc(location)}</small><br>{esc(result)}</li>"
        )
    fields = {
        "layer_height": "Layer height",
        "wall_loops": "Walls",
        "sparse_infill_density": "Infill",
        "enable_support": "Supports",
        "wall_generator": "Wall generator",
        "initial_layer_speed": "First layer speed",
    }

    def label(k):
        return fields.get(k, k.replace("_", " ").capitalize())

    opts = card["options"]
    settings = [
        (
            "Layers",
            setting("layer_height", " mm") + " · " + setting("wall_loops", " walls"),
        ),
        (
            "Infill",
            setting("sparse_infill_density") + " " + setting("sparse_infill_pattern"),
        ),
        ("Wall generator", setting("wall_generator").capitalize()),
        ("Supports", {"0": "Off", "1": "On"}.get(setting("enable_support"), "Unknown")),
        (
            "Surface",
            "Fuzzy skin "
            + setting("fuzzy_skin").replace("_", " ")
            + " · brim "
            + setting("brim_type").replace("_brim", ""),
        ),
        ("Bed", setting("curr_bed_type") + " · " + temp(e["bed_targets"])),
        ("Start target", f"{opts['bed_temp']} °C"),
    ]
    decisions = [
        (label(d["setting"]), show(d["value"]) + " — " + d["reason"])
        for d in card["decisions"]
    ]
    overrides = [
        (label(k), f"{show(v[0])} → {show(v[1])}")
        for k, v in e["process_overrides"].items()
    ]
    problems = " ".join(problems_for(card))
    view = card["projection"]
    focus = view["focus"] or {"zoom": 1, "cx": 0.5, "cy": 0.5}
    shift = f"translate({50 - 100 * focus['cx']:.2f}%,{50 - 100 * focus['cy']:.2f}%)"
    changes = rows(overrides) or "<li>No compared process differences recorded.</li>"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>Print review · {esc(card["job"])}</title>
<style>
{support_review.CSS}
body{{margin:0 auto;max-width:820px;padding:14px;color:#193538;background:#fbfcfb;font:14px/1.46 system-ui;overflow-wrap:anywhere}}
h1{{font-size:24px;margin:8px 0 0;letter-spacing:-.7px}}h2{{font-size:15px;margin:12px 0 3px}}
small,figcaption{{font-size:12px;color:#486367}}figure{{margin:0}}.map{{overflow:hidden;border-radius:12px;position:relative;background:#dfe5ea}}
img{{display:block;width:100%}}input#zoom:checked~.map img{{transform:scale({focus["zoom"]}) {shift}}}
input{{margin:12px 4px 9px 0;accent-color:#11685c}}label{{font-size:13px;cursor:pointer}}figcaption{{margin-top:6px}}
section{{display:grid;grid-template-columns:1fr 1.15fr;gap:24px}}ul{{padding:0;margin:0;list-style:none}}
li{{padding:2px 0}}i{{display:inline-block;width:12px;height:12px;border-radius:50%;border:1px solid #819b9a;vertical-align:middle}}
aside{{background:#fff0d4;padding:12px 16px;border-radius:12px;margin:14px 0 4px}}details{{padding:9px 0;border-top:1px solid #cddbd8}}summary{{cursor:pointer;font-weight:600}}pre{{white-space:pre-wrap;font-size:12px}}
strong{{display:inline-block;font-size:12px;line-height:1.7;padding:0 7px;margin:4px 5px 1px 0;border-radius:6px}}.met{{color:#075649;background:#d9eee7}}.issue{{color:#8a3609;background:#ffead0}}
.spools{{display:grid;grid-template-columns:1fr 1fr;gap:5px 15px;margin-bottom:9px}}
@media(max-width:590px){{section,.spools{{display:block}}.map{{max-width:335px;margin:auto}}}}
</style><small>3D PRINT MAX · {esc(card["printer"])} · {esc(setting("printer_settings_id"))} · Plate {card["plate"]}</small>
<h1>{items}</h1><b>{duration} · {esc(studio["grams"])} g · {studio["layers"]} layers{esc(price)}</b> <small>Studio estimate</small>
<aside><b>{title}</b> · {esc(problems or "Review the Studio preview and live controls.")}<br>
<small>Still to verify · {esc(", ".join(card["unverified"] + ["physical spools", "printer status"]))}</small></aside>
<section><figure><input type="checkbox" id="zoom" {"checked" if focus["zoom"] > 1.1 else ""}><label for="zoom">Fit paths to view</label>
<div class="map"><img alt="Depositing paths viewed from above" src="data:image/png;base64,{src}"></div><figcaption>Toolpath centres · {view["omitted"]} omitted. Purge and tower excluded. Check widths in Studio.</figcaption></figure>
<div><h2>Settings from the plate</h2><ul>{rows(settings)}</ul>
<h2>Changes from the preset</h2><ul>{changes}</ul>
<h2>AI choices and reasons</h2><ul>{rows(decisions) or "<li>No AI choices recorded.</li>"}</ul>
<h2>At the printer</h2><ul>{rows([("Levelling", opts["leveling"] + " · flow calibration " + opts["flow_cal"]), ("Pause layers", card["pause_layers"] or "None"), ("Watch", card["monitoring"])])}</ul></div></section>
{motion_section(card["evidence"].get("in_place"), joint_image)}
{("<h2>Visible surfaces</h2><pre>" + esc(json.dumps(card["cosmetic"], indent=2)) + "</pre>") if card.get("cosmetic") else ""}
{support_review.section(reviews)}
<h2>Filament routes · nozzle targets</h2><ul class="spools">{"".join(colours)}</ul>
<h2>Colour checks</h2><ul>{"".join(regions) or "<li>No artwork measurements supplied.</li>"}</ul>
<p><small>Nominal paths only. Verify opacity on a cooled sample. No print is sent from this file.</small></p>
<details><summary>Design requirements, preset audit and evidence</summary><pre>{esc(json.dumps(card, indent=2, ensure_ascii=False))}</pre></details>
<small>Studio G-code · {card["gcode_sha256"][:16]}</small></html>"""
