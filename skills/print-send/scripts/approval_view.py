"""HTML and plain-language explanations for an already assembled approval card."""

import base64
import html
import json
import re
import alert_help
from collections.abc import Iterable
from typing import Any

import support_review

Record = dict[str, Any]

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


def motion_section(motion: Record | None, image: str | None) -> str:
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
    summary: str = ("<div><ul>" + "".join(f"<li>{html.escape(s)}</li>" for s in lines) +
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


def problems_for(card: Record) -> list[str]:
    explanations = {
        **MOTION_HOLDS,
        "skill-version-mismatch": "Run printmax fleet and refresh stale skills before sending.",
        "handedness-required": "Supply the retained mate and directional probes for every replacement part.",
        "handedness-target-changed": "Restore the original mate, part names and feature targets. Review a changed design as a new job.",
        "handedness-invalid": "Check the original reference hash and use rotations and translations only.",
        "handedness-unverified": "Check the sliced anchor, intended feature and opposite side before printing.",
        "support-removal-review-required": "Check the support material, cutter access, fragment exit and risk to delicate details before sending.",
        "support-tool-mismatch": "Support tool selection differs from the declared assignment. Verify the interface in Studio and re-slice.",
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


def render(card: Record, png: bytes, reviews: list[Record], joint_image: str | None = None) -> str:
    def esc(value: object) -> str:
        return html.escape(str(value))

    def show(value: object) -> str:
        return " · ".join(map(str, value)) if isinstance(value, list) else str(value)

    def rows(pairs: Iterable[tuple[str, object]]) -> str:
        return "".join(f"<li><b>{esc(k)}</b> {esc(show(v))}</li>" for k, v in pairs)

    def temp(phases: Iterable[Iterable[float]]) -> str:
        first, later = (" / ".join(f"{v:g}" for v in phase) for phase in phases)
        if not first and not later:
            return "Target unavailable"
        if not first:
            return later + " °C on later layers"
        if not later:
            return first + " °C on layer 1"
        return (first if first == later else first + " → " + later) + " °C"

    e, s, studio = card["evidence"], card["evidence"]["settings"], card["studio"]

    def setting(k: str, suffix: str = "") -> str:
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
        preset: Record = next(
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

    def label(k: str) -> str:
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
{alert_help.section(card.get("warning_help", []))}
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
