"""Show-face review is separate from underside and support review."""
from __future__ import annotations

import argparse
import re
from typing import Any
from pathlib import Path

import lessons
import profiles
import slices

SIDES = ("front", "back", "left", "right")
DECOR = re.compile(r"\b(vases?|figurines?|decorative|ornaments?|show[- ]?face|display pieces?|sculptures?|cosmetic|planters?|busts?|statues?|customer[- ]facing)\b", re.I)
BOTH = re.compile(r"both faces|double[- ]sided|two[- ]faced|front and back|smile.*frown|frown.*smile", re.I)


def configure(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = sub.add_parser("finish-check", help="Inspect sliced wall starts and compare a baseline")
    p.add_argument("--file", required=True, type=Path)
    p.add_argument("--standard", type=Path, help="Same design and quantity before finishing")
    p.add_argument("--plate", type=int, default=1)
    p.add_argument("--show-face", choices=SIDES, action="append")
    p.add_argument("--out", type=Path, required=True, help="New offline HTML file")


Record = dict[str, Any]


def describe(data: Record, gui: Record, faces: list[str]) -> Record:
    cfg = gui["settings"]
    speed = cfg.get("outer_wall_speed")
    slope = cfg.get("seam_slope_type")
    ramps = gui.get("rising_outer_wall_layers")
    risks = list(data["risks"])
    errors = list(data.get("errors", []))
    if data.get("gcode_sha256") != gui.get("sha256"):
        errors.append("slice-changed-during-review")
    if data.get("speed_change_count"):
        risks.append("Inspect abrupt commanded speed changes, especially beside openings.")
    advice = []
    if not data["starts"]:
        risks.append("Outer wall starts unverified. Inspect the Studio seam overlay.")
    if not faces:
        risks.append("Identify the show faces in plate coordinates before approval.")
    hits = {side: data["sides"].get(side, 0) for side in faces}
    if any(hits.values()):
        risks.append("Wall starts on a show face. Inspect the highlighted paths.")
    if {"front", "back"} <= set(faces):
        advice.append("Both front and back matter. Paint the seam on a hidden side or turn the model a quarter turn and recheck supports.")
    hidden = [s for s in SIDES if s not in faces]
    if hidden:
        advice.append("Candidate seam faces to inspect: " + ", ".join(hidden))
    if slope == ["external"] and ramps:
        scarf = "External requested, rising paths detected. Check coverage in Preview."
    else:
        scarf = "External scarf unverified"
        if slope == ["external"]:
            risks.append("Requested scarf lacks rising wall evidence.")
        if cfg.get("fuzzy_skin") == ["external"] or any("TPU" in s.upper() for s in cfg.get("filament_type", [])):
            advice.append("Test texture or flexible material separately before changing the seam.")
        else:
            advice.append("For smooth curved walls compare a contour scarf trial with a placed seam.")
    if not speed or len(speed) != 1 or not re.fullmatch(r"\d+(?:\.\d+)?", speed[0]):
        risks.append("Outer wall speed setting unverified.")
    elif float(speed[0]) > 60:
        risks.append("Review fast outer walls near cutouts. Compare a slower constant-speed trial, e.g. 60 mm/s on A1 0.4 PLA.")
    return dict(path_errors=errors, speed_changes=data.get("speed_changes", [])[:5],
                show_faces=faces, starts_by_side=data["sides"], show_face_starts=hits,
                starts=len(data["starts"]), seam_position=cfg.get("seam_position"),
                outer_wall_mm_s=speed, scarf=scarf, risks=risks, advice=advice,
                limits="Plate-relative wall starts are seam candidates. Inspect openings and speed transitions in Studio. A cooled print is needed to judge banding.")


def run(a: argparse.Namespace) -> Record:
    import seam_view
    gui = slices.inspect(a.file, a.plate)
    data = seam_view.analyze(a.file, a.plate)
    result = describe(data, gui, a.show_face or [])
    result.update(errors=gui["errors"] + result["path_errors"], sha256=gui["sha256"], preview=str(a.out))
    result["candidate"] = {k: gui[k] for k in ("grams", "seconds")}
    if a.standard:
        base = slices.inspect(a.standard, a.plate)
        result["standard"] = {k: base[k] for k in ("grams", "seconds")}
        result["standard_sha256"] = base["sha256"]
        result["errors"].extend(base["errors"])
        result["delta"] = {k: round(gui[k] - base[k], 4)
                           if gui[k] is not None and base[k] is not None and not result["errors"]
                           else None for k in ("grams", "seconds")}
    html = seam_view.render(data)
    with a.out.open("x", encoding="utf-8") as f:
        f.write(html)
    return result


def assess(a: argparse.Namespace, report: Record, prior: Record, history: list[Record]) -> Record | None:
    old = (prior or {}).get("cosmetic") or {}
    text = " ".join((a.intent, a.job, Path(a.project).stem, a.case or "")).replace("_", " ")
    if not (old or a.show_face or a.surface_review or a.finish_report or "finish" in (a.feature or [])
            or DECOR.search(text) or BOTH.search(text)):
        return None
    import seam_view
    faces = sorted(set(a.show_face or old.get("show_faces", [])))
    if not faces and BOTH.search(text):
        faces = ["back", "front"]
    data = seam_view.analyze(Path(a.gui), a.plate)
    result = describe(data, report["gui"], faces)
    context = profiles.fingerprint([a.printer, a.nozzle, a.setup, report["requirements"]["case"],
                                    report["geometry_evidence"], report["routes"], faces,
                                    [m["digest"] for m in report["mappings"]]])
    result["context"] = context
    book = lessons.notebook()[1]
    for job in reversed(history):
        previous = job.get("cosmetic") or {}
        if previous.get("context") != context or job["state"] not in ("finished", "ok"):
            continue
        review = lessons.latest(book.get(job["id"], [])).get("finish")
        if review:
            result["physical_feedback"] = dict(result=review["result"], job=job["id"],
                settings={k: previous[k] for k in ("outer_wall_mm_s", "seam_position", "scarf")})
            break
    return result
