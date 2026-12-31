"""Local plate evidence. Trial slices can explain a failure but cannot clear a send hold."""

import html
import json
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import correction
import foundations
import profiles
import slices


def configure(sub):
    p = sub.add_parser(
        "support-check",
        help="Locate unsupported starts and bridge ends in a Studio slice",
    )
    p.add_argument("file", type=Path)
    p.add_argument("--intent", default="", help="Describe moving gaps before trying support alternatives")
    p.add_argument("--plate", type=int, default=1)
    p.add_argument(
        "--out",
        type=Path,
        help="New private folder for the HTML proof and measurements",
    )
    p.add_argument("--alternative", action="append", type=Path, default=[],
                   help="Fresh Studio trial of a locally supported, rotated or redesigned project copy")
    option = p.add_mutually_exclusive_group()
    option.add_argument(
        "--project",
        type=Path,
        help="Trial support settings on disposable copies if held",
    )
    option.add_argument(
        "--compare", type=Path, help="Compare a second exported slice offline"
    )


def summary(check):
    return {
        **check,
        "examples": {
            k: [{a: b for a, b in item.items() if a != "view_png"} for item in items]
            for k, items in check["examples"].items()
        },
    }


def entry(name, info, **extra):
    return dict(
        name=name,
        settings={k: info["settings"].get(k) for k in slices.SUPPORT},
        grams=info["grams"],
        seconds=info["seconds"],
        check=info["foundations"],
        **extra,
    )


def trials(path, plate, base, catalog, headless, checksum):
    """Force a fresh independent slice for each alternative. Never reuse embedded toolpaths."""
    check = base["foundations"]
    if not check["holds"] and not check.get("finish_review"):
        return []
    if check["unassessed"]:
        return [
            {
                "name": "Studio trials",
                "unavailable": "Resolve missing path evidence first.",
            }
        ]
    results = []
    try:
        original = checksum(path)
        if catalog.audit(path)["status"] != "match":
            raise ValueError("Resolve the factory script audit first.")
        with zipfile.ZipFile(path) as source:
            cfg = json.loads(source.read(correction.CONFIG))
            overrides = slices.overrides(source)
            if overrides is None:
                raise ValueError("Object settings unavailable.")
            if any(
                base["settings"].get(k) != [cfg.get(k)]
                for k in ("printer_settings_id", "print_settings_id")
            ):
                raise ValueError(
                    "Verify the project and slice use the same printer and process."
                )
        # Keep per-object opt-outs on mixed plates. When the entire project has supports
        # off, compare a temporary global enablement. Never alter the owner's project.
        settings = {"support_on_build_plate_only": "0"}
        if cfg.get("enable_support") != "1" and not any(
            k == "enable_support" and v == "1" for _, _, k, v in overrides
        ):
            settings["enable_support"] = "1"
        if check.get("finish_review") or any("bridge" in k for k in check["holds"]):
            settings["bridge_no_support"] = "0"
        variants = [
            ("Allow support on the model", settings),
            (
                "Snug supports at 50°",
                dict(
                    settings,
                    support_type="normal(auto)",
                    support_style="snug",
                    support_threshold_angle="50",
                ),
            ),
            (
                "Tree supports on the model",
                dict(settings, support_type="tree(auto)", support_style="default"),
            ),
        ]
        for name, requested in variants:
            if len(results) >= 2:
                break
            if all(cfg.get(k) == v for k, v in requested.items()) and not any(
                k in requested and requested[k] != v for _, _, k, v in overrides
            ):
                continue
            try:
                with tempfile.TemporaryDirectory(prefix="printmax-support-") as tmp:
                    trial = Path(tmp) / "trial.3mf"
                    _, changes, _ = correction.patch(
                        path, trial, requested, support_trial=True
                    )
                    if catalog.audit(trial)["status"] != "match":
                        raise ValueError("Trial script audit failed")
                    info = headless(trial, plate, foundations=True)
                    for k, v in requested.items():
                        if info["settings"].get(k) != [v] or any(
                            key == k and actual != v
                            for _, _, key, actual in info.get("overrides") or []
                        ):
                            raise ValueError("Studio did not retain " + k)
                    if any(
                        info["settings"].get(k) != base["settings"].get(k)
                        for k in (
                            "printer_settings_id",
                            "nozzle_diameter",
                            "layer_height",
                            "print_settings_id",
                            "filament_settings_id",
                        )
                    ):
                        raise ValueError("Slicing profile changed during comparison")
                    results.append(entry(name, info, changes=changes))
            except (
                OSError,
                ValueError,
                KeyError,
                subprocess.SubprocessError,
                zipfile.BadZipFile,
                ET.ParseError,
            ) as e:
                results.append({"name": name, "unavailable": str(e)})
        if checksum(path) != original:
            raise ValueError("Project changed during trials.")
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError) as e:
        return [{"name": "Studio trials", "unavailable": str(e)}]
    return results


def verify(check, job, *, require_clear=False):
    if (
        not check
        or check.get("schema") != foundations.VERSION
        or check.get("gcode_sha256") != job["sha"]
        or profiles.fingerprint(check) != job.get("support_digest")
        or (
            require_clear and (check.get("removal", {}).get("review") or (job.get("self_review") or {}).get("removal_required"))
            and not (job.get("self_review") or {}).get("removal_review")
        )
        or (
            require_clear and check.get("finish_review")
            and not (job.get("self_review") or {}).get("bridge_review")
        )
        or (
            require_clear
            and (check["status"] != "checked" or check["holds"] or check["unassessed"])
        )
    ):
        raise ValueError(
            "Missing, stale or held layer support evidence. Repeat preflight."
        )


def compact(rows):
    return [dict(r, check=summary(r["check"])) if "check" in r else r for r in rows]


def brief(rows):
    """Keep chat output small. The local receipt retains other examples and trial settings."""
    result = []
    for row in rows:
        check = row.get("check")
        if not check:
            result.append(row)
            continue
        locations = {
            kind: examples[0]
            for kind, examples in check["examples"].items()
            if examples
        }
        result.append(
            {
                "name": row["name"],
                "finish_review": check.get("finish_review", False),
                "status": check["status"],
                "layers_checked": check["layers_checked"],
                "holds": check["holds"],
                "counts": check["counts"],
                "removal": check.get("removal"),
                "unassessed": check["unassessed"],
                "first_locations": locations,
            }
        )
    return result


def run(a, headless, checksum):
    if a.plate < 1:
        raise ValueError("Choose a positive plate")
    info = slices.inspect(a.file, a.plate, foundations=True)
    rows = [entry("Selected slice", info)]
    if a.compare:
        rows.append(
            entry(
                "Comparison slice", slices.inspect(a.compare, a.plate, foundations=True)
            )
        )
    if a.project:
        import intent
        with zipfile.ZipFile(a.project) as archive:
            text = " ".join((a.intent, a.file.stem, a.project.stem, intent.labels(archive)))
        if intent.plan.in_place(text):
            rows.append(dict(name="Studio trials",
                             unavailable="Moving gaps need printmax in-place. Check a manually scoped support layout."))
        else:
            rows.extend(
                trials(a.project, a.plate, info, profiles.Catalog(), headless, checksum)
            )
    if len(a.alternative) > 4:
        raise ValueError("Compare at most four alternative projects")
    for index, project in enumerate(a.alternative, 1):
        name = f"Alternative {index}"
        before = checksum(project)
        if profiles.Catalog().audit(project)["status"] != "match":
            rows.append(dict(name=name, unavailable="Resolve the alternative's factory script audit first."))
            continue
        candidate = headless(project, a.plate, foundations=True)
        if checksum(project) != before:
            raise ValueError("Alternative changed while slicing")
        if candidate["errors"] or any(
            not info["settings"].get(k) or candidate["settings"].get(k) != info["settings"][k]
            for k in ("printer_settings_id", "print_settings_id", "nozzle_diameter",
                      "layer_height", "filament_settings_id")
        ):
            rows.append(dict(name=name, unavailable="Check slice errors and match hardware, process and filament."))
            continue
        rows.append(entry(name, candidate, project_sha256=before))
    comparisons = []
    for row in rows:
        if "check" not in row:
            continue
        check = row["check"]
        access = check.get("removal") or {}
        comparisons.append(dict(name=row["name"], support_layers=check["support_layers"],
            longest_span_mm=check["longest_span_mm"], backing_holds=check["holds"],
            underside_review=check["finish_review"], removal_review=access.get("review", False),
            blocked=access.get("blocked", 0), tight=access.get("tight", 0),
            grams=row.get("grams"), seconds=row.get("seconds")))
    result = {
        "comparison": comparisons,
        "plate": a.plate,
        "slices": compact(rows),
        "holds": info["foundations"]["holds"] + (
            ["support-removal-review-required"] if info["foundations"]["removal"].get("review") else []
        ) + (["bridge-finish-review-required"] if info["foundations"]["finish_review"] else []),
        "next_step": "Inspect each location in Studio. Resolve holds on the actual plate and repeat preflight.",
    }
    if a.out:
        a.out.mkdir(mode=0o700, parents=True, exist_ok=False)
        (a.out / "checks.json").write_text(
            json.dumps(result, indent=2, allow_nan=False), encoding="utf-8"
        )
        (a.out / "review.html").write_text(document(rows, a.plate), encoding="utf-8")
        result["report"] = str(a.out / "review.html")
    return result


REMOVAL = {
    "thin-neighbor": "Thin material near support. Check teeth, fins and spikes before pulling.",
    "blocked-access": "No straight 2 mm tool path. Inspect the opening and nearby delicate features.",
    "tight-extraction": "Tool approach found but no straight 4 mm exit. Check fragment size and fragile edges.",
}


def removal_html(check):
    access = check.get("removal")
    if not access:
        return ""
    tools = " · ".join(f"{role} T{tool} {material or 'unknown'}"
                       for role, values in access["tools"].items() for tool, material in values.items())
    lines = [f'{REMOVAL[k]} Layer {e["layer"]} · XY {e["xy_mm"]}'
             for k, samples in access["examples"].items() for e in samples[:1]]
    if access["tool_changes"]:
        lines.append(f'{access["tool_changes"]} tool changes between model/support deposits. Verify swaps, purge and actual spools.')
    if access["partial"]:
        lines.append("Incomplete support access scan. Hold this slice.")
    if access["conflicts"]:
        lines.append("Check assigned support and interface filaments against actual tools.")
    if access["review"]:
        lines.append("Review removal before sending. Compare rotation or a local blocker and verify the bridge anchors.")
    return (f'<p><b>Support removal · {access["samples"]} probes</b><br>{html.escape(tools)}</p>'
            + "".join("<p>" + html.escape(line) + "</p>" for line in lines)
            + "<small>" + html.escape(access["limits"]) + "</small>")


TITLES = {
    "floating-island": "Starts in air",
    "partial-support": "Very little support",
    "floating-support": "Check support base",
    "unsupported-overhang": "Unbacked edge",
    "unanchored-bridge": "Missing bridge anchor",
    "curved-span": "Unsupported curve",
    "long-bridge": "Long bridge",
    "on-support": "Starts on support",
    "edge-contact": "Wall centre over air · inspect edge contact",
    "anchored-span": "Ends backed · inspect underside for sag",
}


def compare_start(rows):
    """Pair only measured starts at the same physical station, independent of layer numbering."""
    reference = rows[0]["check"]["examples"].get("floating-island", [])
    if not reference or len(rows) == 1:
        return ""
    first = reference[0]
    x, y = first["xy_mm"]
    cards = []
    for row in rows:
        check = row.get("check")
        if not check:
            continue
        possible = [
            (kind, e)
            for kind in ("floating-island", "partial-support", "on-support")
            for e in check["examples"].get(kind, [])
            if abs(e["z_mm"] - first["z_mm"]) < 0.001
            and max(abs(e["xy_mm"][0] - x), abs(e["xy_mm"][1] - y)) < 0.11
            and check["grid_mm"] == rows[0]["check"]["grid_mm"]
        ]
        if len(possible) != 1:
            continue
        kind, e = possible[0]
        cards.append(
            f'<div><b>{html.escape(row["name"])}</b><img alt="{TITLES[kind]}" src="data:image/png;base64,{html.escape(e["view_png"])}"><b>{TITLES[kind]}</b><br>{e["area_backed_pct"]:g}% of new area over support<br>Layer {e["layer"]}</div>'
        )
    if len(cards) < 2:
        return ""
    return f'<div class="review"><h3>Same location · X {x:g} · Y {y:g} · Z {first["z_mm"]:g} mm</h3><div class="tiles">{"".join(cards)}</div><p>Check the rest of each plate below. A local change alone cannot release a hold.</p></div>'


def section(rows):
    esc = html.escape
    blocks = []
    for row in rows:
        name = esc(row["name"])
        check = row.get("check")
        if not check:
            blocks.append(
                f"<p><b>{name}</b> · Trial unavailable. {esc(row['unavailable'])}</p>"
            )
            continue
        status = ("Hold" if check["holds"] else "Finish review required" if check.get("finish_review")
                  else "Removal review required" if check.get("removal", {}).get("review") else "Layer support checks passed")
        cards = []
        for kind, title in TITLES.items():
            samples = check["examples"].get(kind, [])
            if not samples:
                continue
            tone = "warn" if kind in ("anchored-span", "edge-contact") or kind in check["holds"] else "good"
            tiles = []
            for e in samples:
                x, y = e["xy_mm"]
                if "span_mm" in e:
                    desc = f"{e['span_mm']:g} mm path · {int(e['start_anchor']) + int(e['end_anchor'])}/2 ends"
                elif "area_backed_pct" in e:
                    desc = f"{e['area_backed_pct']:g}% over support"
                else:
                    desc = "Check lower support paths"
                tiles.append(
                    f'<div><img alt="{title} near X {x:g} Y {y:g}" src="data:image/png;base64,{esc(e["view_png"])}"><b>Layer {e["layer"]} · Z {e["z_mm"]:g}</b><br>X {x:g} · Y {y:g}<br>{desc}</div>'
                )
            cards.append(
                f'<details class="{tone}" {"open" if kind in ("edge-contact", "anchored-span", "floating-island", "partial-support", "on-support", "unanchored-bridge") else ""}><summary>{title} · {check["counts"][kind]} total</summary><div class="tiles">{"".join(tiles)}</div></details>'
            )
        reason = ", ".join(check["unassessed"])
        settings = row["settings"]
        mode = {"1": "Plate only", "0": "Model allowed"}.get(
            (settings.get("support_on_build_plate_only") or [None])[0],
            "Placement unknown",
        )
        if settings.get("enable_support") == ["0"]:
            mode = "Off by default"
        blocks.append(
            f'<div class="review"><h3>{name} · {status}</h3><small>{check["layers_checked"]} layers checked · {check["support_layers"]} with support · {mode} (global) · {check["grid_mm"]:g} mm grid · {check["gcode_sha256"][:12]}</small>'
            + (f"<p>Unassessed · {esc(reason)}</p>" if reason else "")
            + removal_html(check)
            + "".join(cards)
            + "</div>"
        )
    return f"""<div class="localcheck"><h2>What holds up each layer?</h2>
<p>Inspect the centre of each crop in Studio Preview. Coordinates are in mm. Each group shows up to four examples.</p>
<div class="legend"><span style="--dot:#ef8038">Over air</span><span style="--dot:#007567">Over support</span><span style="--dot:#394e68">Over model</span><span style="--dot:#adbaca">Previous layer</span><span style="--dot:#90daca">Support below</span></div>
{compare_start(rows)}
{"".join(blocks)}
<p>Check release access and surface marks. A span with two anchors can still sag. Trials never clear holds on the selected slice.</p></div>"""


CSS = """
.localcheck{font:14px/1.5 system-ui;color:#193538;background:#fff;border:1px solid #d3dfe1;padding:16px;border-radius:14px;margin:14px 0;overflow-wrap:anywhere}
.localcheck h2{font-size:19px;margin:0}.localcheck h3{font-size:16px;margin:0}
.localcheck p{margin:6px 0}.localcheck small{font-size:12px;color:#476068}
.localcheck .legend{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:12px}
.legend span:before{background:var(--dot);content:"";display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:5px}
.localcheck .review{border-top:1px solid #d3dfe1;padding-top:12px;margin-top:14px}
.localcheck details{margin:10px 0}.localcheck summary{cursor:pointer;font-weight:650;color:#974007}
.localcheck .good summary{color:#006757}.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(145px,100%),1fr));gap:10px;margin-top:8px;font-size:12px}
.tiles img{max-width:192px;width:100%;display:block;border-radius:8px;margin-bottom:5px;image-rendering:pixelated}
"""


def document(rows, plate):
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>Plate {plate} · Support check</title><style>body{{margin:auto;max-width:850px;padding:8px;background:#f5f8f9}}{CSS}</style>{section(rows)}</html>"""
