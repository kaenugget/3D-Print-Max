"""Plan a filament print, from the first small trial to a repeat plate. Read-only."""

import argparse
import csv
import json
import math
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal, ROUND_CEILING
from pathlib import Path

# Each row is a possible failure, the smallest useful test, and an observable result.
TESTS = {
    "art": (
        r"coasters?|bookmarks?|logos?|lettering|inlays?|badges?|signs?|plaques?|colour layers?|color layers?|show through|see through",
        "Backing shows through or fine strokes vanish",
        "Slice the thinnest stroke over the actual backing. Try 0.24 mm of solid design colour rounded up to whole layers, then one and two extra layers. Keep the same face against the plate.",
        "Filament preview shows continuous strokes and the cooled swatch hides the backing in its intended light. For backlighting judge it lit.",
    ),
    "replacement": (
        r"replace(?:ment)?|spare|broken|reverse engineer(?:ing)?|repair|replica",
        "A worn original gives the wrong dimensions",
        "Measure the unworn mating part from a common datum. Print only the locating faces, fastener centres and stops first.",
        "The part seats without rocking, fasteners align and assembly tools can reach. Identify why the original failed before reuse.",
    ),
    "magnet": (
        r"magnets?|magnetic|neodymium",
        "A disc comes loose or sits proud",
        "Measure diameter and thickness. Mark polarity. For an adult-use exposed disc, trial upright press-fit pockets with printmax gauge. A snap lip needs its own flex sample. Keep loose magnets away from children.",
        "Check flush depth and retention through repeated mating without cracks. Confirm on the final wall before use.",
    ),
    "snap": (
        r"snaps?|snapfit|latches|latch|clips?|flexure|living hinges?|friction bumps?|flex tabs?",
        "A short test changes the spring force",
        "Print one complete arm with its real root, stops, neighbouring wall, layer direction and mating catch. Check that the bump survives slicing.",
        "Cycle it after cooling. It engages and releases as intended without whitening, cracks or permanent set.",
    ),
    "motion": (
        r"hinges?|print in place|gears?|slid(?:es?|ers?|ing)|bearings?|pivots?|articulated",
        "First-layer spread or support fuses a joint",
        "Slice a single mating pair in final orientation. Inspect the floor gap, bridges, seams and support removal path.",
        "After cooling, the joint travels through its full range without binding or unacceptable play.",
    ),
    "insert": (
        r"heat set|heatset|threaded inserts?|brass inserts?|screw bosses?",
        "A boss splits or an insert bottoms out",
        "Use the insert series drawing and actual installation method. Trial one complete boss with the final surrounding wall, pilot and depth.",
        "Insert sits square without bulging. The specified screw engages without bottoming and the boss stays intact during intended assembly.",
    ),
    "fit": (
        r"press fit|fit|fits|tolerances?|clearances?|bores?|dowels?|bushings?|sleeves?|pegs?|shafts?|holes?|pockets?|pins?|threads?",
        "Nominal size differs from the cooled interface",
        "Trial a ladder of clearances in final material and orientation. Use printmax gauge for vertical round holes. For threads or flexible sleeves copy the actual interface.",
        "Measure and test against the real mate after cooling. Record diametral versus per-side clearance and repeat on the finished part.",
    ),
    "heat": (
        r"hot|heat(?! set)|outdoors?|garden|sun(?:light)?|uv|dashboard|car|weather|greenhouse",
        "The part softens, creeps or degrades",
        "Identify peak service temperature, sunlight and sustained load. Check this exact filament's data and printer compatibility before making a representative sample.",
        "Check shape and fit over the expected exposure. An initial fit leaves long-term durability unknown.",
    ),
    "load": (
        r"brackets?|mounts?|hooks?|loaded|load bearing|shelf|shelves|clamps?|hangers?",
        "The root cracks along layers or slowly sags",
        "Establish force direction, lever length, duration and what happens if it falls. For low-consequence use, trial the full root, fasteners and ribs in final orientation.",
        "Inspect the real attachment and deflection over time. Use rated hardware and qualified review where failure can injure.",
    ),
    "water": (
        r"leak(?:s|proof)?|water ?tight|waterproof|vases?|planters?|aquarium|reservoirs?|flower pots?",
        "Seepage at the wall or base",
        "Decide on drainage versus a liner. For an unpressurised decorative vessel inspect continuous walls and the floor seam, then test in a catch tray away from electronics.",
        "The outside and tray stay dry for the intended duration. Recheck each finished vessel.",
    ),
    "case": (
        r"cases?|enclosures?|housings?|project box|electronics|connectors?|pcb|lids?",
        "A connector fits but cannot be inserted",
        "Test a wall section with actual bosses, ports, mating lid and cable path. Include plug body, bend room and tool access.",
        "Dry-fit unpowered. All plugs insert, the lid closes and service access remains. Thermal and electrical suitability need separate checks.",
    ),
    "split": (
        r"split|large format|oversize[d]?|multipart|multiple pieces|larger than|alignment keys?|tiles?|cosplay",
        "Sections drift out of alignment",
        "Print opposite sides of one seam with asymmetric keys and the real glue gap. Mark a common datum across sections.",
        "Dry-assemble in order. Check cumulative length, flushness and clamping access before bonding.",
    ),
    "jig": (
        r"jigs?|fixtures?|templates?|drill guides?",
        "A fixture repeats the wrong offset",
        "Reference the workpiece datum, include clamp access and test on scrap. Check wear points.",
        "Remove and reseat several times. Independently measure the result against the required tolerance.",
    ),
    "flex": (
        r"tpu|tpe|flexible|bumpers?|gaskets?|soft feet|straps?",
        "A flexible part is too stiff or takes a set",
        "Check feed-path compatibility for the exact spool. Compare short sections with different wall counts while holding shape and material constant.",
        "The selected section compresses as intended and recovers after repeated use. Repeat at full size.",
    ),
    "flat": (
        r"warping|large flat|wide base|trays?|gridfinity|organizers?|organisers?",
        "A small sample hides corner lift",
        "Preview the full bed footprint, first-layer paths and brim space. Check the first full-size part before duplicating it.",
        "After release and cooling all corners lie flat on a reference surface and the intended stack or lid still fits.",
    ),
    "finish": (
        r"sand|sanding|paint(?:ing|ed)?|prim(?:e|er|ing)|bond(?:ing)?|glue|gluing|polish(?:ing)?|finishing|clear coat|surface finish",
        "A finish changes fit or damages the surface",
        "Print a witness strip with the same filament and texture. Mask threads, press fits and moving surfaces. Try one preparation and finish sequence following the product label and safety data sheet.",
        "After full cure, check adhesion, colour, edge detail and mating clearance. Trial a separate joint with the same bond area before assembly.",
    ),
    "batch": (
        r"batch|copies|production|wedding|orders?|favou?rs?|bulk|print farm|by object|sequential",
        "A small miss repeats across a whole run",
        "Approve one cooled sample, then one representative filled plate. Check centre and edge pieces. Verify head and gantry clearance before printing by object.",
        "Count usable parts, record waste, plate time and each spool's consumption. Re-slice partial plates and allow for changeovers and failures.",
    ),
}
CAUTIONS = [
    (
        r"overhead|over (?:people|a crib|a bed)|above people|above (?:a |the )?bed|ceiling|lifting|climbing|life support|safety critical|structural|load bearing|brakes?|protective helmets?|ppe|medical|prosthetic|body weight|mains|high voltage|(?:110|120|220|230|240) ?v|pressuri[sz]ed|pressure (?:tank|vessel|pipe)|compressed air",
        "Use rated components and qualified review for injury, pressure or electrical hazards. Limit this plan to nonfunctional mock-ups.",
    ),
    (
        r"food|drinks?|cookie cutters?|cups?|mugs?|lunch ?box|utensils?|dishwasher|water bottles?|cutlery|pet bowls?",
        "Direct food contact needs a suitable validated process, including cleaning. Prefer a rated liner or a separate decorative exterior.",
    ),
    (
        r"child(?:ren)?|toddlers?|bab(?:y|ies)|infants?|kids?|toys?|nursery|teethers?",
        "Consider detached pieces, breakage and ingestion. Avoid small magnets in child-accessible objects. A fit test cannot establish child safety.",
    ),
]


def match(pattern, text):
    return re.search(r"\b(?:" + pattern + r")\b", text)


def cautions_for(text):
    text = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return [message for pat, message in CAUTIONS if match(pat, text)]


def plan(a):
    text = re.sub(r"[^a-z0-9]+", " ", " ".join(a.job).lower()).strip()
    if not text and not a.focus:
        raise ValueError("Describe the intended use or select --focus")
    if match(r"resin|sla|sls|msla|dental resin", text):
        raise ValueError("This planner covers filament extrusion only")
    focus = set(a.focus)
    if (a.quantity or 0) > 1 or (a.per_plate or 0) > 1:
        focus.add("batch")
    selected = {key for key, (pat, *_) in TESTS.items() if key in focus or match(pat, text)}
    if "fit" not in focus and selected & {"snap", "magnet", "insert"}:
        selected.discard("fit")
    cautions = cautions_for(text)
    out = dict(
        scope="FDM planning only. Check missing risks before use.", cautions=cautions, tests=[], questions=[]
    )
    if cautions:
        if a.slice:
            out["budget"] = dict(status="unassessed", reasons=["Resolve the use constraints first."])
        out["questions"].append(
            "Who could be exposed if this fails, and can the functional part be replaced with a rated component?"
        )
        return out
    for key, (_, risk, trial, passes) in TESTS.items():
        if key in selected:
            item = dict(focus=key, risk=risk, trial=trial, check=passes)
            tools = {
                "art": "calibrate colour",
                "magnet": "calibrate fit",
                "snap": "calibrate snap",
                "motion": "assemble hinge",
                "insert": "assemble insert",
                "split": "assemble split",
                "replacement": "trace",
                "batch": "shop quote",
                "fit": "calibrate thread" if match(r"threads?|threaded", text) else "calibrate fit",
            }
            if key in tools and (key != "motion" or match(r"hinges?", text)):
                item["tool_help"] = "printmax " + tools[key] + " --help"
            out["tests"].append(item)
    if not selected or selected == {"batch"}:
        out["questions"].append(
            "What has to fit, move, hold or look right, and what would count as a failure?"
        )
    if "art" in selected and a.layer_height is not None:
        step = a.layer_height
        n = int((Decimal("0.24") / step).to_integral_value(rounding=ROUND_CEILING))
        out["swatches"] = [dict(layers=i, mm=float(step * i)) for i in range(n, n + 3)]
    if a.slice:
        out["budget"] = budget(a)
    elif "batch" in selected:
        out["questions"].append(
            "How many pieces fit on one representative sliced plate, and what spare stock is available?"
        )
    return out


def budget(a):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "print-send/scripts"))
    import slices

    if a.plate != 1 and not zipfile.is_zipfile(a.slice):
        raise ValueError("--plate selects a plate inside a sliced archive only")
    doc = slices.inspect(a.slice, a.plate, budget=True)
    errors = list(doc["errors"])
    for key in ("grams", "seconds", "layers"):
        if not doc[key] or not math.isfinite(doc[key]) or doc[key] <= 0:
            errors.append("missing or invalid " + key)
    if errors:
        return dict(status="unassessed", reasons=errors)
    if a.quantity is None:
        plates, extra = 1, None
    else:
        plates = (a.quantity + a.per_plate - 1) // a.per_plate
        extra = plates * a.per_plate - a.quantity
    grams = Decimal(str(doc["grams"])) * plates
    seconds = doc["seconds"] * plates
    warnings = []
    if extra:
        warnings.append(
            f"{extra} extra pieces on complete plates. Re-slice a partial last plate for a precise estimate."
        )
    by_filament = []
    weights = doc["filament_grams"]
    colours = doc["settings"].get("filament_colour", [])
    indices = {int(k) for k in doc["targets"]}
    if len(weights) > 1 or len(indices) > 1:
        warnings.append(
            "Multiple tools. Check each spool separately. Total grams cannot establish colour availability."
        )
    # A partial list may omit unused project filaments. Never guess the mapping.
    if indices != {idx for idx, w in enumerate(weights) if w > 0} or len(colours) != len(weights):
        warnings.append(
            "Filament mapping unassessed. Check each colour in the slicer before allocating stock."
        )
    else:
        for idx in sorted(indices):
            required = Decimal(str(weights[idx])) * plates
            colour = colours[idx]
            if not re.fullmatch(r"#[0-9a-fA-F]{6,8}", colour):
                colour = "unknown"
            by_filament.append(dict(filament=idx + 1, colour=colour, grams=float(required)))
            if idx + 1 in a.stock and a.stock[idx + 1] < required:
                warnings.append(f"Project filament {idx + 1} short by {required - a.stock[idx + 1]:g} g.")
    if set(a.stock) - {v["filament"] for v in by_filament}:
        warnings.append("Some supplied filament numbers could not be matched. Verify the stock list.")
    if a.available_g is not None and grams > a.available_g:
        warnings.append(f"Short by {grams - a.available_g:g} g before waste or retries.")
    if a.hours is not None and seconds > a.hours * 3600:
        warnings.append("Slicer time alone exceeds the time available.")
    return dict(
        status="estimate",
        basis="Repeat identical full plates. Excludes retries, handling and cooldown allowances.",
        plate=a.plate,
        gcode_sha256=doc["sha256"],
        quantity=a.quantity,
        per_plate=a.per_plate,
        plates=plates,
        extra=extra,
        grams=float(grams),
        seconds=seconds,
        by_filament=by_filament,
        warnings=warnings,
    )


def show(report):
    print(report["scope"])
    for note in report["cautions"]:
        print("Review required —", note)
    for test in report["tests"]:
        print(f"\n[{test['focus']}] {test['risk']}")
        print("  Try —", test["trial"])
        print("  Check —", test["check"])
        if "tool_help" in test:
            print("  Tool —", test["tool_help"])
        if test["focus"] == "art" and "swatches" in report:
            print(
                "  Uniform layers —",
                ", ".join(f"{s['layers']} layers ({s['mm']:g} mm)" for s in report["swatches"]),
            )
            print("  At first or variable layers sum the actual assigned heights in Preview instead.")
    b = report.get("budget")
    if b and b["status"] == "estimate":
        hours, rest = divmod(b["seconds"], 3600)
        print(f"\n{b['plates']} full plate(s) · {b['grams']:g} g · {hours}h {rest // 60}m {rest % 60}s")
        print(b["basis"])
        for f in b["by_filament"]:
            print(f"  Project filament {f['filament']} {f['colour']} · {f['grams']:g} g")
        for w in b["warnings"]:
            print("Check —", w)
    elif b:
        print("Budget unassessed —", ", ".join(b["reasons"]))
    for question in report["questions"]:
        print(question)


def number(value):
    if not re.fullmatch(r"\d{0,9}(?:\.\d{1,6})?", value) or not value or Decimal(value) <= 0:
        raise argparse.ArgumentTypeError("Use a positive decimal")
    return Decimal(value)


def count(value):
    value = int(value)
    if not 1 <= value <= 10000000:
        raise argparse.ArgumentTypeError("Use an integer from 1 to 10000000")
    return value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job", nargs="*")
    p.add_argument("--list", action="store_true", help="List available checks")
    p.add_argument(
        "--focus", action="append", choices=TESTS, default=[], help="Add a check. Repeat as needed."
    )
    p.add_argument("--layer-height", type=number, help="Uniform artwork layers only, in mm")
    p.add_argument("--slice", type=Path, help="Representative Bambu sliced 3MF or G-code")
    p.add_argument("--plate", type=count, default=1)
    p.add_argument("--quantity", type=count, help="Total pieces required")
    p.add_argument("--per-plate", type=count, help="Actual pieces in the supplied plate")
    p.add_argument("--available-g", type=number, help="Net grams available, excluding spool weight")
    p.add_argument(
        "--stock",
        action="append",
        default=[],
        metavar="N=GRAMS",
        help="Net grams for project filament N (1-based, separate from AMS slot). Repeat for each spool.",
    )
    p.add_argument("--hours", type=number)
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    if a.list:
        print(json.dumps(list(TESTS)) if a.json else "\n".join(f"{k:12} {v[1]}" for k, v in TESTS.items()))
        return
    available = {}
    for pair in a.stock:
        try:
            key, grams = pair.split("=")
            key = count(key)
            if key in available:
                p.error("Duplicate stock number")
            available[key] = Decimal(0) if grams == "0" else number(grams)
        except (ValueError, argparse.ArgumentTypeError):
            p.error("Use --stock 1=120 for 120 net grams of project filament 1")
    a.stock = available
    if a.layer_height and not Decimal("0.001") <= a.layer_height <= 5:
        p.error("Provide layer height in mm (0.001 to 5)")
    if (a.quantity is None) != (a.per_plate is None) or (
        not a.slice and any([a.quantity, a.available_g, a.hours, a.plate != 1, a.stock])
    ):
        p.error(
            "For a run supply --slice, --quantity and --per-plate together. Stock and time limits require --slice."
        )
    try:
        report = plan(a)
    except (
        ValueError,
        KeyError,
        IndexError,
        OSError,
        OverflowError,
        zipfile.BadZipFile,
        ET.ParseError,
        csv.Error,
        RuntimeError,
    ) as exc:
        p.error(str(exc))
    if a.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        show(report)
    if report.get("budget", {}).get("status") == "unassessed":
        sys.exit(1)


if __name__ == "__main__":
    main()
