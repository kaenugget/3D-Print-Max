"""Local preferences, hardware measurements and related physical observations."""

import json
import math
from pathlib import Path

import printlog
import trials

FILE = Path(printlog.HOME) / "owner.json"
MODES = ("beginner", "expert")


def configure(sub):
    p = sub.add_parser("owner", help="View or save local coaching mode and measured hardware")
    p.add_argument("--mode", choices=MODES)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--hardware", help="Short local hardware label")
    group.add_argument("--forget", help="Remove this hardware label")
    p.add_argument("--kind", choices=("magnet", "insert", "fit"))
    p.add_argument("--diameter-mm", type=float)
    p.add_argument("--height-mm", type=float)


def read():
    return json.loads(FILE.read_text()) if FILE.exists() else dict(mode="beginner", hardware={})


def run(a):
    sizes = (a.diameter_mm, a.height_mm)
    if a.hardware is not None:
        if (
            not a.hardware.strip()
            or len(a.hardware) > 80
            or not a.kind
            or not all(v is not None and math.isfinite(v) and v > 0 for v in sizes)
        ):
            raise ValueError("Supply a hardware name, kind and two positive measured dimensions in mm")
    elif a.kind or any(v is not None for v in sizes):
        raise ValueError("Specify --hardware with dimensions")
    if not (a.hardware or a.mode or a.forget):
        return read()
    with printlog.locked():
        data = read()
        if a.mode:
            data["mode"] = a.mode
        if a.hardware:
            data["hardware"][a.hardware.strip()] = dict(
                kind=a.kind, diameter_mm=sizes[0], height_mm=sizes[1]
            )
        if a.forget:
            del data["hardware"][a.forget.strip()]
        printlog.atomic(FILE, json.dumps(data, allow_nan=False))
        return data


def related(doc, focuses, classify, setup):
    """Never promote an observation or include free-form case names, setup or notes."""
    path = FILE.with_name("trials.json")
    if not path.exists() or not focuses:
        return []
    try:
        current = trials.slice_context(doc)
    except ValueError:
        return []
    records = [
        r
        for r in json.loads(path.read_text())
        if r.get("filaments") == current["filaments"] and focuses.intersection(classify(r["case"]))
    ]
    groups = trials.summary(records, current=current, setup=setup)["groups"]
    return [
        {k: g[k] for k in ("passed", "mixed", "failed", "setting", "value", "context_matches", "action")}
        for g in groups
    ]
