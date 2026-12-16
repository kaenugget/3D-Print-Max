#!/usr/bin/env python3
"""guide.py: look up 3D printing know-how, and read filament and printer facts from the installed Bambu Studio.

Standard library only. The tables in ../data are plain CSV and can also be read directly.
Filament and printer numbers are read live from Bambu Studio's own presets, so they match the
version the user has installed. Set BAMBU_STUDIO_BIN if Bambu Studio is not at the default macOS path.
"""
import argparse, csv, glob, json, math, os, re, shlex, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")
BIN = os.environ.get("BAMBU_STUDIO_BIN", "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")
RES = os.path.join(os.path.dirname(os.path.dirname(BIN)), "Resources")
TABLES = ("purposes", "presets", "problems", "recipes", "design-rules", "materials", "plates", "calibration")
# The user's own presets live outside the skill folder, so copying a new version of the skill never overwrites them.
PERSONAL = os.path.join(os.environ.get("PRINTMAX_HOME") or os.environ.get("PRINTPROOF_HOME") or os.path.expanduser("~/.3d-print-max"), "presets.csv")
PRESET_COLS = ["preset", "also_called", "use_for", "settings", "apply_to", "notes", "source"]
# Option values Bambu Studio 2.8.2 accepts, read from the installed app. A preset must use one of these exactly.
ENUMS = {
    "fuzzy_skin": {"none", "external", "all", "allwalls", "disabled_fuzzy"},
    "fuzzy_skin_noise_type": {"classic", "perlin", "billow", "ridgedmulti", "voronoi"},
    "fuzzy_skin_mode": {"displacement", "extrusion"},
    "support_type": {"normal(auto)", "tree(auto)", "normal(manual)", "tree(manual)"},
    "support_style": {"default", "grid", "snug", "tree_slim", "tree_strong", "tree_hybrid"},
    "brim_type": {"auto_brim", "brim_ears", "outer_only", "inner_only", "outer_and_inner", "no_brim"},
    "seam_position": {"nearest", "aligned", "back", "random"},
    "wall_sequence": {"inner wall/outer wall", "outer wall/inner wall", "inner-outer-inner wall"},
    "filament_z_hop_types": {"Auto Lift", "Normal Lift", "Slope Lift", "Spiral Lift"},
}
PLATES = [("textured_plate_temp", "Textured PEI Plate"), ("hot_plate_temp", "Smooth PEI / High Temp Plate"),
          ("eng_plate_temp", "Engineering Plate"), ("supertack_plate_temp", "Cool Plate SuperTack"), ("cool_plate_temp", "Cool Plate")]
ALIASES = {"x1c": "x1 carbon", "a1m": "a1 mini", "a1mini": "a1 mini", "h2dp": "h2d pro"}
# Words that say nothing about the topic. Left in, they outweigh the one word that matters.
STOP = set("a an and are be can do does for has have how i in is it its me my of on or should so that the this to was "
           "what when which why will with you your make get keep getting look looks very".split())


# ---------- the tables ----------

def read_csv(path):
    try:
        with open(path, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def rows(table):
    out = read_csv(os.path.join(DATA, table + ".csv"))
    if table == "presets":
        mine = read_csv(PERSONAL)
        for r in mine:
            r["_where"] = "yours"
        out = mine + out  # the user's own presets come first
    return out


def settings_of(text):
    """'a=1; b=2' -> [('a', '1'), ('b', '2')]"""
    out = []
    for item in filter(None, (x.strip() for x in text.split(";"))):
        k, _, v = item.partition("=")
        out.append((k.strip(), v.strip()))
    return out


def known_keys():
    return {line.strip() for line in open(os.path.join(DATA, "setting-keys.txt")) if line.strip() and not line.startswith("#")}


def preset_problems(pairs, known):
    """Presets are applied as they stand, so every value must be exact: no ranges, no phrases."""
    out = []
    for k, v in pairs:
        if k not in known:
            out.append(f"unknown setting {k!r}")
        elif not v:
            out.append(f"{k} has no value")
        elif k in ENUMS and v not in ENUMS[k]:
            out.append(f"{k}={v} is not an option; use one of: {', '.join(sorted(ENUMS[k]))}")
        elif k not in ENUMS and not re.fullmatch(r"-?\d+(\.\d+)?%?", v):
            out.append(f"{k}={v} must be a plain number")
    return out


def stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[:-len(suf)]
    return w


def words(text):
    return [stem(w) for w in re.findall(r"[a-z0-9]+", str(text).lower())]


def search(query, tables, limit):
    """Rank rows by how well they match the query (BM25, with extra weight on a row's name)."""
    docs = [(t, r) for t in tables for r in rows(t)]
    toks = [words(" ".join(v or "" for v in r.values())) for _, r in docs]
    n, avg = len(docs), sum(map(len, toks)) / max(len(docs), 1)
    q = [w for w in words(query) if w not in STOP] or words(query)
    df = {w: sum(1 for t in toks if w in t) for w in set(q)}
    scored = []
    for (t, r), tk in zip(docs, toks):
        score = 0.0
        for w in q:
            f = tk.count(w)
            if f:
                score += math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5)) * f * 2.5 / (f + 1.5 * (0.25 + 0.75 * len(tk) / avg))
        name = words(" ".join(list(r.values())[:2]))  # the row's name and its other names
        if t == "purposes" and not ((set(q) & set(name)) - STOP - {"part", "print", "piece", "thing", "need"}):
            continue  # Incidental words in the advice cannot identify a purpose.
        if r.get("_where") == "yours" and score:
            score += 1  # the user's own preset wins a tie with a built-in one
        score += 3 * sum(1 for w in set(q) if w in name)
        if score:
            scored.append((score, t, r))
    return sorted(scored, key=lambda x: -x[0])[:limit]


def show_row(table, r):
    cols = [c for c in r if not c.startswith("_")]
    print(f"[{table}{', yours' if r.get('_where') == 'yours' else ''}] {r[cols[0]]}")
    for c in cols[1:]:
        if r[c]:
            print(f"  {c.replace('_', ' ')}: {r[c]}")
    if table == "presets":
        print(f"  apply with:  printedit.py set IN.3mf OUT.3mf [--object NAME] [--part NAME] {args_of(r)}")
    print()


def args_of(r):
    return " ".join(shlex.quote(f"{k}={v}") for k, v in settings_of(r["settings"]))


def cmd_search(args):
    tables = [args.table] if args.table else TABLES
    hits = search(" ".join(args.query), tables, args.limit)
    if not hits:
        print("nothing matched. `guide.py list` shows what the tables cover.")
        return 1
    for _, t, r in hits:
        show_row(t, r)
    return 0


BRIEF_QUESTIONS = """Purpose brief: settle these before designing, editing or slicing. Infer what you can from the request, the
files and the conversation; ask only what is left, at most two questions.
  1. What is it for, and what does it hold, carry or resist? (weight, direction, pulled or tapped)
  2. Should it be heavy, or just stable? Mass is a reason for bulk; looks are not.
  3. Where will it live? (heat, sun, water, food)
  4. What matters most: looks, strength, fit, speed or cost?
  5. If it will run unattended: the most time and grams you accept.
Then write one short brief: purpose, load, where it lives, the bulk decision and why, the settings, and the
expected time and grams. Reviewers and print-send check the print against it."""


def cmd_purpose(args):
    from plan import cautions_for
    cautions = cautions_for(" ".join(args.query or []))
    if cautions:
        print(*cautions, sep="\n")
        return 0
    hits = search(" ".join(args.query), ["purposes"], args.limit) if args.query else []
    for _, t, r in hits:
        show_row(t, r)
    print(BRIEF_QUESTIONS)
    return 0


def cmd_list(args):
    for t in ([args.table] if args.table else TABLES):
        rs = rows(t)
        print(f"{t} ({len(rs)}): " + "; ".join(r[list(r)[0]] for r in rs))
    return 0


def cmd_check(args):
    """Check the tables: every row complete, no repeated names, every setting name real."""
    known = known_keys()
    bad = 0
    paths = [(t, os.path.join(DATA, t + ".csv")) for t in TABLES]
    if os.path.exists(PERSONAL):
        paths.append(("presets", PERSONAL))
    for t, path in paths:
        with open(path, encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            header = next(reader)
            seen, i = set(), 1
            for i, row in enumerate(reader, 2):
                if len(row) != len(header):
                    print(f"{t}.csv line {i}: {len(row)} fields, expected {len(header)}"); bad += 1
                    continue
                if not row[0] or row[0] in seen:
                    print(f"{t}.csv line {i}: empty or repeated name {row[0]!r}"); bad += 1
                seen.add(row[0])
                if "settings" in header:
                    pairs = settings_of(row[header.index("settings")])
                    found = preset_problems(pairs, known) if t == "presets" else \
                        [f"unknown setting {k!r}" for k, _ in pairs if k not in known]
                    for p in found:
                        print(f"{os.path.basename(path)} line {i} ({row[0]}): {p}"); bad += 1
        print(f"{path if path == PERSONAL else t + '.csv'}: {i - 1} rows")
    print("all tables OK" if not bad else f"{bad} problem(s)")
    return 1 if bad else 0


# ---------- presets: named groups of exact settings ----------

def find_preset(name):
    rs = rows("presets")
    exact = [r for r in rs if r["preset"].lower() == name.lower()]
    if exact:
        return exact[0]
    hits = search(name, ["presets"], 1)
    return hits[0][2] if hits else None


def cmd_preset_list(args):
    rs = rows("presets")
    if not rs:
        print("no presets")
    for r in rs:
        print(f'{"yours " if r.get("_where") == "yours" else "guide "} {r["preset"]}: {r["use_for"]}')
    return 0


def cmd_preset_show(args):
    r = find_preset(" ".join(args.name))
    if not r:
        sys.exit("no preset matched; `guide.py preset list` shows them")
    show_row("presets", r)
    return 0


def cmd_preset_args(args):
    """Print the preset as key=value arguments for printedit.py set."""
    name = " ".join(args.name)
    r = find_preset(name)
    if not r:
        sys.exit("no preset matched; `guide.py preset list` shows them")
    if r["preset"].lower() != name.lower():
        print(f'using preset "{r["preset"]}"', file=sys.stderr)
    print(args_of(r))
    return 0


def write_presets(path, rs):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\n")
        w.writerow(PRESET_COLS)
        for r in rs:
            w.writerow([r.get(c, "") for c in PRESET_COLS])


def cmd_preset_add(args):
    pairs = []
    for kv in args.settings:
        if "=" not in kv:
            sys.exit(f"{kv!r} is not key=value")
        k, v = kv.split("=", 1)
        pairs.append((k.strip(), v.strip()))
    problems = preset_problems(pairs, known_keys())
    if problems:
        sys.exit("not saved:\n  " + "\n  ".join(problems))
    path = os.path.join(DATA, "presets.csv") if args.shared else PERSONAL
    rs = [r for r in read_csv(path) if r["preset"].lower() != args.name.lower()]
    replaced = len(read_csv(path)) != len(rs)
    rs.append({"preset": args.name, "also_called": args.also or "", "use_for": args.use_for or "",
               "settings": "; ".join(f"{k}={v}" for k, v in pairs), "apply_to": args.apply_to or "",
               "notes": args.note or "", "source": args.source or ""})
    write_presets(path, rs)
    print(f'{"replaced" if replaced else "saved"} preset "{args.name}" in {path}')
    return 0


def cmd_preset_remove(args):
    path = os.path.join(DATA, "presets.csv") if args.shared else PERSONAL
    rs = read_csv(path)
    keep = [r for r in rs if r["preset"].lower() != args.name.lower()]
    if len(keep) == len(rs):
        sys.exit(f'no preset called "{args.name}" in {path}')
    write_presets(path, keep)
    print(f'removed preset "{args.name}" from {path}')
    return 0


# ---------- live facts from Bambu Studio ----------

_cache = {}


def preset(cat, name):
    if (cat, name) not in _cache:
        try:
            _cache[(cat, name)] = json.load(open(os.path.join(RES, "profiles", "BBL", cat, name + ".json")))
        except (OSError, ValueError):
            _cache[(cat, name)] = {}
    return _cache[(cat, name)]


def flat(cat, name):
    """A preset with everything it inherits filled in."""
    chain, d = [], preset(cat, name)
    while d:
        chain.append(d)
        d = preset(cat, d["inherits"]) if d.get("inherits") else None
    out = {}
    for d in reversed(chain):
        out.update(d)
    return out


def first(v, default=None):
    v = v[0] if isinstance(v, list) and v else v
    return default if v in (None, "", "nil", []) else v


def need_studio():
    if not os.path.isdir(os.path.join(RES, "profiles", "BBL")):
        sys.exit(f"Bambu Studio's presets were not found under {RES}. Install Bambu Studio or set BAMBU_STUDIO_BIN. "
                 "The materials table still has typical values: guide.py search NAME --table materials")


def models():
    """{'bambu lab a1': ('Bambu Lab A1', 'N2S', capability flags)} from Bambu Studio's printer files."""
    out = {}
    for path in glob.glob(os.path.join(RES, "printers", "*.json")):
        try:
            d = json.load(open(path)).get("00.00.00.00", {})
        except (OSError, ValueError, AttributeError):
            continue
        if d.get("display_name"):
            out[d["display_name"].lower()] = (d["display_name"], d.get("model_id"), d.get("print", {}))
    return out


def my_printer():
    """The printer preset selected in the user's Bambu Studio, if it can be read."""
    try:
        text = open(os.path.expanduser("~/Library/Application Support/BambuStudio/BambuStudio.conf")).read()
        return json.loads(text[:text.rindex("}") + 1])["presets"]["machine"]
    except Exception:
        return None


def resolve_printer(name, nozzle):
    """Return (machine preset name, model display name, model id, flags) for 'A1', 'x1c', 'P1S' and so on."""
    ms = models()
    if not name:
        mine = my_printer() or ""
        hit = max((m for m in ms if mine.lower().startswith(m)), key=len, default=None)
        if not hit:
            return None, None, None, {}
        nz = re.search(r"(\d\.\d) nozzle", mine)
        nozzle = nozzle or (nz.group(1) if nz else "0.4")
    else:
        want = name.lower().replace("bambu lab", "").strip()
        want = ALIASES.get(want.replace(" ", ""), ALIASES.get(want, want))
        hit = "bambu lab " + want
        if hit not in ms:
            sys.exit(f'no printer called "{name}". Known: ' + ", ".join(sorted(v[0].replace("Bambu Lab ", "") for v in ms.values())))
    display, model_id, flags = ms[hit]
    return f"{display} {nozzle or '0.4'} nozzle", display, model_id, flags


def cmd_printer(args):
    need_studio()
    machine, display, model_id, flags = resolve_printer(args.name, args.nozzle)
    if not machine:
        sys.exit("say which printer, for example: guide.py printer A1")
    m = flat("machine", machine)
    if not m:
        sys.exit(f'Bambu Studio has no preset called "{machine}"')
    xs, ys = zip(*[tuple(float(n) for n in p.split("x")) for p in m.get("printable_area", ["0x0"])])
    level = {1: "on or off", 2: "Auto, on or off"}.get(flags.get("support_bed_leveling"), "not offered")
    flow = "Auto, on or off" if flags.get("support_auto_flow_calibration") else ("on or off" if flags.get("support_flow_calibration") else "not offered")
    print(machine)
    print(f"  build volume      {max(xs) - min(xs):g} x {max(ys) - min(ys):g} x {float(m.get('printable_height', 0)):g} mm")
    print(f"  nozzle            {first(m.get('nozzle_diameter'))} mm, {first(m.get('nozzle_type'), 'type not stated')}")
    print(f"  motion            {m.get('printer_structure', 'not stated')}")
    print(f"  layer height      {first(m.get('min_layer_height'))} to {first(m.get('max_layer_height'))} mm")
    print(f"  retraction        {first(m.get('retraction_length'))} mm, Z hop {first(m.get('z_hop'))} mm ({first(m.get('z_hop_types'))})")
    print(f"  at print start    bed leveling: {level}; flow dynamics calibration: {flow}")
    return 0


def warnings_for(f, base, model_id):
    """Bambu Studio's own rules about this filament (it shows these when the filament is selected)."""
    try:
        rules = json.load(open(os.path.join(RES, "printers", "filaments_blacklist.json"))).get("blacklist", [])
    except (OSError, ValueError):
        return []
    ftype, vendor, out = first(f.get("filament_type"), ""), first(f.get("filament_vendor"), ""), []
    for r in rules:
        if not any(k in r for k in ("type", "types", "type_suffix", "name", "name_suffix")) or "white_fila_ids" in r:
            continue
        if ("type" in r and r["type"] != ftype) or ("types" in r and ftype not in r["types"]) \
                or ("type_suffix" in r and not ftype.endswith(r["type_suffix"])) or ("vendor" in r and r["vendor"] != vendor) \
                or ("name" in r and r["name"] != base) or ("name_suffix" in r and not base.endswith(r["name_suffix"])) \
                or ("model_id" in r and model_id not in r["model_id"]):
            continue
        where = [{"ams": "in the AMS", "ext": "on the external spool"}.get(r.get("slot"))]
        where += [" or ".join(r["nozzle_flows"]) + " nozzle"] if r.get("nozzle_flows") else []
        where += ["automatic flow calibration"] if r.get("calib_mode") else []
        where = ", ".join(w for w in where if w)
        kind = "NOT ALLOWED" if r.get("action") == "prohibition" else "warning"
        line = f'{kind}{" (" + where + ")" if where else ""}: {r.get("description", "").replace("%s", base).strip()}'
        if line not in out:
            out.append(line)
    return out


def cmd_filament(args):
    need_studio()
    machine, display, model_id, _ = resolve_printer(args.printer, args.nozzle)
    q = words(" ".join(args.name))
    hits = []
    for path in glob.glob(os.path.join(RES, "profiles", "BBL", "filament", "*.json")):
        name = os.path.basename(path)[:-5]
        base = name.split(" @")[0]
        if "@base" in name or name.startswith("fdm_") or not all(w in words(base) for w in q):
            continue
        f = flat("filament", name)
        if f.get("instantiation") != "true" or (machine and machine not in f.get("compatible_printers", [])):
            continue
        hits.append((len(words(base)) - len(q), not base.startswith("Bambu"), name, f))
    if not hits:
        sys.exit(f'no filament preset matching "{" ".join(args.name)}"' + (f" for {machine}" if machine else "") +
                 ". Try a shorter name such as PETG, or `guide.py search NAME --table materials`.")
    hits.sort(key=lambda h: h[:3])
    _, _, name, f = hits[0]
    base = name.split(" @")[0]
    num = lambda k, d=None: first(f.get(k), d)
    print(f'{name}   ({num("filament_type")}, {num("filament_vendor")})' + (f"   for {machine}" if machine else ""))
    print(f'  nozzle        {num("nozzle_temperature")} C, first layer {num("nozzle_temperature_initial_layer")} C; '
          f'maker\'s range {num("nozzle_temperature_range_low")} to {num("nozzle_temperature_range_high")} C')
    ok = [f"{label} {num(k)} C" for k, label in PLATES if float(num(k, 0)) > 0]
    no = [label for k, label in PLATES if float(num(k, 0)) <= 0]
    print(f'  bed           {" | ".join(ok) or "no plate temperatures set"}')
    if no:
        print(f'                preset has no temperature for: {", ".join(no)} (Bambu does not recommend this pairing)')
    print(f'  max flow      {num("filament_max_volumetric_speed")} mm3/s')
    fan = f'{num("fan_min_speed")}%' if num("fan_min_speed") == num("fan_max_speed") else f'{num("fan_min_speed")} to {num("fan_max_speed")}%'
    print(f'  part fan      {fan}, {num("overhang_fan_speed")}% on overhangs, off for the first {num("close_fan_the_first_x_layers")} layer(s)')
    hrc = float(num("required_nozzle_HRC", 0))
    print(f'  nozzle type   {"hardened steel needed (abrasive filament)" if hrc > 20 else "any, stainless steel is fine"}')
    chamber = float(num("chamber_temperatures", 0))
    if chamber > 0:
        print(f"  chamber       wants a warm chamber, about {chamber:g} C: an enclosed printer")
    print(f'  softening     {num("temperature_vitrification")} C in the preset (a cautious figure that Bambu Studio uses for its open-the-door warning)')
    if num("filament_dev_ams_drying_temperature"):
        print(f'  drying        AMS drying {num("filament_dev_ams_drying_temperature")} C for {num("filament_dev_ams_drying_time")} h'
              + (f'; on the heatbed {float(num("filament_dev_chamber_drying_bed_temperature")):g} C for {float(num("filament_dev_chamber_drying_time")):g} h'
                 if num("filament_dev_chamber_drying_bed_temperature") else ""))
    print(f'  flow ratio    {num("filament_flow_ratio")}; density {num("filament_density")} g/cm3')
    for w in warnings_for(f, base, model_id):
        print(f"  Bambu says    {w}")
    if len(hits) > 1:
        print("  other matches: " + "; ".join(h[2] for h in hits[1:8]))
    family = search(f'{num("filament_type")} {base}', ["materials"], 1)
    if family:
        print()
        show_row("materials", family[0][2])
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="find the rows that best match some words")
    s.add_argument("query", nargs="+")
    s.add_argument("--table", choices=TABLES, help="look in one table only")
    s.add_argument("--limit", type=int, default=3)
    s.set_defaults(fn=cmd_search)
    s = sub.add_parser("purpose", help="what a part is for -> shape, walls, infill, material, and when solid is right; plus the brief questions")
    s.add_argument("query", nargs="*")
    s.add_argument("--limit", type=int, default=2)
    s.set_defaults(fn=cmd_purpose)
    s = sub.add_parser("list", help="list what each table covers")
    s.add_argument("table", nargs="?", choices=TABLES)
    s.set_defaults(fn=cmd_list)
    s = sub.add_parser("filament", help="temperatures, plates, drying and warnings for a filament, from Bambu Studio's presets")
    s.add_argument("name", nargs="+", help='for example: PETG HF, or "PLA Silk"')
    s.add_argument("--printer", help="A1, A1 mini, P1S, X1C, H2D ... (default: the printer selected in Bambu Studio)")
    s.add_argument("--nozzle", help="nozzle size in mm (default 0.4)")
    s.set_defaults(fn=cmd_filament)
    s = sub.add_parser("printer", help="build volume and start-of-print options for a printer, from Bambu Studio's presets")
    s.add_argument("name", nargs="?")
    s.add_argument("--nozzle")
    s.set_defaults(fn=cmd_printer)
    sub.add_parser("check", help="verify the tables (used when editing them)").set_defaults(fn=cmd_check)

    p = sub.add_parser("preset", help="named groups of exact settings: the guide's and the user's own")
    psub = p.add_subparsers(dest="action", required=True)
    psub.add_parser("list", help="list every preset, the user's first").set_defaults(fn=cmd_preset_list)
    s = psub.add_parser("show", help="show one preset")
    s.add_argument("name", nargs="+")
    s.set_defaults(fn=cmd_preset_show)
    s = psub.add_parser("args", help="print a preset as key=value arguments for printedit.py set")
    s.add_argument("name", nargs="+")
    s.set_defaults(fn=cmd_preset_args)
    s = psub.add_parser("add", help="save a preset (replaces one with the same name)")
    s.add_argument("name")
    s.add_argument("settings", nargs="+", metavar="key=value", help="exact Bambu Studio setting names and values")
    s.add_argument("--use-for", help="what it is for, in a few words")
    s.add_argument("--also", help="other names people might search for, separated by ;")
    s.add_argument("--apply-to", help="where to apply it: whole object, one part, never on mating faces ...")
    s.add_argument("--note")
    s.add_argument("--source", help="where the values came from")
    s.add_argument("--shared", action="store_true", help="save into the skill's own table instead of the user's file")
    s.set_defaults(fn=cmd_preset_add)
    s = psub.add_parser("remove", help="delete a preset")
    s.add_argument("name")
    s.add_argument("--shared", action="store_true")
    s.set_defaults(fn=cmd_preset_remove)
    args = ap.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
