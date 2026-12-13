"""Read-only text G-code estimates. None of these readers can approve a send."""

import hashlib, math, re, zipfile
from contextlib import ExitStack
from pathlib import Path
import slices


def configure(sub):
    p = sub.add_parser("estimate", help="Budget a Bambu, Orca, PrusaSlicer or Cura text G-code export")
    p.add_argument("file", type=Path)
    p.add_argument("--plate", type=int, default=1)
    p.add_argument("--density", type=float, help="Cura length conversion, g/cm³ for all spools")
    p.add_argument("--diameter", type=float, help="Cura filament diameter in mm")


def number(text):
    if not re.fullmatch(r"\d+(\.\d+)?", text.strip()) or not 0 <= float(text) < 1e9:
        raise ValueError("Invalid estimate")
    return float(text)


def duration(value):
    if not re.fullmatch(r"(\s*\d+\s*[dhms])+\s*", value):
        raise ValueError("Unreadable time estimate")
    return sum(
        int(n) * dict(d=86400, h=3600, m=60, s=1)[s] for n, s in re.findall(r"(\d+)\s*([dhms])", value)
    )


def read(path, plate=1, density=None, diameter=None):
    if plate < 1:
        raise ValueError("Invalid plate")
    facts = {}

    def put(k, v):
        if k in facts and facts[k] != v:
            raise ValueError(f"Conflicting {k} declarations")
        facts[k] = v

    digest = hashlib.sha256()
    motion = False
    with ExitStack() as stack:
        if zipfile.is_zipfile(path):
            z = stack.enter_context(zipfile.ZipFile(path))
            name = f"Metadata/plate_{plate}.gcode"
            if z.namelist().count(name) != 1:
                raise ValueError("Missing or ambiguous sliced plate")
            f = stack.enter_context(z.open(name))
        else:
            if plate != 1:
                raise ValueError("Loose file contains only one plate")
            f = stack.enter_context(open(path, "rb"))
        for line in f:
            if b"\x00" in line:
                raise ValueError("Text G-code required. Export text instead of binary G-code.")
            digest.update(line)
            if not line.startswith(b";"):
                if not motion and re.search(rb"^\s*G[123]\s+[^;]*\bE[0-9.]", line):
                    motion = True
                continue
            s = line.decode("utf8", "replace")[1:].strip()
            tag = re.match(
                r"(?:generated (?:by|with)\s+)?(BambuStudio|OrcaSlicer|PrusaSlicer|Cura_SteamEngine)\b",
                s,
                re.I,
            )
            if s.startswith("GENERATOR.NAME:Cura_SteamEngine"):
                put("slicer", "cura_steamengine")
            if tag:
                put("slicer", tag[1].lower())
            if s.startswith("TIME:"):
                put("cura_seconds", number(s[5:]))
            if s.startswith("Filament used:"):
                vals = s.split(":", 1)[1].split(",")
                if all(re.fullmatch(r"\s*[\d.]+\s*m\s*", v) for v in vals):
                    put("length_m", [number(v.strip()[:-1]) for v in vals])
                elif all(v.strip().endswith("mm3") for v in vals):
                    put("volume_mm3", [number(v.strip()[:-3]) for v in vals])
            if s.startswith("estimated printing time (normal mode) ="):
                put("prusa_seconds", duration(s.split("=", 1)[1]))
            if s.startswith("filament used [g] ="):
                put("prusa_grams", [number(v) for v in s.split("=", 1)[1].split(",")])
            if s.startswith("total filament weight [g]"):
                put("orca_grams", [number(v) for v in s.split(":", 1)[1].split(",")])
            if "total estimated time:" in s:
                put("orca_seconds", duration(s.split("total estimated time:", 1)[1].split(";")[0]))
            if " = " in s:
                k, v = s.split(" = ", 1)
                if k in (
                    "printer_model",
                    "printer_settings_id",
                    "nozzle_diameter",
                    "filament_type",
                    "filament_colour",
                    "layer_height",
                ):
                    put(k, v.strip().strip('"'))
            if s.startswith("TARGET_MACHINE.NAME:"):
                put("printer_model", s.split(":", 1)[1].strip())
    key = facts.get("slicer")
    if not motion or key is None:
        raise ValueError("Missing recognised generator or depositing moves")
    reasons = []
    if key == "bambustudio":
        doc = slices.inspect(path, plate, budget=True)
        if doc["sha256"] != digest.hexdigest():
            raise ValueError("Slice changed while reading")
        reasons.extend(doc["errors"])
        grams = doc.get("filament_grams")
        seconds = doc["seconds"]
    elif key == "cura_steamengine":
        seconds = facts.get("cura_seconds")
        grams = None
        if facts.get("volume_mm3") and density is not None and 0 < density <= 10:
            grams = [v * density / 1000 for v in facts["volume_mm3"]]
        elif (
            facts.get("length_m")
            and density is not None
            and diameter is not None
            and 0 < density <= 10
            and 0 < diameter <= 5
        ):
            grams = [v * density * math.pi * (diameter / 2) ** 2 for v in facts["length_m"]]
        else:
            reasons.append("Cura metre estimates require measured --diameter and --density")
    else:
        prefix = "prusa" if key == "prusaslicer" else "orca"
        grams = facts.get(prefix + "_grams")
        seconds = facts.get(prefix + "_seconds")
        if key == "orcaslicer":
            grams = grams or facts.get("prusa_grams")
            seconds = seconds or facts.get("prusa_seconds")
    if not seconds or seconds <= 0:
        reasons.append("Missing duration")
    if not grams or not all(math.isfinite(x) and x >= 0 for x in grams) or sum(grams) <= 0:
        grams = None
        reasons.append("Missing positive weight")
    return dict(
        status="unassessed" if reasons else "estimate",
        reasons=reasons,
        seconds=seconds,
        grams=sum(grams) if grams else None,
        filament_grams=grams,
        gcode_sha256=digest.hexdigest(),
        metadata=facts,
        scope="Slicer header estimate only. Confirm tool order, print settings and physical stock independently.",
    )
