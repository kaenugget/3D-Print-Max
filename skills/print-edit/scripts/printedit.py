#!/usr/bin/env python3
"""printedit (3D Print Max): inspect, check, repair, CAD-edit, export generic 3MF, and diff Bambu Studio 3MF projects.

Standard library only. Slicing needs Bambu Studio installed (set BAMBU_STUDIO_BIN to override
the default macOS path). Never writes to the input file or to Bambu Studio's own settings.
"""
import argparse, collections, fnmatch, hashlib, json, os, re, shutil, subprocess, sys, tempfile, zipfile
import xml.etree.ElementTree as ET

BIN = os.environ.get("BAMBU_STUDIO_BIN", "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")
PROFILES = os.path.join(os.path.dirname(os.path.dirname(BIN)), "Resources", "profiles", "BBL")
BLENDER_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender_mesh.py")
GCODE_RE = re.compile(r"Metadata/plate_\d+\.gcode(\.md5)?$")
NS_CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NS_PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
NS_BAMBU = "http://schemas.bambulab.com/package/2021"
# Settings that change how a part prints or looks. Always shown, whether or not they were allowed.
WATCH = {
    "support_style",
    "support_threshold_angle",
    "support_on_build_plate_only",
    "support_bottom_z_distance",
    "support_object_xy_distance",
    "support_interface_top_layers",
    "support_interface_bottom_layers",
    "support_interface_spacing",
    "support_bottom_interface_spacing",
    "support_base_pattern",
    "support_base_pattern_spacing",

    "layer_height", "initial_layer_print_height", "initial_layer_line_width", "wall_loops", "sparse_infill_density",
    "wall_generator", "support_top_z_distance", "sparse_infill_pattern", "top_shell_layers", "bottom_shell_layers", "enable_support",
    "override_filament_scarf_seam_setting", "seam_slope_type", "filament_scarf_seam_type",
    "seam_slope_conditional", "seam_slope_inner_walls",
    "support_type", "enable_prime_tower", "brim_type", "fuzzy_skin", "seam_position",
    "nozzle_temperature", "nozzle_temperature_initial_layer", "curr_bed_type", "filament_type",
    "filament_colour", "printer_model", "nozzle_diameter", "print_sequence", "spiral_mode",
    "ironing_type", "outer_wall_speed", "filament_flow_ratio", "filament_max_volumetric_speed",
}
IGNORE = {"name", "from", "version", "inherits"}
BED_TEMP_KEYS = {"Cool Plate": "cool_plate_temp", "Engineering Plate": "eng_plate_temp", "High Temp Plate": "hot_plate_temp",
                 "Textured PEI Plate": "textured_plate_temp", "Supertack Plate": "supertack_plate_temp"}


def meta(el):
    return {m.get("key"): m.get("value") for m in el.findall("metadata") if m.get("key")}


def load(path):
    """Read the parts of a Bambu project that decide what gets printed."""
    z = zipfile.ZipFile(path)
    names = z.namelist()
    settings = json.loads(z.read("Metadata/project_settings.config")) if "Metadata/project_settings.config" in names else {}
    root = ET.fromstring(z.read("Metadata/model_settings.config")) if "Metadata/model_settings.config" in names else ET.Element("config")
    objects, by_id = [], {}
    for o in root.findall("object"):
        m = meta(o)
        parts = []
        for p in o.findall("part"):
            pm = meta(p)
            parts.append({
                "name": pm.pop("name", ""), "subtype": p.get("subtype"), "transform": pm.pop("matrix", None),
                "settings": {k: v for k, v in pm.items() if not k.startswith("source_")},
            })
        obj = {"id": o.get("id"), "name": m.pop("name", ""), "settings": m, "parts": parts, "plate": None, "placement": None}
        objects.append(obj)
        by_id[obj["id"]] = obj
    plates = []
    for pl in root.findall("plate"):
        pm = meta(pl)
        plates.append({"id": pm.get("plater_id"), "name": pm.get("plater_name", "")})
        for inst in pl.findall("model_instance"):
            oid = meta(inst).get("object_id")
            if oid in by_id:
                by_id[oid]["plate"] = pm.get("plater_id")
    model = z.read("3D/3dmodel.model").decode("utf-8", "replace") if "3D/3dmodel.model" in names else ""
    if not objects:
        # Files written by other tools carry no Bambu part data; list the plain 3MF objects instead.
        for tag in re.findall(r"<object\b[^>]*>", model):
            oid, name = re.search(r'\bid="(\d+)"', tag), re.search(r'\bname="([^"]*)"', tag)
            if oid:
                obj = {"id": oid.group(1), "name": name.group(1) if name else f"object {oid.group(1)}",
                       "settings": {}, "parts": [], "plate": None, "placement": None}
                objects.append(obj)
                by_id[obj["id"]] = obj
    for tag in re.findall(r"<item\b[^>]*>", model):
        oid, tr = re.search(r'objectid="(\d+)"', tag), re.search(r'transform="([^"]*)"', tag)
        if oid and oid.group(1) in by_id:
            by_id[oid.group(1)]["placement"] = tr.group(1) if tr else None
    meshes, painted = {}, set()
    for n in names:
        if n.startswith("3D/Objects/"):
            data = z.read(n)
            meshes[n] = hashlib.md5(data).hexdigest()
            painted |= {k for k in ("paint_color", "paint_supports", "paint_seam", "paint_fuzzy_skin") if k.encode() in data}
    return {"path": path, "settings": settings, "objects": objects, "plates": plates, "meshes": meshes,
            "painted": sorted(painted), "sliced": any(GCODE_RE.match(n) for n in names)}


def categories():
    """Map each setting key to machine / filament / process using Bambu Studio's own base presets."""
    out = {}
    for cat, files in (("machine", ["fdm_machine_common", "fdm_bbl_3dp_001_common", "fdm_bbl_3dp_002_common"]),
                       ("filament", ["fdm_filament_common"]),
                       ("process", ["fdm_process_common", "fdm_process_single_common", "fdm_process_dual_common"])):
        for f in files:
            try:
                for k in json.load(open(os.path.join(PROFILES, cat, f + ".json"))):
                    out.setdefault(k, cat)
            except OSError:
                pass
    out.update({"printer_settings_id": "machine", "printer_model": "machine", "print_settings_id": "process",
                "filament_settings_id": "filament", "filament_colour": "filament", "curr_bed_type": "process"})
    return out


def short(v):
    s = json.dumps(v) if not isinstance(v, str) else v
    return s if len(s) <= 70 else s[:67] + "..."


def keyed(items):
    """Key a list of named things by name, numbering repeats so duplicates still pair up."""
    seen, out = collections.Counter(), {}
    for it in items:
        seen[it["name"]] += 1
        out[it["name"] if seen[it["name"]] == 1 else f'{it["name"]}#{seen[it["name"]]}'] = it
    return out


def diff(a, b):
    """Every change between two projects as (path, before, after)."""
    ch, cat = [], categories()
    for k in sorted(set(a["settings"]) | set(b["settings"])):
        if k not in IGNORE and a["settings"].get(k) != b["settings"].get(k):
            ch.append((f'{cat.get(k, "project")}/{k}', a["settings"].get(k), b["settings"].get(k)))
    oa, ob = keyed(a["objects"]), keyed(b["objects"])
    for name in list(oa) + [n for n in ob if n not in oa]:
        x, y = oa.get(name), ob.get(name)
        if x is None or y is None:
            ch.append((f"object/{name}/exists", x is not None, y is not None))
            continue
        for k in sorted(set(x["settings"]) | set(y["settings"])):
            if x["settings"].get(k) != y["settings"].get(k):
                ch.append((f"object/{name}/{k}", x["settings"].get(k), y["settings"].get(k)))
        for k in ("plate", "placement"):
            if x[k] != y[k]:
                ch.append((f"object/{name}/{k}", x[k], y[k]))
        pa, pb = keyed(x["parts"]), keyed(y["parts"])
        for pn in list(pa) + [n for n in pb if n not in pa]:
            p, q = pa.get(pn), pb.get(pn)
            if p is None or q is None:
                ch.append((f"part/{name}/{pn}/exists", p is not None, q is not None))
                continue
            for k in ("subtype", "transform"):
                if p[k] != q[k]:
                    ch.append((f"part/{name}/{pn}/{k}", p[k], q[k]))
            for k in sorted(set(p["settings"]) | set(q["settings"])):
                if p["settings"].get(k) != q["settings"].get(k):
                    ch.append((f"part/{name}/{pn}/{k}", p["settings"].get(k), q["settings"].get(k)))
    if len(a["plates"]) != len(b["plates"]):
        ch.append(("plates/count", len(a["plates"]), len(b["plates"])))
    for n in sorted(set(a["meshes"]) | set(b["meshes"])):
        if a["meshes"].get(n) != b["meshes"].get(n):
            ch.append((f"geometry/{n}", a["meshes"].get(n, "absent")[:8], b["meshes"].get(n, "absent")[:8]))
    return ch


def run_slice(path):
    """Slice every plate headlessly in a throwaway data directory. Returns (ok, message, plates, outdir)."""
    if not os.path.exists(BIN):
        return False, f"Bambu Studio not found at {BIN}", [], None
    out = tempfile.mkdtemp(prefix="printmax-")
    os.makedirs(os.path.join(out, "datadir"))
    cmd = [BIN, "--datadir", os.path.join(out, "datadir"), "--debug", "1", "--slice", "0",
           "--outputdir", out, "--export-3mf", "sliced.gcode.3mf", os.path.abspath(path)]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, cwd=out,
                           env=dict(os.environ, HOME=out, CFFIXED_USER_HOME=out))
    except subprocess.TimeoutExpired:
        return False, "slicing timed out after 30 minutes", [], out
    res_path = os.path.join(out, "result.json")
    if not os.path.exists(res_path):
        return False, f"slicer exited {p.returncode} without a result", [], out
    res = json.load(open(res_path))
    ok = p.returncode == 0 and res.get("return_code") == 0
    return ok, res.get("error_string", ""), res.get("sliced_plates", []), out


def layer_fingerprints(gcode):
    """Per layer: Z height and the number of extruding moves.

    Move counts, not exact toolpaths: Bambu Studio's output is not byte-repeatable between runs
    (fuzzy skin is randomised, and the odd layer shifts even without it), so an exact comparison
    reports changes that are not there.
    """
    out, n, z = [], None, None
    for line in open(gcode, errors="replace"):
        if line.startswith("; CHANGE_LAYER"):
            if n is not None:
                out.append((z, n))
            n, z = 0, None
        elif line.startswith("; Z_HEIGHT:"):
            z = line.split(":", 1)[1].strip()
        elif n is not None and line[:2] in ("G1", "G2", "G3") and " E" in line and (" X" in line or " Y" in line):
            n += 1
    if n is not None:
        out.append((z, n))
    return out


def fmt_time(s):
    s = int(round(s))
    return f"{s // 3600}h {s % 3600 // 60:02d}m" if s >= 3600 else f"{s // 60}m {s % 60:02d}s"


def slice_section(a, b):
    lines, failed = [], False
    ra, rb = run_slice(a["path"]), run_slice(b["path"])
    for label, r in (("before", ra), ("after", rb)):
        if not r[0]:
            lines.append(f"  {label}: SLICE FAILED: {r[1]}")
            failed = True
    if failed:
        return lines, True
    for i in range(max(len(ra[2]), len(rb[2]))):
        if i >= len(ra[2]) or i >= len(rb[2]):
            lines.append(f"  plate {i + 1}: exists only {'before' if i < len(ra[2]) else 'after'}")
            continue
        x, y = ra[2][i], rb[2][i]
        tower = lambda r: r["feature_type_times"].get("Prime tower", 0)
        grams = lambda r: " + ".join(f'{f["total_used_g"]:.2f}' for f in r["filaments"])
        box = lambda r: {o["name"]: "{width:.2f} x {depth:.2f} x {height:.2f} mm at ({x:.1f}, {y:.1f})".format(**o["bbox"]) for o in r.get("objects", [])}
        lines.append(f"  plate {i + 1}")
        for name in sorted(set(box(x)) | set(box(y))):
            p, q = box(x).get(name, "absent"), box(y).get(name, "absent")
            lines.append(f'    printed size      {p} -> {"same" if p == q else q}   ("{name}")')
        lines.append(f'    print time        {fmt_time(x["total_predication"])} -> {fmt_time(y["total_predication"])}')
        lines.append(f"    filament (g)      {grams(x)} -> {grams(y)}")
        lines.append(f'    filament changes  {x["filament_change_times"]} -> {y["filament_change_times"]}')
        if tower(x) or tower(y):
            lost = "   <-- prime tower removed" if tower(x) and not tower(y) else ""
            lines.append(f"    prime tower       {fmt_time(tower(x))} -> {fmt_time(tower(y))}{lost}")
        if x["warning_message"] or y["warning_message"]:
            lines.append(f'    slicer warnings   {x["warning_message"] or "none"} -> {y["warning_message"] or "none"}')
        la = layer_fingerprints(os.path.join(ra[3], f"plate_{i + 1}.gcode"))
        lb = layer_fingerprints(os.path.join(rb[3], f"plate_{i + 1}.gcode"))
        if [z for z, _ in la] != [z for z, _ in lb]:
            lines.append(f"    layers            {len(la)} -> {len(lb)} (layer heights differ, so every layer is new toolpath)")
        else:
            changed = [z for (z, n1), (_, n2) in zip(la, lb) if abs(n2 - n1) > 0.10 * max(n1, 1)]
            span = f" (Z {changed[0]} to {changed[-1]} mm)" if changed else ""
            lines.append(f"    layers            {len(changed)} of {len(la)} changed their extrusion moves by more than 10%{span}")
    return lines, False


def cmd_receipt(args):
    a, b = load(args.before), load(args.after)
    changes = diff(a, b)
    # Bambu Studio rewrites part transforms and mesh files when it saves, even if nothing moved.
    # Those are reported separately; the sliced size is what shows whether the shape changed.
    stored = [c for c in changes if c[0].startswith("geometry/") or c[0].endswith("/transform")]
    changes = [c for c in changes if c not in stored]
    allowed = lambda path: any(fnmatch.fnmatchcase(path, pat) for pat in args.allow)
    inside = [c for c in changes if allowed(c[0])]
    outside = [c for c in changes if not allowed(c[0])]
    show = lambda c: f"  {c[0]}: {short(c[1])} -> {short(c[2])}"
    print(f"RECEIPT  {os.path.basename(args.before)} -> {os.path.basename(args.after)}")
    if not changes:
        print("\nNo differences in settings, parts, plates or geometry.")
    if args.allow:
        print(f"\nRequested changes ({len(inside)})")
        watched = [c for c in inside if c[0].split("/")[-1] in WATCH or not c[0].startswith(("machine/", "filament/"))]
        for c in watched[:40]:
            print(show(c))
        rest = len(inside) - len(watched[:40])
        if rest:
            print(f"  ... and {rest} routine machine/filament values from the new presets")
        print(f"\nOutside what was asked ({len(outside)})")
    else:
        print(f"\nChanges ({len(outside)})")
    important = [c for c in outside if c[0].split("/")[-1] in WATCH or c[0].split("/")[0] in ("object", "part", "plates", "geometry")]
    for c in important:
        print(show(c))
    others = [c for c in outside if c not in important]
    for c in others[:args.max]:
        print(show(c))
    if len(others) > args.max:
        print(f"  ... and {len(others) - args.max} more (rerun with --max {len(others)} to list them)")
    if stored:
        check = "the printed size below shows whether the shape changed" if args.slice else "rerun with --slice to see whether the shape changed"
        print(f"\nStored geometry is written differently in {len(stored)} place(s); {check}.")
    slice_failed = False
    if args.slice:
        print("\nSlice comparison (Bambu Studio, headless)")
        lines, slice_failed = slice_section(a, b)
        print("\n".join(lines))
    if slice_failed:
        return 1
    return 2 if args.allow and outside else 0


def cmd_inspect(args):
    p = load(args.file)
    s = p["settings"]
    print(f'{os.path.basename(args.file)}  ({"sliced" if p["sliced"] else "not sliced"})')
    print(f'  printer   {s.get("printer_settings_id")}')
    print(f'  process   {s.get("print_settings_id")}  layer {s.get("layer_height")} mm, {s.get("wall_loops")} walls, infill {s.get("sparse_infill_density")}')
    bed = s.get("curr_bed_type")
    if bed:
        temps = s.get(BED_TEMP_KEYS.get(bed, ""))
        print(f'  bed       {bed}' + (f', {temps[0]} C' if temps else ""))
    for i, name in enumerate(s.get("filament_settings_id", []), 1):
        colour = (s.get("filament_colour") or [])[i - 1:i]
        print(f'  filament {i}  {name}  {colour[0] if colour else ""}')
    if p["painted"]:
        print(f'  painted   {", ".join(p["painted"])}')
    for pl in p["plates"] or [{"id": None, "name": ""}]:
        print(f'  plate {pl["id"]}  {pl["name"]}' if pl["id"] else "  no plate layout saved in this file")
        for o in p["objects"]:
            if o["plate"] != pl["id"]:
                continue
            extra = {k: v for k, v in o["settings"].items() if k != "extruder"}
            print(f'    object "{o["name"]}"  filament {o["settings"].get("extruder", "-")}  {extra or ""}')
            for part in o["parts"]:
                extra = {k: v for k, v in part["settings"].items() if k != "extruder"}
                kind = "" if part["subtype"] == "normal_part" else f' [{part["subtype"]}]'
                print(f'      part "{part["name"]}"{kind}  filament {part["settings"].get("extruder", "-")}  {extra or ""}')
    return 0


def cmd_set(args):
    if os.path.abspath(args.src) == os.path.abspath(args.dst):
        sys.exit("refusing to overwrite the input file; choose a different output path")
    overrides = dict(kv.split("=", 1) for kv in args.settings)
    zin = zipfile.ZipFile(args.src)
    if "Metadata/model_settings.config" not in zin.namelist():
        sys.exit("this file has no Bambu part data (it was not saved by Bambu Studio). "
                 "Open it in Bambu Studio, save it as a project, and run `set` on that file.")
    known = set(json.loads(zin.read("Metadata/project_settings.config")))
    unknown = sorted(k for k in overrides if k not in known and k != "extruder")
    if unknown:
        sys.exit(f"unknown setting(s): {', '.join(unknown)}. Keys must be Bambu Studio setting names, e.g. fuzzy_skin.")
    root = ET.fromstring(zin.read("Metadata/model_settings.config"))
    hits = []
    for obj in root.findall("object"):
        oname = meta(obj).get("name", "")
        if args.object and not re.search(args.object, oname, re.I):
            continue
        targets = [obj] if not args.part else [p for p in obj.findall("part") if re.search(args.part, meta(p).get("name", ""), re.I)]
        for t in targets:
            for k, v in overrides.items():
                existing = next((m for m in t.findall("metadata") if m.get("key") == k), None)
                if existing is not None:
                    existing.set("value", v)
                else:
                    kids = list(t)
                    at = next((i for i, c in enumerate(kids) if c.tag in ("part", "mesh_stat")), len(kids))
                    t.insert(at, ET.Element("metadata", {"key": k, "value": v}))
            hits.append(f'{oname} / {meta(t).get("name", "")}' if t is not obj else oname)
    if not hits:
        sys.exit("nothing matched; run `inspect` to see object and part names")
    ET.indent(root, space="  ")
    new_cfg = ('<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n").encode()
    with zipfile.ZipFile(args.dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if GCODE_RE.match(item.filename):
                continue  # old toolpaths no longer match the project
            zout.writestr(item, new_cfg if item.filename == "Metadata/model_settings.config" else zin.read(item.filename))
    for h in hits:
        print(f"set {overrides} on {h}")
    print(f"wrote {args.dst}")
    jdir = _journal_dir(args)
    if jdir:
        settings = ", ".join(f"{k}={v}" for k, v in overrides.items())
        journal_add(jdir, by=getattr(args, 'by', None), kind="settings", note=f"Slicer settings {settings} on {len(hits)} target(s)",
                    cmd=_cmdline(), receipt=[f"set {overrides} on {h}" for h in hits] + [f"wrote {args.dst}"])
    return 0


def find_blender():
    """Find a Blender binary from BLENDER_BIN, PATH, or standard macOS install."""
    env_bin = os.environ.get("BLENDER_BIN")
    if env_bin and os.path.exists(env_bin):
        return env_bin
    for candidate in (shutil.which("blender"), "/opt/homebrew/bin/blender",
                      "/Applications/Blender.app/Contents/MacOS/Blender"):
        if candidate and os.path.exists(candidate):
            return candidate
    return None


def run_blender_mesh(subcmd, extra_args):
    """Run blender_mesh.py headlessly and return its parsed JSON stdout."""
    blender = find_blender()
    if not blender:
        return None, "Blender not found (install Blender or set BLENDER_BIN)"
    cmd = [blender, "--background", "--factory-startup", "--python", BLENDER_SCRIPT, "--", subcmd] + extra_args
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return None, "Blender mesh operation timed out after 10 minutes"
    # Extract the JSON object from stdout (Blender may print a banner line before/after)
    out = p.stdout
    start = out.find("{")
    end = out.rfind("}")
    if p.returncode != 0 or start == -1 or end == -1:
        err = (p.stderr or p.stdout or f"exit code {p.returncode}").strip()
        tail = "\n".join(err.splitlines()[-15:])
        return None, f"Blender failed (exit {p.returncode}): {tail}"
    try:
        return json.loads(out[start : end + 1]), None
    except json.JSONDecodeError as exc:
        return None, f"Could not parse Blender JSON output: {exc}"


def run_bambu_info(path):
    """Run Bambu Studio --info for quick manifold/bbox/volume stats."""
    if not os.path.exists(BIN):
        return None, f"Bambu Studio not found at {BIN}"
    out = tempfile.mkdtemp(prefix="printmax-info-")
    os.makedirs(os.path.join(out, "datadir"))
    cmd = [BIN, "--datadir", os.path.join(out, "datadir"), "--info", os.path.abspath(path)]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        return None, "Bambu Studio --info timed out"
    finally:
        shutil.rmtree(out, ignore_errors=True)
    info = {}
    for line in (p.stdout + "\n" + p.stderr).splitlines():
        if " = " in line:
            k, v = line.split(" = ", 1)
            info[k.strip()] = v.strip()
    return info or None, None if p.returncode == 0 else f"exit {p.returncode}"


def _norm_hex_color(c):
    c = (c or "").strip().upper()
    if re.fullmatch(r"#[0-9A-F]{6}", c):
        return c + "FF"
    if re.fullmatch(r"#[0-9A-F]{8}", c):
        return c
    return None


def _clean_model_xml(raw_bytes, name_map=None, extruder_map=None, colors=None, strip_paint=True, is_root=True):
    """Strip Bambu extensions from a 3MF .model XML, inject standard names and optional <basematerials>."""
    ET.register_namespace("", NS_CORE)
    ET.register_namespace("p", NS_PROD)
    root = ET.fromstring(raw_bytes)
    # Keep rights notices for manual review before sharing.
    for parent in root.iter():
        for m in list(parent):
            if m.tag.split("}")[-1] != "metadata":
                continue
            key = m.get("name", "").lower()
            if key == "application" and parent is root and is_root:
                m.text = "3d-print-max-generic-3mf"
            elif not any(word in key for word in ("license", "copyright", "attribution")):
                parent.remove(m)

    res = next((c for c in root if c.tag.split("}", 1)[-1] == "resources"), None)
    colors_applied = 0
    names_applied = 0
    paint_stripped = 0

    if res is not None:
        # Remove any existing Bambu-only attributes on objects/triangles and apply names/colors
        existing_ids = {int(r.get("id")) for r in res if r.get("id","").isdigit()}
        mesh_objects = []
        for obj in res:
            if obj.tag.split("}", 1)[-1] != "object":
                continue
            oid = obj.get("id")
            if oid and oid.isdigit():
                existing_ids.add(int(oid))
            if name_map and oid in name_map and not obj.get("name"):
                obj.set("name", name_map[oid])
                names_applied += 1
            elif name_map and oid in name_map:
                obj.set("name", name_map[oid])
                names_applied += 1
            has_mesh = any(sub.tag.split("}", 1)[-1] == "mesh" for sub in obj)
            if has_mesh:
                mesh_objects.append(obj)
                if strip_paint:
                    for tri in obj.iter():
                        if tri.tag.split("}", 1)[-1] == "triangle":
                            for attr in list(tri.attrib):
                                local_attr = attr.split("}", 1)[-1]
                                if local_attr in ("paint_color", "paint_supports", "paint_seam", "paint_fuzzy_skin"):
                                    del tri.attrib[attr]
                                    paint_stripped += 1

        # Inject standard 3MF <basematerials> when colors are requested and this file holds meshes
        norm_colors = [_norm_hex_color(c) for c in (colors or [])]
        used = {str(extruder_map.get(obj.get("id"), "1")) for obj in mesh_objects} if extruder_map else set()
        if used and any(norm_colors) and not any(obj.get("pid") for obj in mesh_objects):
            bm_id = str(max(existing_ids or {0}) + 1)
            bm_el = ET.Element(f"{{{NS_CORE}}}basematerials", {"id": bm_id})
            valid_slots = {}
            pidx = 0
            for slot_idx, col in enumerate(norm_colors, 1):
                if col and str(slot_idx) in used:
                    ET.SubElement(bm_el, f"{{{NS_CORE}}}base", {"name": f"Color {slot_idx}", "displaycolor": col})
                    valid_slots[str(slot_idx)] = str(pidx)
                    pidx += 1
            if valid_slots:
                res.insert(0, bm_el)
                for obj in mesh_objects:
                    oid = obj.get("id")
                    slot = str(extruder_map.get(oid, "1"))
                    if slot in valid_slots:
                        obj.set("pid", bm_id)
                        obj.set("pindex", valid_slots[slot])
                        colors_applied += 1

    # Clean Bambu attributes on root element if any
    for attr in list(root.attrib):
        if NS_BAMBU in attr:
            del root.attrib[attr]

    xml_out = ('<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n").encode("utf-8")
    return xml_out, names_applied, colors_applied, paint_stripped


def cmd_export_generic(args):
    """Strip Bambu printer/profile/plate/G-code metadata to produce a printer-independent 3MF."""
    if os.path.abspath(args.src) == os.path.abspath(args.dst):
        sys.exit("refusing to overwrite the input file; choose a different output path")

    if args.flatten:
        # Use Blender to emit a single self-contained Core-only 3D/3dmodel.model (no Production extension)
        res, err = run_blender_mesh("edit-mesh", [args.src, args.dst, "--no-drop-to-bed"])
        if err:
            sys.exit(err)
        print(f"EXPORTED GENERIC 3MF (flattened Core-only)  {os.path.basename(args.src)} -> {os.path.basename(args.dst)}")
        print(f"  parts      {res['after']['parts']}  ({res['after']['triangles']} triangles)")
        print(f"  size       {' x '.join(f'{v:.2f}' for v in res['after']['size_mm'])} mm")
        print(f"  stripped   all printer, filament, process, plate and G-code metadata (single 3D/3dmodel.model)")
        print(f"wrote {args.dst}")
        return 0

    with zipfile.ZipFile(args.src, "r") as zin:
        names = zin.namelist()
        if "3D/3dmodel.model" not in names:
            sys.exit("input is not a valid 3MF archive (missing 3D/3dmodel.model)")

        # Read Bambu settings for summary + optional name/color preservation
        settings = json.loads(zin.read("Metadata/project_settings.config")) if "Metadata/project_settings.config" in names else {}
        colors = [] if args.no_colors else (settings.get("filament_colour") or [])
        printer_was = settings.get("printer_settings_id") or settings.get("printer_model")
        process_was = settings.get("print_settings_id")

        obj_names = {}
        part_names = {}
        obj_extruders = {}
        part_extruders = {}
        if "Metadata/model_settings.config" in names:
            mroot = ET.fromstring(zin.read("Metadata/model_settings.config"))
            for o in mroot.findall("object"):
                oid = o.get("id")
                om = meta(o)
                if oid and om.get("name"):
                    obj_names[oid] = om["name"]
                if oid and om.get("extruder"):
                    obj_extruders[oid] = om["extruder"]
                for p in o.findall("part"):
                    pid = p.get("id")
                    pm = meta(p)
                    if pid and pm.get("name"):
                        part_names[pid] = pm["name"]
                    if pid:
                        part_extruders[pid] = pm.get("extruder") or om.get("extruder") or "1"

        # Clean [Content_Types].xml and _rels/.rels so no Bambu thumbnails/gcode are referenced
        ct_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
            '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
            '  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
            '</Types>\n'
        ).encode("utf-8")
        rels_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
            '  <Relationship Target="/3D/3dmodel.model" Id="rel-1" '
            'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
            '</Relationships>\n'
        ).encode("utf-8")

        stripped_files = [n for n in names if n.startswith("Metadata/")]
        model_objs = [n for n in names if n.startswith("3D/Objects/") and n.endswith(".model")]
        has_prod = bool(model_objs)

        total_names = 0
        total_colors = 0
        total_paint = 0

        with zipfile.ZipFile(args.dst, "w", zipfile.ZIP_DEFLATED) as zout:
            zout.writestr("[Content_Types].xml", ct_xml)
            zout.writestr("_rels/.rels", rels_xml)

            main_xml, n1, c1, p1 = _clean_model_xml(
                zin.read("3D/3dmodel.model"),
                name_map=obj_names if has_prod else {**obj_names, **part_names},
                extruder_map=obj_extruders if has_prod else {**obj_extruders, **part_extruders},
                colors=colors,
                strip_paint=not args.keep_paint,
                is_root=True,
            )
            total_names += n1
            total_colors += c1
            total_paint += p1
            zout.writestr("3D/3dmodel.model", main_xml)

            if has_prod:
                # Rebuild 3D/_rels/3dmodel.model.rels referencing only preserved 3D/Objects/*.model files
                rel_lines = [
                    '<?xml version="1.0" encoding="UTF-8"?>',
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
                ]
                for i, obj_path in enumerate(sorted(model_objs), 1):
                    rel_lines.append(
                        f'  <Relationship Target="/{obj_path}" Id="rel-{i}" '
                        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
                    )
                rel_lines.append("</Relationships>\n")
                zout.writestr("3D/_rels/3dmodel.model.rels", "\n".join(rel_lines).encode("utf-8"))

                for obj_path in model_objs:
                    oxml, n2, c2, p2 = _clean_model_xml(
                        zin.read(obj_path),
                        name_map=part_names,
                        extruder_map=part_extruders,
                        colors=colors,
                        strip_paint=not args.keep_paint,
                        is_root=False,
                    )
                    total_names += n2
                    total_colors += c2
                    total_paint += p2
                    zout.writestr(obj_path, oxml)

    print(f"EXPORTED GENERIC 3MF  {os.path.basename(args.src)} -> {os.path.basename(args.dst)}")
    if printer_was:
        print(f"  removed printer   {printer_was}")
    if process_was:
        print(f"  removed process   {process_was}")
    print(f"  stripped entries  {len(stripped_files)} Bambu Metadata/* file(s)")
    print(f"  preserved         {total_names} named object/part(s), {total_colors} standard 3MF color assignment(s)")
    if total_paint:
        print(f"  cleaned paint     stripped Bambu paint attributes from {total_paint} triangle(s)")
    print(f"wrote {args.dst}")
    return 0


def _print_check_summary(title, report, slice_warnings=None):
    s = report["summary"]
    issues = report["issues"]
    print(f"CHECK  {title}")
    print(f"  size         {s['size_mm'][0]:.2f} x {s['size_mm'][1]:.2f} x {s['size_mm'][2]:.2f} mm  (Z {s['min_mm'][2]:.2f} to {s['max_mm'][2]:.2f} mm)")
    print(f"  geometry     {s['parts']} part(s), {s['triangles']} triangles, {s['shells']} shell(s)")
    print(f"  manifold     {'YES' if s['manifold'] else 'NO'}  (open edges: {s['open_edges']}, non-manifold: {s['non_manifold_edges']}, inverted shells: {s['inverted_shells']})")
    print(f"  overhangs    {s['overhang_area_mm2']:.1f} mm² ({s['overhang_pct']:.1f}% > {s['overhang_threshold_deg']:.0f}°, worst {s['worst_overhang_deg']:.0f}°)")
    min_w = f"{s['min_wall_mm']:.2f} mm" if s["min_wall_mm"] is not None else "n/a"
    print(f"  walls        min detected {min_w} (nozzle {s['nozzle_mm']:.2f} mm)")
    print(f"  bed contact  {s['bed_contact_mm2']:.1f} mm²  (height/base ratio {s['height_to_base_ratio']:.2f}x)")
    if report.get("render"):
        print(f"  highlight    {report['render']}")
    if issues:
        print(f"\nFindings ({len(issues)}):")
        for it in issues:
            tag = "ERROR" if it["severity"] == "error" else "WARN "
            print(f"  [{tag}] ({it['fix_layer']}) {it['summary']}")
            print(f"          Fix: {it['suggestion']}")
    else:
        print("\nNo geometry or printability issues detected.")
    if slice_warnings is not None:
        print("\nSlicer check (Bambu Studio, headless):")
        if not slice_warnings:
            print("  No slicer warnings.")
        else:
            for w in slice_warnings:
                print(f"  [SLICER] {w}")


def cmd_check(args):
    """Audit a .3mf, .stl, .obj, or .ply model for mesh & printability errors, optionally highlighting in PNG."""
    extra = ["--nozzle", str(args.nozzle), "--overhang", str(args.overhang), "--build-volume", args.build_volume]
    if args.render:
        extra += ["--render", args.render]
    report, err = run_blender_mesh("check", [args.file] + extra)
    if err:
        # Fallback to Bambu Studio --info if Blender is missing
        info, berr = run_bambu_info(args.file)
        if info:
            print(f"CHECK (Bambu Studio --info fallback; {err})")
            for k, v in info.items():
                print(f"  {k}: {v}")
            bulky = False
            try:
                vol = float(info["volume"])
                dims = [float(info[k]) for k in ("size_x", "size_y", "size_z")]
                fill = vol / max(dims[0] * dims[1] * dims[2], 1e-6)
                if vol > 100_000 and fill > 0.5 and min(dims) > 20:
                    bulky = True
                    print(f"  [WARN ] Large solid shape, confirm the purpose: {vol / 1000:.0f} cm³ ({fill * 100:.0f}% of its box; "
                          f"about {vol / 1000 * 1.24:.0f} g in PLA if printed solid). Right if mass or compression is the job "
                          f"(weighted base, doorstop, vise jaws); otherwise hollow it with ribs or a honeycomb. See `guide.py purpose`.")
            except (KeyError, ValueError):
                pass
            return 0 if info.get("manifold") == "yes" and not bulky else 2
        sys.exit(err)

    import adhesion
    project = load(args.file) if zipfile.is_zipfile(args.file) else {}
    settings = project.get("settings", {})
    materials = settings.get("filament_type", [])
    material = args.material or (",".join(sorted(set(materials))) if isinstance(materials,list) else materials)
    plate = args.plate_type or settings.get("curr_bed_type","")
    objects = project.get("objects",[])
    brim = "unknown"
    if settings:
        flags = []
        for obj in objects or [{}]:
            opts = dict(settings, **obj.get("settings",{}))
            flags.append(opts.get("brim_type") in ("outer_only","outer_and_inner","brim_outer_only","brim_outer_and_inner")
                         and float(opts.get("brim_width",0))>0)
        brim = "configured" if all(flags) else "mixed" if any(flags) else "auto-or-off"
    slice_warnings = None
    if args.slice:
        ok, msg, plates, outdir = run_slice(args.file)
        slice_warnings = []
        if not ok:
            slice_warnings.append(f"SLICE FAILED: {msg}")
        else:
            for i, pl in enumerate(plates, 1):
                if pl.get("warning_message"):
                    slice_warnings.append(f"plate {i}: {pl['warning_message']}")
        if outdir:
            gcode = os.path.join(outdir, "plate_1.gcode")
            if ok and len(plates)==1 and len(objects)<=1 and report["summary"]["shells"] == 1 and os.path.isfile(gcode):
                brim = "observed" if adhesion.has_brim(gcode) else "not-observed"
            shutil.rmtree(outdir, ignore_errors=True)
        report["slice_warnings"] = slice_warnings

    adhesion.assess(report, material, plate, args.adhesion, brim)
    jdir = _journal_dir(args)
    if jdir:
        errs = sum(1 for i in report["issues"] if i["severity"] == "error")
        warns = len(report["issues"]) - errs
        journal_add(jdir, by=getattr(args, 'by', None), kind="check", note=f"Checked {os.path.basename(args.file)}: {errs} error(s), {warns} warning(s)",
                    cmd=_cmdline(), issues=[{"severity": i["severity"], "code": i["code"], "summary": i["summary"]} for i in report["issues"]],
                    receipt=slice_warnings or None)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_check_summary(os.path.basename(args.file), report, slice_warnings)
        print(f"  adhesion     {material or 'unknown material'}, {plate or 'unknown plate'}, brim {brim}, contact {report['contact_assessment']['percent_of_xy_box']}% of XY box")

    has_issues = bool(report["issues"]) or bool(slice_warnings)
    return 2 if has_issues else 0


def _print_delta_receipt(verb, res):
    lines = _delta_receipt_lines(verb, res)
    print("\n".join(lines))
    return lines


def _delta_receipt_lines(verb, res):
    out = []
    print = out.append  # collect the receipt as lines; the caller prints and journals them
    b, a = res["before"], res["after"]
    print(f"{verb}  {os.path.basename(res['input'])} -> {os.path.basename(res['output'])}")
    print("  actions")
    for act in res["actions"] or ["none"]:
        print(f"    - {act}")
    print("  before -> after")
    print(f"    size (mm)     {b['size_mm'][0]:.2f}x{b['size_mm'][1]:.2f}x{b['size_mm'][2]:.2f} -> {a['size_mm'][0]:.2f}x{a['size_mm'][1]:.2f}x{a['size_mm'][2]:.2f}")
    print(f"    Z range (mm)  {b['min_mm'][2]:.2f}..{b['max_mm'][2]:.2f} -> {a['min_mm'][2]:.2f}..{a['max_mm'][2]:.2f}")
    print(f"    triangles     {b['triangles']} -> {a['triangles']}")
    print(f"    manifold      {'YES' if b['manifold'] else 'NO'} -> {'YES' if a['manifold'] else 'NO'}  (open edges {b['open_edges']} -> {a['open_edges']}, inverted {b['inverted_shells']} -> {a['inverted_shells']})")
    print(f"    overhangs     {b['overhang_area_mm2']:.1f} -> {a['overhang_area_mm2']:.1f} mm²")
    print(f"    bed contact   {b['bed_contact_mm2']:.1f} -> {a['bed_contact_mm2']:.1f} mm²")
    if res.get("render"):
        print(f"  highlight     {res['render']}")
    rem = res.get("remaining_issues") or []
    if rem:
        print(f"\nRemaining findings ({len(rem)}):")
        for it in rem:
            tag = "ERROR" if it["severity"] == "error" else "WARN "
            print(f"  [{tag}] {it['summary']}")
    else:
        print("\nRemaining findings: none.")
    print(f"wrote {res['output']}")
    return out


def cmd_repair(args):
    """Repair common mesh defects and orientation issues via headless Blender, writing a new file."""
    if os.path.abspath(args.src) == os.path.abspath(args.dst):
        sys.exit("refusing to overwrite the input file; choose a different output path")
    if os.path.lexists(args.dst):
        sys.exit("choose a new output file for a repair")
    extra = [args.src, args.dst, "--nozzle", str(args.nozzle), "--overhang", str(args.overhang),
             "--max-hole-sides", str(args.max_hole_sides)]
    if args.part:
        extra += ["--part", args.part]
    if args.fix_all or not any([args.fix_normals, args.fill_holes, args.drop_to_bed, args.auto_orient, args.solidify, args.remesh]):
        extra.append("--fix-all")
    if args.fix_normals:
        extra.append("--fix-normals")
    if args.fill_holes:
        extra.append("--fill-holes")
    if args.drop_to_bed:
        extra.append("--drop-to-bed")
    if args.auto_orient:
        extra.append("--auto-orient")
    if args.solidify is not None:
        extra += ["--solidify", str(args.solidify)]
    if args.remesh is not None:
        extra += ["--remesh", str(args.remesh)]
    if args.render:
        extra += ["--render", args.render]
    res, err = run_blender_mesh("repair", extra)
    if err:
        sys.exit(err)
    lines = _print_delta_receipt("REPAIR", res)
    _journal_after_edit(args, "repair", res["actions"], lines)
    return 0


def cmd_edit_mesh(args):
    """Apply CAD-style geometry edits (scale, clearance offset, plane cut, holes, pockets, bosses) to a mesh."""
    if os.path.abspath(args.src) == os.path.abspath(args.dst):
        sys.exit("refusing to overwrite the input file; choose a different output path")
    extra = [args.src, args.dst, "--nozzle", str(args.nozzle), "--overhang", str(args.overhang)]
    if args.part:
        extra += ["--part", args.part]
    if args.scale is not None:
        extra += ["--scale", str(args.scale)]
    if args.scale_xyz:
        extra += ["--scale-xyz", args.scale_xyz]
    if args.size_x is not None:
        extra += ["--size-x", str(args.size_x)]
    if args.size_y is not None:
        extra += ["--size-y", str(args.size_y)]
    if args.size_z is not None:
        extra += ["--size-z", str(args.size_z)]
    if args.rotate_xyz:
        extra += ["--rotate-xyz", args.rotate_xyz]
    if args.offset is not None:
        extra += ["--offset", str(args.offset)]
    if args.offset_xy is not None:
        extra += ["--offset-xy", str(args.offset_xy)]
    if args.flatten_bottom is not None:
        extra += ["--flatten-bottom", str(args.flatten_bottom)]
    if args.cut_z is not None:
        extra += ["--cut-z", str(args.cut_z), "--keep", args.keep]
    for h in args.add_hole:
        extra += ["--add-hole", h]
    for b in args.add_box_cut:
        extra += ["--add-box-cut", b]
    for b in args.add_boss:
        extra += ["--add-boss", b]
    if args.no_drop_to_bed:
        extra.append("--no-drop-to-bed")
    if args.render:
        extra += ["--render", args.render]
    res, err = run_blender_mesh("edit-mesh", extra)
    if err:
        sys.exit(err)
    lines = _print_delta_receipt("EDIT-MESH", res)
    _journal_after_edit(args, "edit-mesh", res["actions"], lines)
    return 0


# --- Parametric CAD (.scad / .py CadQuery / build123d / Blender Python) helpers ---

SCAD_PARAM_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([^;\n]+?)\s*;(\s*//.*)?$")
PY_PARAM_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([+-]?\d+(?:\.\d+)?|True|False|['\"][^'\"]*['\"])(\s*#.*)?$")


def _detect_cad_kind(path, text):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".scad":
        return "openscad"
    if ext == ".py":
        if "build123d" in text:
            return "build123d"
        if "cadquery" in text:
            return "cadquery"
        if re.search(r"(?:^|\n)\s*(?:import\s+[^\n]*\bbpy\b|from\s+bpy\b)", text):
            return "blender-python"
        return "python"
    return ext.lstrip(".") or "unknown"


def _parse_cad_params(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    kind = _detect_cad_kind(path, text)
    rx = SCAD_PARAM_RE if kind == "openscad" else PY_PARAM_RE
    params = []
    for lineno, line in enumerate(text.splitlines(), 1):
        # Only top-level (unindented) assignments
        if not line or line[0].isspace():
            continue
        m = rx.match(line)
        if m:
            params.append({
                "name": m.group(1),
                "value": m.group(2).strip(),
                "comment": (m.group(3) or "").strip(),
                "line": lineno,
            })
    return kind, text, params


def _find_cad_python(pkg, start_dir):
    """Locate a Python interpreter that has `pkg` installed (checks current python + ancestor .venv)."""
    candidates = [sys.executable]
    cur = os.path.abspath(start_dir)
    for _ in range(4):
        for vname in (".venv", "venv"):
            py = os.path.join(cur, vname, "bin", "python")
            if os.path.exists(py):
                candidates.append(py)
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    for py in candidates:
        p = subprocess.run([py, "-c", f"import {pkg}"], capture_output=True)
        if p.returncode == 0:
            return py
    return None


def cmd_cad(args):
    if args.cad_cmd == "inspect":
        kind, _, params = _parse_cad_params(args.file)
        print(f"CAD INSPECT  {os.path.basename(args.file)}  ({kind})")
        if not params:
            print("  No top-level scalar parameters detected.")
        else:
            print(f"  Parameters ({len(params)}):")
            for p in params:
                c = f"  {p['comment']}" if p["comment"] else ""
                print(f"    L{p['line']:<4d} {p['name']} = {p['value']}{c}")
        engines = {
            "openscad": shutil.which("openscad") or ("/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD" if os.path.exists("/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD") else None),
            "blender": find_blender(),
            "build123d": _find_cad_python("build123d", os.path.dirname(os.path.abspath(args.file))),
            "cadquery": _find_cad_python("cadquery", os.path.dirname(os.path.abspath(args.file))),
        }
        avail = [k for k, v in engines.items() if v]
        print(f"  Engines available: {', '.join(avail) if avail else 'none'}")
        return 0

    if args.cad_cmd == "set":
        if os.path.abspath(args.src) == os.path.abspath(args.dst):
            sys.exit("refusing to overwrite the input CAD file; choose a different output path")
        updates = dict(kv.split("=", 1) for kv in args.params)
        kind, text, params = _parse_cad_params(args.src)
        rx = SCAD_PARAM_RE if kind == "openscad" else PY_PARAM_RE
        by_name = {p["name"]: p for p in params}
        missing = [k for k in updates if k not in by_name]
        if missing:
            sys.exit(f"parameter(s) not found in {args.src}: {', '.join(missing)}. Run `cad inspect` first.")

        out_lines = []
        changes = []
        for lineno, line in enumerate(text.splitlines(), 1):
            if line and not line[0].isspace():
                m = rx.match(line)
                if m and m.group(1) in updates:
                    name, old_val, comment = m.group(1), m.group(2).strip(), m.group(3) or ""
                    new_val = updates[name].strip()
                    semi = ";" if kind == "openscad" else ""
                    out_lines.append(f"{name} = {new_val}{semi}{comment}")
                    changes.append((lineno, name, old_val, new_val))
                    continue
            out_lines.append(line)

        with open(args.dst, "w", encoding="utf-8") as f:
            f.write("\n".join(out_lines) + "\n")

        print(f"CAD SET  {os.path.basename(args.src)} -> {os.path.basename(args.dst)}  ({kind})")
        for lineno, name, old_val, new_val in changes:
            print(f"  L{lineno}: {name}: {old_val} -> {new_val}")
        print(f"wrote {args.dst}")

        if args.export:
            export_path = os.path.abspath(args.export)
            if kind == "openscad":
                oscad = shutil.which("openscad") or "/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD"
                if not oscad or not os.path.exists(oscad):
                    sys.exit("OpenSCAD not found; install openscad to rebuild .scad files")
                p = subprocess.run([oscad, "-o", export_path, os.path.abspath(args.dst)], capture_output=True, text=True)
                if p.returncode != 0:
                    sys.exit(f"OpenSCAD rebuild failed:\n{p.stderr or p.stdout}")
            elif kind == "blender-python":
                blender = find_blender()
                if not blender:
                    sys.exit("Blender not found; install Blender to run Blender Python CAD scripts")
                env = os.environ.copy()
                env["PRINTMAX_EXPORT_PATH"] = export_path
                env["PRINTPROOF_EXPORT_PATH"] = export_path
                p = subprocess.run([blender, "--background", "--factory-startup", "--python", os.path.abspath(args.dst), "--", export_path],
                                   capture_output=True, text=True, env=env)
                if p.returncode != 0:
                    sys.exit(f"Blender CAD script failed:\n{p.stderr or p.stdout}")
            elif kind in ("build123d", "cadquery", "python"):
                py = _find_cad_python(kind, os.path.dirname(os.path.abspath(args.dst))) if kind != "python" else sys.executable
                if not py:
                    sys.exit(f"{kind} is not installed in this Python environment. Install it (e.g. `uv pip install {kind}`) or run with your CAD venv.")
                env = os.environ.copy()
                env["PRINTMAX_EXPORT_PATH"] = export_path
                env["PRINTPROOF_EXPORT_PATH"] = export_path
                p = subprocess.run([py, os.path.abspath(args.dst), export_path], capture_output=True, text=True, env=env)
                if p.returncode != 0:
                    sys.exit(f"CAD script rebuild failed:\n{p.stderr or p.stdout}")
            else:
                sys.exit(f"unsupported CAD file type for rebuild: {kind}")
            print(f"rebuilt {export_path}")
            jdir = _journal_dir(args)
            if jdir:
                summary = "; ".join(f"{n} {o} -> {v}" for _l, n, o, v in changes) or "rebuilt"
                journal_add(jdir, model=export_path, by=getattr(args, 'by', None), kind="cad", note=f"CAD parameters: {summary}",
                            cmd=_cmdline(), receipt=[f"L{l}: {n}: {o} -> {v}" for l, n, o, v in changes] + [f"rebuilt {export_path}"])

            if args.check:
                check_ns = argparse.Namespace(
                    file=export_path, nozzle=args.nozzle, overhang=args.overhang,
                    build_volume="256,256,256", slice=False, render=args.render, json=False,
                    journal=getattr(args, "journal", None), by=getattr(args, "by", None),
                )
                return cmd_check(check_ns)
        return 0
    return 1


# --- Edit journal and story viewer ---

STORY_TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "story_template.html")


def _cmdline():
    return " ".join([os.path.basename(sys.argv[0])] + [a if re.fullmatch(r"[\w./=:,%+-]+", a) else repr(a) for a in sys.argv[1:]])


def _journal_dir(args):
    d = getattr(args, "journal", None) or os.environ.get("PRINTMAX_JOURNAL")
    return os.path.abspath(os.path.expanduser(d)) if d else None


class _JournalLock:
    """Exclusive lock so subagents working in parallel never lose each other's steps."""
    def __init__(self, d):
        self.path = os.path.join(d, ".lock")
    def __enter__(self):
        import fcntl
        self.f = open(self.path, "w")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self
    def __exit__(self, *exc):
        import fcntl
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def _journal_read(d):
    p = os.path.join(d, "journal.json")
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return {"title": os.path.basename(d.rstrip("/")), "steps": []}


def journal_add(d, model=None, by=None, kind="note", note="", cmd=None, receipt=None, issues=None, quiet=False):
    """Append one step to the journal at d, snapshotting MODEL's mesh when given, then rebuild story.html."""
    import datetime
    os.makedirs(os.path.join(d, "steps"), exist_ok=True)
    with _JournalLock(d):
        j = _journal_read(d)
        n = len(j["steps"]) + 1
        step = {"n": n, "by": by or os.environ.get("PRINTMAX_AGENT") or "agent", "kind": kind, "note": note,
                "time": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
        if cmd:
            step["cmd"] = cmd
        if receipt:
            step["receipt"] = list(receipt)
        if issues is not None:
            step["issues"] = issues
        if model:
            prev = next((s for s in reversed(j["steps"]) if s.get("mesh")), None)
            out_json = os.path.join(d, "steps", f"{n:03d}.json")
            out_npz = os.path.join(d, "steps", f"{n:03d}.npz")
            extra = [os.path.abspath(model), out_json, out_npz]
            if prev:
                extra += ["--prev", os.path.join(d, prev["mesh"].replace(".json", ".npz"))]
            res, err = run_blender_mesh("snapshot", extra)
            step["model"] = os.path.abspath(model)
            if err:
                step["snapshot_error"] = err.splitlines()[-1][:300]
                print(f"journal: could not snapshot the mesh ({step['snapshot_error']})", file=sys.stderr)
            else:
                sm = res["summary"]
                step["mesh"] = f"steps/{n:03d}.json"
                step["stats"] = {"size_mm": sm["size_mm"], "volume_cm3": round(sm.get("volume_mm3", 0) / 1000, 1),
                                 "triangles": res["full_triangles"], "manifold": sm["manifold"],
                                 "max_change_mm": res["max_change_mm"], "decimated_for_view": res["decimated"]}
                if issues is None:
                    step["issues"] = res["issues"]
        j["steps"].append(step)
        tmp = os.path.join(d, "journal.json.tmp")
        with open(tmp, "w") as f:
            json.dump(j, f, indent=2)
        os.replace(tmp, os.path.join(d, "journal.json"))
        html = build_story(d, j)
    if not quiet:
        print(f"journal step {n} ({step['by']}, {kind}) -> {html}")
    return step


def _journal_after_edit(args, kind, actions, receipt):
    d = _journal_dir(args)
    if not d:
        return
    j = _journal_read(d)
    last = next((s for s in reversed(j["steps"]) if s.get("model")), None)
    if not last or last["model"] != os.path.abspath(args.src):
        journal_add(d, model=args.src, by=getattr(args, 'by', None), kind="start" if not last else "input",
                    note=f"Starting model {os.path.basename(args.src)}" if not last else f"Input to the next step: {os.path.basename(args.src)}",
                    quiet=True)
    journal_add(d, model=args.dst, by=getattr(args, 'by', None), kind=kind, note="; ".join(actions) if actions else kind,
                cmd=_cmdline(), receipt=receipt)


def build_story(d, j=None):
    """Write a self-contained story.html for the journal at d."""
    j = j or _journal_read(d)
    with open(STORY_TEMPLATE, encoding="utf-8") as f:
        tpl = f.read()
    blocks = []
    for st in j["steps"]:
        if st.get("mesh"):
            mp = os.path.join(d, st["mesh"])
            if os.path.exists(mp):
                with open(mp) as f:
                    blocks.append(f'<script type="application/json" id="mesh-{st["n"]}">{f.read()}</script>')
    safe = lambda t: t.replace("</", "<\\/")
    html = tpl.replace("<!--MESHES-->", "\n".join(blocks)).replace("/*JOURNAL*/null", safe(json.dumps(j)))
    out = os.path.join(d, "story.html")
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html)
    os.replace(tmp, out)
    return out


def cmd_snap(args):
    if args.model and not os.path.exists(args.model):
        sys.exit(f"no such model: {args.model}")
    journal_add(os.path.abspath(os.path.expanduser(args.journal_dir)), model=args.model, by=getattr(args, 'by', None),
                kind=args.kind or ("edit" if args.model else "note"), note=args.note or "", cmd=args.cmd)
    return 0


def cmd_story(args):
    d = os.path.abspath(os.path.expanduser(args.journal_dir))
    if not os.path.exists(os.path.join(d, "journal.json")):
        sys.exit(f"no journal at {d}")
    out = build_story(d)
    if not args.serve:
        print(out)
        if args.open:
            subprocess.run(["open", out])
        return 0
    import functools, http.server

    class Handler(http.server.SimpleHTTPRequestHandler):
        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()
        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), functools.partial(Handler, directory=d))
    url = f"http://127.0.0.1:{srv.server_address[1]}/story.html"
    print(f"live story at {url}  (new journal steps appear by themselves; Ctrl-C to stop)", flush=True)
    if args.open:
        subprocess.run(["open", url])
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("inspect", help="list printer, filaments, plates, objects and parts")
    s.add_argument("file")
    s.set_defaults(fn=cmd_inspect)
    s = sub.add_parser("set", help="set per-object or per-part settings by name, writing a new file")
    s.add_argument("src"), s.add_argument("dst")
    s.add_argument("--object", help="regex on the object name (default: every object)")
    s.add_argument("--part", help="regex on the part name (default: apply at object level)")
    s.add_argument("settings", nargs="+", metavar="key=value")
    _journal_opts(s)
    s.set_defaults(fn=cmd_set)
    s = sub.add_parser("receipt", help="show everything that differs between two projects")
    s.add_argument("before"), s.add_argument("after")
    s.add_argument("--allow", action="append", default=[], metavar="GLOB",
                   help="change path that was asked for, e.g. 'part/*/Roof*/fuzzy_skin*' or 'machine/*' (repeatable)")
    s.add_argument("--slice", action="store_true", help="slice both and compare time, filament and toolpaths")
    s.add_argument("--max", type=int, default=15, help="how many minor changes to list")
    s.set_defaults(fn=cmd_receipt)

    s = sub.add_parser("export-generic", help="strip Bambu printer/profile/plate metadata for a printer-independent 3MF")
    s.add_argument("src"), s.add_argument("dst")
    s.add_argument("--no-colors", action="store_true", help="do not write standard 3MF <basematerials> from filament colors")
    s.add_argument("--keep-paint", action="store_true", help="keep Bambu triangle paint_* attributes")
    s.add_argument("--flatten", action="store_true", help="flatten into a single Core-only 3D/3dmodel.model via Blender")
    s.set_defaults(fn=cmd_export_generic)

    s = sub.add_parser("check", help="audit mesh & printability errors (manifold, overhangs, thin walls, bed contact) and optionally render highlights")
    s.add_argument("file")
    s.add_argument("--nozzle", type=float, default=0.4, help="nozzle diameter in mm (default 0.4)")
    s.add_argument("--overhang", type=float, default=45.0, help="overhang angle threshold from vertical in degrees (default 45)")
    s.add_argument("--build-volume", default="256,256,256", help="printer build volume X,Y,Z in mm (default 256,256,256)")
    s.add_argument("--material", help="Known material for adhesion assessment")
    s.add_argument("--plate-type", help="Known plate for adhesion assessment")
    s.add_argument("--adhesion", choices=("good","unknown","poor"), default="unknown")
    s.add_argument("--slice", action="store_true", help="also run headless Bambu Studio slice and report slicer warnings")
    s.add_argument("--render", metavar="OUT.png", help="save 2x2 color-coded diagnostic highlight sheet")
    s.add_argument("--json", action="store_true", help="output raw JSON report")
    _journal_opts(s)
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("repair", help="fix mesh defects (holes, normals, floating Z, orientation, thin shells) via Blender")
    s.add_argument("src"), s.add_argument("dst")
    s.add_argument("--part", help="regex on part/object name to repair (default: all)")
    s.add_argument("--fix-all", action="store_true", help="clean duplicates/degenerates, fill holes, fix normals, drop to bed")
    s.add_argument("--fix-normals", action="store_true", help="recalculate outward-facing normals")
    s.add_argument("--fill-holes", action="store_true", help="fill open boundary holes")
    s.add_argument("--max-hole-sides", type=int, default=64, help="maximum boundary edges per hole to fill (default 64)")
    s.add_argument("--drop-to-bed", action="store_true", help="shift model so min Z = 0")
    s.add_argument("--auto-orient", action="store_true", help="choose orientation maximizing bed contact and minimizing overhangs")
    s.add_argument("--solidify", type=float, metavar="MM", help="thicken open/thin shells by MM")
    s.add_argument("--remesh", type=float, metavar="MM", help="voxel remesh at voxel size MM for guaranteed watertight manifold")
    s.add_argument("--nozzle", type=float, default=0.4)
    s.add_argument("--overhang", type=float, default=45.0)
    s.add_argument("--render", metavar="OUT.png", help="save post-repair diagnostic highlight PNG")
    _journal_opts(s)
    s.set_defaults(fn=cmd_repair)

    s = sub.add_parser("edit-mesh", help="CAD-style edits on .3mf/.stl/.obj (resize, clearance offset, flat base, cut, boolean holes/pockets/bosses)")
    s.add_argument("src"), s.add_argument("dst")
    s.add_argument("--part", help="regex on part/object name to edit (default: all)")
    s.add_argument("--scale", type=float, help="uniform scale factor")
    s.add_argument("--scale-xyz", metavar="SX,SY,SZ", help="per-axis scale factors")
    s.add_argument("--size-x", type=float, metavar="MM", help="target X size in mm (uniform if only one size flag given)")
    s.add_argument("--size-y", type=float, metavar="MM", help="target Y size in mm")
    s.add_argument("--size-z", type=float, metavar="MM", help="target Z size in mm")
    s.add_argument("--rotate-xyz", metavar="RX,RY,RZ", help="rotate in degrees around X,Y,Z")
    s.add_argument("--offset", type=float, metavar="MM", help="uniform surface offset (+/- mm) for clearance/fit")
    s.add_argument("--offset-xy", type=float, metavar="MM", help="XY-only surface offset (+/- mm) for hole/peg tolerance without changing height")
    s.add_argument("--flatten-bottom", type=float, metavar="MM", help="slice MM off the bottom and cap flat on the bed")
    s.add_argument("--cut-z", type=float, metavar="MM", help="plane cut at height Z in mm")
    s.add_argument("--keep", choices=("top", "bottom"), default="top", help="which half to keep with --cut-z")
    s.add_argument("--add-hole", action="append", default=[], metavar="X,Y,Z,DIA,DEPTH[,AXIS]", help="boolean-subtract cylinder hole (repeatable)")
    s.add_argument("--add-box-cut", action="append", default=[], metavar="X,Y,Z,W,D,H", help="boolean-subtract rectangular pocket (repeatable)")
    s.add_argument("--add-boss", action="append", default=[], metavar="X,Y,Z,DIA,HEIGHT[,AXIS]", help="boolean-union cylinder boss/peg (repeatable)")
    s.add_argument("--no-drop-to-bed", action="store_true", help="keep Z coordinates instead of dropping min Z to 0")
    s.add_argument("--nozzle", type=float, default=0.4)
    s.add_argument("--overhang", type=float, default=45.0)
    s.add_argument("--render", metavar="OUT.png", help="save post-edit diagnostic highlight PNG")
    _journal_opts(s)
    s.set_defaults(fn=cmd_edit_mesh)

    s = sub.add_parser("cad", help="inspect and edit parametric CAD source files (.scad, CadQuery/build123d/Blender .py)")
    csub = s.add_subparsers(dest="cad_cmd", required=True)
    ci = csub.add_parser("inspect", help="list top-level parameters and available CAD engines")
    ci.add_argument("file")
    cs = csub.add_parser("set", help="update parameters in a copy of a CAD file, optionally rebuild and check")
    cs.add_argument("src"), cs.add_argument("dst")
    cs.add_argument("params", nargs="+", metavar="name=value")
    cs.add_argument("--export", metavar="OUT.(stl|3mf)", help="rebuild model to this output mesh path")
    cs.add_argument("--check", action="store_true", help="run printedit check on the rebuilt mesh")
    cs.add_argument("--nozzle", type=float, default=0.4)
    cs.add_argument("--overhang", type=float, default=45.0)
    cs.add_argument("--render", metavar="OUT.png", help="diagnostic highlight PNG when --check is set")
    _journal_opts(cs)
    s.set_defaults(fn=cmd_cad)

    s = sub.add_parser("snap", help="record a step in an edit journal (any tool: Blender MCP, CadQuery, by hand) and rebuild its story viewer")
    s.add_argument("journal_dir", metavar="JOURNAL_DIR")
    s.add_argument("model", nargs="?", help="the model as it is after this step (.3mf/.stl/.obj/.ply); omit for a note-only step")
    s.add_argument("--by", help="who did this step, e.g. the subagent's name (default: $PRINTMAX_AGENT or 'agent')")
    s.add_argument("--note", help="one line saying what changed and why")
    s.add_argument("--kind", help="step kind label, e.g. design, review, edit (default: edit, or note without a model)")
    s.add_argument("--cmd", help="the command or tool call that made this change")
    s.set_defaults(fn=cmd_snap)

    s = sub.add_parser("story", help="rebuild the story.html viewer for an edit journal")
    s.add_argument("journal_dir", metavar="JOURNAL_DIR")
    s.add_argument("--open", action="store_true", help="open it in the default browser")
    s.add_argument("--serve", action="store_true", help="serve it on localhost so new steps appear live while agents work")
    s.add_argument("--port", type=int, default=8765, help="port for --serve (default 8765; 0 picks a free one)")
    s.set_defaults(fn=cmd_story)

    args = ap.parse_args()
    sys.exit(args.fn(args))


def _journal_opts(p):
    p.add_argument("--journal", metavar="DIR", help="record this step in an edit journal (default: $PRINTMAX_JOURNAL)")
    p.add_argument("--by", help="who ran this step, shown in the journal (default: $PRINTMAX_AGENT or 'agent')")


if __name__ == "__main__":
    main()
