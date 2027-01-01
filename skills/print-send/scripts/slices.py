"""Stream Bambu sliced plates. Report commanded targets, never measured hotend temperatures."""

import csv
import hashlib
import math
import footprints
import re
import zipfile
import xml.etree.ElementTree as ET
from contextlib import ExitStack

SEAMS = {
    "aligned": {"seam_position": "aligned", "override_filament_scarf_seam_setting": "1", "seam_slope_type": "none"},
    "back": {"seam_position": "back", "override_filament_scarf_seam_setting": "1", "seam_slope_type": "none"},
    "scarf": {"seam_position": "aligned", "override_filament_scarf_seam_setting": "1", "seam_slope_type": "external"},
}
SUPPORT = ("enable_support", "bridge_no_support", "support_type", "support_style", "support_threshold_angle",
           "support_on_build_plate_only", "support_top_z_distance", "support_bottom_z_distance",
           "support_object_xy_distance", "support_interface_top_layers", "support_interface_bottom_layers",
           "support_interface_spacing", "support_bottom_interface_spacing", "support_base_pattern",
           "support_base_pattern_spacing")
SETTINGS = SUPPORT + (
    "support_filament", "support_interface_filament",
    "bridge_speed", "thick_bridges",
    "print_sequence",
    "outer_wall_speed", "ironing_type", "fuzzy_skin", "fuzzy_skin_thickness",
    "fuzzy_skin_point_distance", "fuzzy_skin_first_layer",
    "seam_position", "override_filament_scarf_seam_setting", "seam_slope_type",
    "filament_scarf_seam_type", "seam_slope_conditional", "seam_slope_inner_walls",
    "printer_settings_id",
    "print_settings_id",
    "filament_settings_id",
    "filament_colour",
    "filament_type",
    "nozzle_temperature",
    "nozzle_temperature_initial_layer",
    "nozzle_diameter",
    "layer_height",
    "initial_layer_print_height",
    "initial_layer_line_width",
    "brim_type",
    "brim_width", "brim_object_gap", "initial_layer_speed", "initial_layer_infill_speed",
    "sparse_infill_density",
    "wall_loops",
    "wall_generator",
    "sparse_infill_pattern",
    "curr_bed_type",
)
PARAM = re.compile(r"([A-Z])([-+]?(?:\d+(?:\.\d*)?|\.\d+))")


def overrides(z):
    if "Metadata/model_settings.config" not in z.namelist():
        return None
    root = ET.fromstring(z.read("Metadata/model_settings.config"))
    rows = []
    for obj in root.findall("object"):
        for i, part in enumerate([obj] + obj.findall("part") + obj.findall("layer_config_range")):
            for m in part.findall("metadata"):
                key = m.get("key", "")
                if key and key not in ("name", "matrix", "face_count") and not key.startswith("source_"):
                    rows.append((obj.get("id"), i, key, m.get("value")))
    for n in z.namelist():
        if "layer_heights_profile" in n or "layer_config_ranges" in n:
            rows.append((None, None, n, hashlib.sha256(z.read(n)).hexdigest()))
    return rows


def segment_hit(a, b, radius, probe):
    """Exact section of a constant-width straight bead, including round caps."""
    if probe["axis"] == "y":
        a, b = a[::-1], b[::-1]
    x, y = a
    u, v = b
    cut = probe["at"]
    points = []
    for px, py in (a, b):
        if abs(py - cut) <= radius:
            d = math.sqrt(max(0, radius**2 - (py - cut) ** 2))
            points.extend([px - d, px + d])
    length = math.hypot(u - x, v - y)
    if v != y:
        for side in [-radius, radius]:
            t = (cut - y - side * (u - x) / length) / (v - y)
            if 0 <= t <= 1:
                points.append(x + t * (u - x) - side * (v - y) / length)
    if points:
        probe["hits"].append((min(points), max(points)))


def measure(probe):
    spans = []
    for start, end in sorted(probe["hits"]):
        if spans and start <= spans[-1][1] + 1e-8:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end])
    c = probe["centre"]
    inside = next((r - l for l, r in spans if l <= c <= r), None)
    gap = next((b[0] - a[1] for a, b in zip(spans, spans[1:]) if a[1] < c < b[0]), None)
    width = inside if probe["kind"] == "material" else gap
    if probe.get("unknown") or not spans:
        state = "unassessed"
    elif width is None:
        state = "missing-or-blocked"
    elif probe["min"] <= width <= probe["max"]:
        state = "within-range"
    else:
        state = "out-of-range"
    return dict(status=state, width_mm=round(width, 4) if width is not None else None, z=probe["z"])


def segments(prev, end, op, args, width):
    """Same nominal bead geometry for sections, single points and full-surface checks."""
    if not width or not 0 < width <= 10 or None in (*prev,*end) or not all(map(math.isfinite, (*prev,*end))):
        return []
    if op in ("G0", "G1"):
        return [(prev,end)]
    if "R" in args or "P" in args or not ("I" in args or "J" in args):
        return []
    cx, cy = prev[0]+args.get("I",0), prev[1]+args.get("J",0)
    radius = math.dist(prev,(cx,cy))
    if not 0 < radius < 1e6 or abs(math.dist(end,(cx,cy))-radius) > .02:
        return []
    start = math.atan2(prev[1]-cy,prev[0]-cx)
    sign = 1 if op=="G3" else -1
    sweep = sign*((sign*(math.atan2(end[1]-cy,end[0]-cx)-start)) % math.tau or math.tau)
    n = math.ceil(abs(sweep)*math.sqrt(radius/.016))
    if n > 20000:
        return []
    points=[prev]
    for j in range(1,n):
        t=start+sweep*j/n
        points.append((cx+radius*math.cos(t),cy+radius*math.sin(t)))
    return list(zip(points,points[1:]+[end]))


def inspect(path, plate=1, spec=None, *, budget=False, coverage=None, drawing=None, foundations=False, landmarks=None):
    if foundations:
        from foundations import Audit
        audit = Audit()
    probes = (spec or {}).get("probes", [])
    for p in probes:
        if (
            p["axis"] not in ("x", "y")
            or p["kind"] not in ("gap", "material")
            or not all(math.isfinite(p[k]) for k in ("z", "at", "centre", "min", "max"))
            or not 0 < p["min"] <= p["max"]
        ):
            raise ValueError("Invalid fit probe")
        p["hits"] = []
    digest = hashlib.sha256()
    config, targets, errors = {}, {}, set()
    count = 0
    bed_target, bed_targets, area = None, [set(), set()], None
    feature = ""
    x = y = width = target = z = None
    absolute, relative_e, e, tool = True, None, 0, 0
    pauses, changes, bridges = [], [], set()
    support_layers, object_rows, object_id = set(), {}, None
    footprints_seen=footprints.Paths()
    extrusion = {}
    startup = {}
    layer_e = {}
    unmapped = False
    ironing = set()
    ramps, ramp_z, rising = set(), None, 0
    first_tool = previous_tool = None
    heights = []
    part_layers = set()
    layer_probes = []
    layer_marks = []
    obj = None
    stats = dict(layers=None, seconds=None, grams=None)
    with ExitStack() as stack:
        if zipfile.is_zipfile(path):
            archive = stack.enter_context(zipfile.ZipFile(path))
            if foundations and archive.namelist().count(f"Metadata/plate_{plate}.gcode") != 1:
                raise ValueError("Missing or ambiguous sliced plate")
            obj = overrides(archive)
            f = stack.enter_context(archive.open(f"Metadata/plate_{plate}.gcode"))
        else:
            f = stack.enter_context(open(path, "rb"))
        for raw in f:
            digest.update(raw)
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith(";"):
                text = line[1:].strip()
                if text == "CHANGE_LAYER":
                    if foundations:
                        audit.layer(count + 1, config)
                    count += 1
                    object_id = None
                    ramp_z, rising = None, 0
                    z = None
                    layer_marks = []
                elif text.startswith("OBJECT_ID:"):
                    raw_id = text.split(":", 1)[1].strip()
                    object_id = raw_id if raw_id.isdecimal() else None
                elif text.startswith("FEATURE:"):
                    ramp_z, rising = None, 0
                    feature = text.split(":", 1)[1].strip()
                elif text.startswith("Z_HEIGHT:"):
                    z = float(text.split(":")[1])
                    if foundations:
                        audit.height(z)
                    heights.append(z)
                    layer_marks = [m for m in landmarks or () if math.isclose(m["z"], z, abs_tol=1e-5)]
                    if drawing is not None:
                        drawing.layer(z)
                    if coverage:
                        layer_probes = []
                        for point in coverage:
                            probe = dict(
                                axis="x", z=z, at=point["xy"][1], centre=point["xy"][0], hits=[], tools=set()
                            )
                            layer_probes.append(probe)
                            point["samples"].append(probe)
                elif text.startswith("LINE_WIDTH:"):
                    width = float(text.split(":")[1])
                elif text.startswith("total layer number:"):
                    stats["layers"] = int(text.split(":")[1])
                elif text.startswith("total filament weight [g]"):
                    weights = list(map(float, text.split(":")[1].split(",")))
                    if budget:
                        if stats["grams"] is not None:
                            errors.add("ambiguous-weight")
                        if any(not math.isfinite(w) or w < 0 for w in weights):
                            errors.add("invalid-weight")
                        stats["filament_grams"] = weights
                    stats["grams"] = round(sum(weights), 4)
                elif "total estimated time:" in text or text.startswith("estimated printing time (normal mode) = "):
                    duration = (text.split("total estimated time:")[1].split(";")[0]
                                if "total estimated time:" in text else text.split(" = ",1)[1])
                    if budget and (
                        stats["seconds"] is not None or not re.fullmatch(r"\s*(?:\d+\s*[dhms]\s*)+", duration)
                    ):
                        errors.add("ambiguous-duration")
                    stats["seconds"] = (
                        sum(
                            int(n) * dict(d=86400, h=3600, m=60, s=1)[unit]
                            for n, unit in re.findall(r"(\d+)\s*([dhms])", duration)
                        )
                        or None
                    )
                elif " = " in text:
                    key, val = text.split(" = ", 1)
                    if key == "printable_area":
                        area = val
                    if key in SETTINGS:
                        sep = "," if key.startswith("nozzle_temperature") and ";" not in val else ";"
                        config[key] = next(csv.reader([val], delimiter=sep, skipinitialspace=True))
                continue
            command = line.split(";", 1)[0].strip().upper()
            if not command:
                continue
            op = command.split()[0]
            if foundations:
                if op in ("G18", "G19", "G20", "G90.1", "G5", "G5.1") or (
                    count and op.startswith("G") and op not in ("G0","G1","G2","G3","G92")
                    and re.search(r"E[-+.\d]", command)
                ):
                    audit.unknown("unsupported-motion")
                if count and op in ("G0","G1","G2","G3"):
                    if "E" not in command and ("X" in command or "Y" in command):
                        audit.travel()
                    if any(command.count(axis)>1 for axis in "XYEIJ") or ("E" in command and not re.search(r"E[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:\s|$)",command)):
                        audit.unknown("ambiguous-move")
            if op.startswith("N") and op[1:].isdigit():
                errors.add("line-numbered-code")
            if count and (op in ("M0", "M1", "M600") or
                          (op == "M400" and re.search(r"\bU1(?:\.0+)?(?:\s|$)", command))):
                pauses.append(dict(layer=count, command=op))
            if op == "G28":
                x = y = None
            if op in ("M140","M190"):
                fields = dict(PARAM.findall(command))
                bed_target = float(fields.get("S", fields.get("R","0")))
                if not math.isfinite(bed_target):
                    raise ValueError("Invalid bed target")
            if op in ("M104", "M109"):
                fields = dict(PARAM.findall(command))
                previous_target = target
                target = float(fields.get("S", fields.get("R", "0")))
                if "T" in fields:
                    # H2S startup clears the sole heater. Tower reheats can repeat
                    # the already active target. Keep other explicit heaters unassessed.
                    diameters = config.get("nozzle_diameter", [])
                    single_h2s = (len(diameters) == 1 and diameters[0] in ("0.2","0.4","0.6","0.8") and
                                  config.get("printer_settings_id") == [f"Bambu Lab H2S {diameters[0]} nozzle"])
                    startup_off = count == 0 and command == "M104 S0 T0"
                    repeat = (count > 0 and feature == "Prime tower" and target == previous_target and target > 0
                              and command == f"M104 T0 S{target:g} N0")
                    if not (single_h2s and (startup_off or repeat)):
                        errors.add("explicit-heater-selection")
            elif re.fullmatch(r"T\d+", op):
                if int(op[1:]) < 255:
                    tool = int(op[1:])
            elif op in ("M82", "M83"):
                relative_e = op == "M83"
            elif op in ("G90", "G91"):
                absolute = op == "G90"
            elif op == "G92":
                args = dict(PARAM.findall(command))
                if "E" in args:
                    e = float(args["E"])
                if "X" in args or "Y" in args:
                    x = y = None
            elif op in ("G0", "G1", "G2", "G3"):
                args = {k: float(v) for k, v in PARAM.findall(command)}
                prev = (x, y)
                if "X" in args:
                    x = args["X"] if absolute else x + args["X"] if x is not None else None
                if "Y" in args:
                    y = args["Y"] if absolute else y + args["Y"] if y is not None else None
                if count==1:
                    movement=(args["E"] if relative_e else args["E"]-e) if "E" in args else 0
                    footprints_seen.move(feature,object_id,prev,(x,y),op,args,movement,relative_e is not None)
                if "E" not in args:
                    continue
                delta = args["E"] if relative_e else args["E"] - e
                e += delta
                if budget and not count and relative_e is not None and delta > 0:
                    startup[str(tool)] = startup.get(str(tool), 0) + delta
                if delta <= 0 or not ("X" in args or "Y" in args or op in ("G2", "G3")):
                    if foundations and count and ("X" in args or "Y" in args or op in ("G2", "G3")):
                        audit.travel()
                    continue
                if budget and count and relative_e is not None:
                    if drawing is not None:
                        layer = layer_e.setdefault(str(tool), {})
                        layer[str(count)] = layer.get(str(count), 0) + delta
                    by_feature = extrusion.setdefault(str(tool),{})
                    label = feature or "Unknown"
                    by_feature[label] = by_feature.get(label,0) + delta
                if not count or feature in ("Custom", "Prime tower", "Purge"):
                    continue
                if "support" in feature.lower():
                    support_layers.add(count)
                elif feature.lower() not in ("skirt", "brim", "skirt/brim"):
                    part_layers.add(count)
                    if z is not None and math.isfinite(z):
                        peaks = footprints_seen.heights
                        peaks[object_id] = max(z, peaks.get(object_id, 0))
                    if object_id is None:
                        unmapped = True
                    else:
                        row = object_rows.setdefault(object_id, dict(first=count, last=count, tools=[]))
                        row["last"] = count
                        if tool not in row["tools"]:
                            row["tools"].append(tool)
                # A ramp is supporting evidence only. Vase and other variable-Z paths can also rise.
                if feature == "Outer wall" and absolute and "Z" in args:
                    rising = rising + 1 if ramp_z is not None and args["Z"] > ramp_z else 0
                    ramp_z = args["Z"]
                    if rising >= 2:
                        ramps.add(count)
                else:
                    ramp_z, rising = None, 0
                if feature.lower() == "ironing":
                    ironing.add(count)
                if "bridge" in feature.lower():
                    bridges.add(count)
                if previous_tool is not None and previous_tool != tool:
                    changes.append(dict(layer=count, previous=previous_tool, tool=tool))
                if first_tool is None:
                    first_tool = dict(layer=count, tool=tool)
                previous_tool = tool
                if bed_target is not None:
                    bed_targets[int(count > 1)].add(bed_target)
                active = targets.setdefault(str(tool), [set(), set()])
                if not feature or relative_e is None or target is None or target <= 0:
                    errors.add("unknown-deposition-state")
                else:
                    active[int(count > 1)].add(target)
                if foundations or probes or coverage or drawing is not None or layer_marks:
                    chords = segments(prev, (x, y), op, args, width)
                    if foundations:
                        audit.move(feature, chords, width, object_id, tool)
                    if drawing is not None:
                        drawing.move(feature, tool, chords, width, z)
                    if layer_marks and feature.lower() in (
                        "outer wall", "inner wall", "overhang wall", "top surface", "bottom surface",
                        "internal solid infill", "sparse infill", "bridge", "gap infill",
                    ):
                        for mark in layer_marks:
                            mark["layer_seen"] = True
                            if not chords:
                                mark["unknown"] = True
                            for start, end in chords:
                                segment_hit(start, end, width / 2, mark)
                    elif layer_marks and "support" not in feature.lower() and feature.lower() not in ("skirt", "brim", "skirt/brim"):
                        for mark in layer_marks:
                            mark["unknown"] = True
                    for p in [*probes, *layer_probes]:
                        if z is None or not math.isclose(p["z"], z, abs_tol=1e-5):
                            continue
                        if not chords:
                            p["unknown"] = True
                            continue
                        if "tools" in p:
                            p["hits"].clear()
                        for a, b in chords:
                            segment_hit(a, b, width / 2, p)
                        if "tools" in p and any(l <= p["centre"] <= r for l, r in p["hits"]):
                            p["tools"].add(tool + 1)
            elif count and (
                op in ("G18", "G19", "G20", "G90.1", "M6")
                or op.startswith(("M104", "M109"))
                or op.startswith("G")
                and "E" in dict(PARAM.findall(command))
            ):
                errors.add("unsupported-motion-or-heating")
    def increments(values):
        steps = [round(b - a, 5) for a, b in zip(values, values[1:])]
        if len(heights) == count and steps and all(math.isfinite(x) and x > 0 for x in steps):
            return dict(min_mm=min(steps), max_mm=max(steps), variable_after_first=len(set(steps)) > 1)
        return None

    # Support interfaces can have intermediate Z moves. Preserve the complete
    # schedule and measure model-bearing layers separately for finish trials.
    layer_evidence = increments(heights)
    part_evidence = increments([z for i, z in enumerate(heights, 1) if i in part_layers])
    if len(heights) != count:
        errors.add("incomplete-layer-schedule")
    if not targets or not count or stats["layers"] != count:
        errors.add("missing-or-inconsistent-layers")
    if probes and errors:
        for p in probes:
            p["unknown"] = True
    if foundations:
        stats["foundations"] = audit.finish(config, digest.hexdigest(), errors)
    return dict(
        **stats,
        sha256=digest.hexdigest(),
        layer_steps=layer_evidence,
        object_layer_steps=part_evidence,
        layer_schedule=hashlib.sha256(str(heights).encode()).hexdigest() if heights else None,
        settings=config,
        bed_targets=list(map(sorted,bed_targets)),
        printable_area=area,
        overrides=obj,
        errors=sorted(errors),
        targets={k: list(map(sorted, v)) for k, v in targets.items()},
        probes=list(map(measure, probes)),
        first_tool=first_tool,
        pause_commands=pauses,
        tool_changes=changes,
        bridge_layers=sorted(bridges),
        support_layers=sorted(support_layers),
        footprint=footprints_seen.report((config.get("printer_settings_id") or [""])[0]),
        layer_e_mm=layer_e, startup_positive_e_mm=startup,
        labelled_extrusion_mm={k:{f:round(v,4) for f,v in row.items()} for k,row in extrusion.items()},
        object_layers=object_rows, unmapped_deposition=unmapped,
        ironing_layers=sorted(ironing),
        rising_outer_wall_layers=sorted(ramps),
    )


def compare(a, b):
    differences = []
    unknown = []
    for key, floor, fraction in [("layers", 0, 0), ("seconds", 60, 0.05), ("grams", 0.05, 0.03)]:
        if None in (a[key], b[key]):
            unknown.append(key)
        elif abs(a[key] - b[key]) > max(floor, b[key] * fraction):
            differences.append(key)
    for key in SETTINGS:
        if a["settings"].get(key) != b["settings"].get(key):
            differences.append(key)
    if a.get("support_layers") != b.get("support_layers"):
        differences.append("support_layers")
    for key in ("layer_schedule", "overrides", "targets", "bed_targets", "first_tool", "pause_commands", "tool_changes", "bridge_layers", "ironing_layers"):
        if a[key] is None or b[key] is None:
            unknown.append(key)
        elif a[key] != b[key]:
            differences.append(key)
    return dict(
        differences=differences,
        unassessed=unknown,
        cli=a,
        gui=b,
        studio_estimate={k: b[k] for k in ("layers", "seconds", "grams")},
        estimate_source="gui",
    )


def coverage_points(a):
    if not (
        0 < a.top <= 5000
        and 0 < a.min_mm <= 5000
        and 1 <= a.filament <= 255
        and a.plate > 0
        and 1 <= len(a.xy) <= 50
        and all(math.isfinite(n) for pair in a.xy for n in pair)
    ):
        raise ValueError("Use a positive height, target, filament and 1–50 finite XY points")
    if a.plate != 1 and not zipfile.is_zipfile(a.file):
        raise ValueError("Plate selection requires a sliced archive")
    return [dict(xy=xy, samples=[]) for xy in a.xy]


def coverage_depth(a):
    points = coverage_points(a)
    return measure_depth(a, inspect(a.file, a.plate, coverage=points), points)


def measure_depth(a, info, points):
    """Consume samples from a single inspection, including variable layer heights."""
    for p in points:
        samples = p.pop("samples")
        zs = [0] + [s["z"] for s in samples]
        index = next((i for i, z in enumerate(zs[1:], 1) if abs(z - a.top) < 1e-5), None)
        if (
            not index
            or info["errors"]
            or any(not math.isfinite(z) or z <= prev for prev, z in zip(zs, zs[1:]))
        ):
            p.update(status="unassessed", reason="Check top Z, layer schedule and parser coverage")
            continue
        surface = samples[index-1]
        if not surface.get("unknown") and len(surface["tools"]) == 1:
            p["surface_filament"] = next(iter(surface["tools"]))
        depth = 0
        uncertain = False
        count = 0
        for i in range(index, 0, -1):
            s = samples[i - 1]
            if s.get("unknown") or len(s["tools"]) != 1:
                uncertain = True
                break
            if a.filament not in s["tools"]:
                break
            depth += zs[i] - zs[i - 1]
            count += 1
        p.update(
            assigned_mm=round(depth, 6),
            layers=count,
            base_unknown=uncertain,
            status="meets-target"
            if depth >= a.min_mm - 1e-6
            else ("unassessed" if uncertain else "thin-or-wrong-colour"),
        )
    return dict(
        gcode_sha256=info["sha256"],
        errors=info["errors"],
        points=points,
        top=a.top,
        filament=a.filament,
        target_mm=a.min_mm,
        limits="Point samples of nominal bead widths and tool selections. Missing or mixed coverage stops the count. Check the actual print for opacity and the full design for narrow strokes.",
    )


def review_settings(project, info, wall=None, overrides=None, seam=None):
    """Compare intent, project and emitted settings. Tool numbers are zero-based."""
    actual = info["settings"]
    issues = []
    for key, value in SEAMS.get(seam, {}).items():
        if project.get(key) != value or actual.get(key) != [value]:
            issues.append("seam-unverified-" + key)
        for rows in (overrides, info.get("overrides")):
            if any(r[2] == key and r[3] != value for r in rows or []):
                issues.append("seam-override-" + key)
    if seam == "scarf" and not info.get("rising_outer_wall_layers"):
        issues.append("scarf-ramp-unverified")
    wall = wall or project.get("wall_generator")
    if wall:
        if project.get("wall_generator") != wall or actual.get("wall_generator") != [wall]:
            issues.append("wall-generator-unverified")
        for rows in (overrides, info.get("overrides")):
            if any(r[2] == "wall_generator" and r[3] != wall for r in rows or []):
                issues.append("wall-generator-override")
    for key in ("initial_layer_line_width", "initial_layer_print_height", "layer_height",
                "nozzle_diameter", "sparse_infill_density", "sparse_infill_pattern",
                "printer_settings_id", "filament_settings_id", "filament_colour"):
        value = project.get(key)
        if value is not None and actual.get(key) != [str(v) for v in (value if isinstance(value, list) else [value])]:
            issues.append("project-" + key)
    if actual.get("sparse_infill_density") and float(actual["sparse_infill_density"][0].rstrip("%")) == 100:
        if actual.get("sparse_infill_pattern") in (None, ["cubic"]):
            issues.append("solid-infill-pattern-review")
    used = sorted(map(int, info["targets"]))
    count = len(actual.get("filament_settings_id", []))
    if any(t >= count for t in used):
        issues.append("missing-filament-entry")
    return dict(issues=sorted(set(issues)), layer_steps=info.get("layer_steps"),
                ironing_layers=info.get("ironing_layers"), rising_outer_wall_layers=info.get("rising_outer_wall_layers"),
                requested_wall=wall, requested_seam=seam, used_tools=used,
                unused_project_entries=[i for i in range(len(project.get("filament_settings_id", []))) if i not in used],
                unused_entries=[i for i in range(count) if i not in used],
                project_settings={k: project.get(k) for k in SETTINGS if k in project},
                emitted=actual)


def sequence(info, routes):
    steps = []
    for event in ([info["first_tool"]] if info["first_tool"] else []) + info["tool_changes"]:
        step = dict(event, slot=routes.get(str(event["tool"]), {}).get("slot", "unknown"))
        if "previous" in step:
            step["from_slot"] = routes.get(str(event["previous"]), {}).get("slot", "unknown")
        steps.append(step)
    duplicates = sorted({p["layer"] for p in info["pause_commands"]} &
                        {c["layer"] for c in info["tool_changes"]})
    external = {"external", "ext", "spool"}
    mixed = [e["layer"] for e in steps if "from_slot" in e and
             (e["from_slot"].lower() in external) != (e["slot"].lower() in external)]
    return dict(deposition_order=steps, pauses=info["pause_commands"],
                possible_manual_transitions=mixed,
                possible_duplicate_layers=duplicates, bridges=info["bridge_layers"])
