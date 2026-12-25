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

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "print-send/scripts"))
import owner

IN_PLACE = (r"print(?:ed)? ?in ?place|pip|in place (?:hinges?|joints?|bearings?)|"
            r"captive (?:hinges?|pivots?|sliders?|carriages?|bearings?)|articulated|flexi")


def in_place(text):
    return bool(match(IN_PLACE, re.sub(r"[^a-z0-9]+", " ", text.lower())))


# Each row is a possible failure, the smallest useful test, and an observable result.
TESTS = {
    "art": (
        r"flowers?|petals?|motifs?|emblems?|graphics?|monograms?|illustrations?|artwork|decals?|text layers?|coasters?|bookmarks?|logos?|lettering|inlays?|badges?|signs?|plaques?|colour layers?|color layers?|show through|see through",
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
        r"snaps?|snapfit|clicks? (?:shut|closed|into place)|latches|latch|clips?|flexure|living hinges?|friction bumps?|flex tabs?|push ?buttons?|button release|side release",
        "A short test changes the spring force",
        "Print one complete arm with its real root, stops, neighbouring wall, layer direction and mating catch. Check that the bump survives slicing.",
        "Cycle it after cooling. It engages and releases as intended without whitening, cracks or permanent set.",
    ),
    "motion": (
        IN_PLACE + r"|hinges?|gears?|ratchets?|ratcheting|pawls?|sliding locks?|slid(?:es?|ers?|ing)|bearings?|pivots?",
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
        r"o ?rings?|gaskets?|leak(?:s|ing|proof)?|water ?tight|water ?proof(?:ing)?|vases?|planters?|aquarium|reservoirs?|flower pots?",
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
        r"fuzzy skin|scarf seams?|sand|sanding|paint(?:ing|ed)?|prim(?:e|er|ing)|bond(?:ing)?|glue|gluing|polish(?:ing)?|finishing|clear coat|surface finish",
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
# Explain the mechanism behind each suggested experiment, independently of
# any evidence from an actual slice or from the owner's notebook.
WHY = {
    "art": "A preview can show the right colour while the layer underneath still shows through. Check both the chosen spool and how much solid colour covers the backing.",
    "replacement": "Wear changes the dimensions you are copying. The matching part usually tells you more about the original fit.",
    "magnet": "A pocket drawn exactly the size of a magnet can print too tight. If the disc sticks up, the next layer can hit it.",
    "snap": "A short strip bends differently from the complete clip. Keeping the root and arm length makes the test useful.",
    "motion": "The first layer spreads as it meets the bed. That can join two parts that look separate in the model.",
    "insert": "The insert pushes plastic aside as it goes in. A thin surrounding wall has little room to absorb that displacement.",
    "fit": "Clearance on both sides adds up. A hole 0.4 mm wider than a centred shaft leaves 0.2 mm on each side before printing.",
    "heat": "A part can hold its shape during assembly and slowly bend under load in a warm place.",
    "load": "A longer lever puts more bending force at the attachment. Where the layers meet can become the weak point.",
    "water": "Water can follow tiny gaps between adjacent lines, even when the outside looks smooth.",
    "case": "A plug needs room for its housing and the cable behind it as you push it into the opening.",
    "split": "A small alignment error at each joint can leave a large mismatch at the last seam.",
    "jig": "A misplaced reference edge transfers the same error to every piece you make.",
    "flex": "The outer walls bend too. Changing only the infill can leave a small part surprisingly stiff.",
    "flat": "A large flat part pulls on its corners as it cools. A tiny swatch can hide that problem.",
    "finish": "Paint adds thickness and sanding removes it. Either can change how two parts slide together.",
    "batch": "A mistake in the first copy costs a lot less to fix before you repeat the plate.",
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
    text = re.sub(r"\bbaby (pink|blue)\b", r"\1", text)
    return [message for pat, message in CAUTIONS if match(pat, text)]


def classify(text):
    text = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return {key for key, (pat, *_) in TESTS.items() if match(pat, text)}


# Suggest the smallest relevant experiment before asking for technical vocabulary.
# These prompts never override explicit dimensions, slice holds or safety screening.
KIT_PROMPTS = (
    (
        "in-place-hinge",
        r"print(?:ed)? in place (?:pivot|joint|hinge)s?|captive (?:pivot|hinge)s?|hinge (?:without|with no) (?:a )?pin|hinges? (?:printed )?in place",
        "Keep the two shells aligned. Check both flares, bed spread and seam. Swing 15° each way after cooling.",
    ),
    (
        "captive-slider",
        r"captive (?:slide|slider|carriage)s?|print(?:ed)? in place (?:slide|slider|carriage)s?|sliders? (?:printed )?in place|sliding (?:carriage|track)s?",
        "Keep the roof clear of supports and inspect the gap below it. Check travel in both directions.",
    ),
    (
        "button-release",
        r"push ?buttons?|press (?:a |the )?button|button (?:release|latch)|side release|push to (?:open|release)",
        "Print the whole spring arm flat. Check access through the window and return after five presses.",
    ),
    (
        "sliding-lock",
        r"slid(?:e|ing) (?:bolt|lock|latch)s?|barrel bolts?|slid(?:e|es) (?:to )?lock",
        "Align the two holes and test both full engagement and withdrawal.",
    ),
    (
        "ratchet",
        r"ratchets?|ratcheting|pawls?|one way (?:click|wheel|gear)s?",
        "Turn by hand to compare ramp and stop. Inspect the flexible arm for permanent bend.",
    ),
    (
        "gears",
        r"(?:spur )?gears?|gearbox(?:es)?|cogwheels?",
        "Try four turns of the small wheel. Look for three reverse turns of the other and check play.",
    ),
    (
        "adjustable-hinge",
        r"(?:adjustable|index(?:ed|ing)?|multi angle|locking) hinges?|hinge (?:that )?(?:locks|stops)|adjustable (?:arm|stand)s?",
        "Try the pin at 0°, 30°, 60° and 90°. Remove it before rotating.",
    ),
    (
        "gasket",
        r"gaskets?|o ?rings?|face seals?|water ?(?:proof|tight) (?:lid|box|case)s?",
        "Measure the groove and actual ring. Compare a few drops with and without the seal in a tray. No pressure or waterproof rating.",
    ),
    (
        "leak-cup",
        r"leak(?:s|ing|proof)?|water ?(?:proof(?:ing)?|tight)|planters?|flower pots?|seepage",
        "Test a shallow fill on dry tissue away from electronics. Inspect the base and wall before changing the lid.",
    ),
    (
        "linework",
        r"(?:thin|tiny|fine|small|missing|narrow|thicker|thick enough|raised|engraved) "
        r"(?:lines?|text|letters?|strokes?|details?|type|print|grooves?)|line (?:widths?|thickness)|"
        r"lettering|engraving|logos?|(?:lines?|strokes?|text|letters?) (?:are |is )?"
        r"(?:too thin|vanish|disappear|missing|thick enough)",
        "Check that the narrowest strokes and gaps survive slicing. Compare Classic and Arachne, then test the actual lettering at size.",
    ),
    (
        "support-channel",
        r"trapped supports?|supports? (?:are |get |is )?(?:stuck|trapped|inside|in a (?:hole|pocket|recess))|(?:channels?|cavit(?:y|ies)|recess(?:es|ed)?|inside|pockets?) (?:with )?supports?",
        "Look for an exit path from the recess. Rotate it first, then test removal and sag after cooling.",
    ),
    (
        "support",
        r"supports?|supported (?:roof|ledge)|interface gaps?|top z (?:gap|distance)",
        "Try turning the overhang first. If it still needs supports, vary only the top gap. Compare release effort, scars and sag.",
    ),
    (
        "contour",
        r"layer lines?|layer steps?|stair ?stepping|staircase|visible layers?|shallow slopes?|smooth(?:er)? curves?|variable layer height",
        "For steps on slopes, compare a finer layer height on the same curve. For irregular bands on straight walls, check flow and motion first.",
    ),
    (
        "seam",
        r"seams?|vertical (?:joins?|lines?|scars?|zits?)",
        "Compare seam placement and a scarf seam on a round wall. Check the cooled join for ridges and gaps.",
    ),
    (
        "dimensions",
        r"dimensions?|dimensional (?:accuracy|calibration)|elephant(?: s|s)? foot|first layer spread|calibration cubes?|undersized|oversized|too (?:big|small) at the (?:base|bottom)",
        "Measure the cooled outside and opening halfway up. Compare the bottom before compensating the whole model.",
    ),
    (
        "keyhole",
        r"key ?holes?|screw head slots?|hang on a screw",
        "Check that the head enters and the narrower slot retains it. The sample has no load rating.",
    ),
    (
        "turn-button",
        r"quarter turn|twist (?:locks?|latches?)|turn buttons?|rotating (?:tabs?|latches?)",
        "Check the crossbar clears the far face and has room to turn behind the panel. This sample has no detent.",
    ),
    (
        "nut-trap",
        r"(?:hex|captured|captive|trapped) nuts?|nut (?:traps?|pockets?|seats?)",
        "Measure the nut across flats and in height, then check for spinning and screw access.",
    ),
    (
        "cable-clip",
        r"(?:wire|cord|cable) (?:clips?|holders?)|clip (?:a )?(?:cable|wire|cord)",
        "Try the rigid test rod first. Inspect the mouth for cracking and the cable jacket for marks.",
    ),
    (
        "snap",
        r"clicks? (?:shut|closed|into place)|snap ?fits?|snap latches?|latch(?:es)?",
        "Compare catches with the full spring arm, then repeat at the actual wall.",
    ),
    (
        "slide",
        r"slides? (?:on|into)|sliding (?:door|lid|cover|rail|joint)s?|dovetails?",
        "Check the entire insertion path and play after cooling.",
    ),
    (
        "hinge",
        r"hinges?|doors? (?:that )?swings?",
        "Try both leaves and the pin. Check what keeps the pin in place.",
    ),
    (
        "verified-colour",
        r"show(?:ing|s)? (?:through|thru)|see (?:through|thru)|opacity|logos?|colour layers?|color layers?",
        "Verify the spool first. Compare solid colour depth on the actual backing under the intended light.",
    ),
    (
        "first-layer",
        r"first layers?|new (?:roll|spool|filament)|bed adhesion|calibrat(?:e|ion)(?: my| a| the)?(?: printer| filament)?$",
        "Check first-layer contact. For a new spool, confirm the profile and condition, then calibrate flow dynamics and flow rate in the slicer before judging fine details.",
    ),
    (
        "flow-tile",
        r"flow (?:rate|ratio)|surface gaps?|rough top|top surface",
        "Use a plain top with ironing off. Use the slicer calibration routine for a numeric adjustment.",
    ),
    (
        "texture",
        r"fuzzy skin|textured (?:wall|grip)",
        "Compare plain and textured faces. Keep sliding surfaces and text smooth.",
    ),
    (
        "stringing",
        r"stringing|cobwebs?|wisps?|hairy prints?",
        "Check moisture and the spool profile before changing retraction. Compare the strands between posts.",
    ),
    (
        "bridge",
        r"bridg(?:e|es|ing)|unsupported gaps?|span a gap",
        "Inspect the undersides across a range of spans before adding supports.",
    ),
    (
        "overhang",
        r"overhangs?|unsupported slopes?",
        "Find which slope starts curling or sagging on this roll.",
    ),
    (
        "flex",
        r"bends? (?:and|then) returns?|spring back|flexible (?:strip|part)|recovery strip",
        "Compare the cooled strips at the same bend radius. Keep the real part's orientation.",
    ),
    (
        "swatch",
        r"translucen(?:t|cy)|lamp ?shades?|light (?:to )?(?:pass|shine) through",
        "Check light transmission at several thicknesses with the intended light source.",
    ),
    (
        "corner",
        r"bulging corners?|pressure advance|flow dynamics",
        "Look for changes at corners. Use the slicer calibration routine for a measured setting.",
    ),
    (
        "hooks",
        r"j hooks?|open hooks?|loose cables?|cable hooks?",
        "Try the open channels for loose cable routing. No load rating.",
    ),
    (
        "screw",
        r"screw (?:holes?|clearance|access)|bolt holes?",
        "Check head clearance and screwdriver access as well as shaft size.",
    ),
    (
        "insert",
        r"heat set|threaded inserts?|metal inserts?",
        "Compare the insert maker's seat drawing with the surrounding wall and pocket depth.",
    ),
    (
        "thread",
        r"printed (?:screws?|threads?|nuts?)|threaded (?:caps?|bolts?)",
        "Compare play and binding. The custom printed pair cannot validate standard threads.",
    ),
    (
        "fit",
        r"magnets?|magnetic|press fit|friction fit|dowel holes?|pin holes?",
        "Measure your part first. Test around its actual diameter and check retention after cooling.",
    ),
    (
        "split",
        r"split (?:model|part|joint)|alignment pins?|dowel joints?|halves (?:that )?line up",
        "Dry-fit both pins together and inspect edge alignment before bonding.",
    ),
    (
        "ironing",
        r"ironing|smooth (?:flat )?top",
        "Compare ironing off and on. Check the rim as well as the flat face.",
    ),
)


def suggested_kits(text):
    result = []
    for kind, pattern, trial in KIT_PROMPTS:
        if not match(pattern, text):
            continue
        if kind == "support" and any(r["kind"] == "support-channel" for r in result):
            continue
        if kind == "hinge" and any(r["kind"] in ("in-place-hinge", "adjustable-hinge") for r in result):
            continue
        result.append(dict(kind=kind, trial=trial, command="printmax library " + kind))
    return result


def plan(a):
    text = re.sub(r"[^a-z0-9]+", " ", " ".join(a.job).lower()).strip()
    if not text and not a.focus:
        raise ValueError("Describe the intended use or select --focus")
    if match(r"resin|sla|sls|msla|dental resin", text):
        raise ValueError("This planner covers filament extrusion only")
    focus = set(a.focus)
    if (a.quantity or 0) > 1 or (a.per_plate or 0) > 1:
        focus.add("batch")
    if re.search(
        r"\b(?:[2-9]|[1-9][0-9]+) (?:[a-z]+ ){0,2}(?:coasters|bookmarks|copies|pieces|sets|badges|keychains|souvenirs)\b",
        text,
    ):
        focus.add("batch")
    if a.artwork:
        focus.add("art")
    selected = {
        key for key, (pat, *_) in TESTS.items() if key in focus or match(pat, text)
    }
    if "fit" not in focus and selected & {"snap", "magnet", "insert"}:
        selected.discard("fit")
    cautions = cautions_for(text)
    prefs = owner.read()
    out = dict(
        mode=a.mode or prefs["mode"],
        hardware={k: v for k, v in prefs["hardware"].items() if v["kind"] in selected},
        scope="FDM planning only. Check missing risks before use.",
        cautions=cautions,
        tests=[],
        questions=[],
    )
    if cautions:
        if a.slice:
            out["budget"] = dict(
                status="unassessed", reasons=["Resolve the use constraints first."]
            )
        out["questions"].append(
            "Who could be exposed if this fails, and can the functional part be replaced with a rated component?"
        )
        return out
    out["reference_kits"] = suggested_kits(text)
    out["review"] = dict(checks=[], needs_attention=[])
    if a.model is not None or a.nozzle is not None:
        import hardware
        import profiles
        import settings

        if not a.model or a.nozzle is None:
            raise ValueError("Supply --model and --nozzle together")
        catalog=profiles.Catalog(factory_only=True)
        machine=hardware.select(catalog,a.model,a.nozzle)
        process=settings.process(catalog,machine,settings.GOALS["everyday"][0])
        out["printer"]=machine
        out["review"]["checks"].append(f"Target {machine['name']}. Check the actual installed nozzle and plate.")
        if a.layer_height is not None and not machine["min_layer_mm"]<=float(a.layer_height)<=machine["max_layer_mm"]:
            raise ValueError("Layer height is outside this printer profile's range")
        if process and a.layer_height is None and not a.slice and "art" in selected:
            a.layer_height = Decimal(str(process["layer_height"]))
            out["review"]["checks"].append(f"Swatches assume {process['name']} and constant artwork layers. Check actual depths in Preview.")
    enclosed = bool(match(r"embedded|enclosed|sealed inside|pause for", text))
    if "magnet" in selected and match(r"press fit|snap fit", text) and enclosed:
        out["review"]["needs_attention"].append(
            "Separate open and enclosed pockets. Only enclosed inserts need an insertion pause during printing."
        )
    for key, (_, risk, trial, passes) in TESTS.items():
        if key in selected:
            item = dict(
                focus=key,
                risk=risk,
                trial=trial,
                check=passes,
                why=WHY[key],
                basis="proposed experiment",
            )
            if key == "finish" and match(r"fuzzy skin|scarf seams?", text):
                item.update(
                    why="Texture changes the outside of the wall. A seam can leave a ridge where parts slide together.",
                    trial="Keep contact faces smooth. Compare a short textured or scarf-seam sample with a plain one in the same orientation.",
                    check="Inspect the sliced walls and test the cooled pair throughout its travel.",
                )
            if key == "magnet" and enclosed:
                item.update(
                    trial="Measure the insert height and mark polarity. Check the pause at each pocket against its last open layer.",
                    check="Verify the base, insertion space and first cover in Preview. Confirm the hardware sits below the next pass.",
                )
            if key == "art" and a.artwork:
                item["trial"] = "Keep each specified minimum. Round up to whole layers over the actual backing and test the thinnest stroke."
            tools = {
                "art": "calibrate colour",
                "magnet": "calibrate fit",
                "snap": "calibrate snap",
                "motion": "assemble hinge",
                "insert": "assemble insert",
                "split": "assemble split",
                "replacement": "trace",
                "batch": "shop quote",
                "fit": "calibrate thread"
                if match(r"threads?|threaded", text)
                else "calibrate fit",
            }
            if key in tools and (key != "motion" or match(r"hinges?", text)):
                item["tool_help"] = "printmax " + tools[key] + " --help"
            if key == "motion" and in_place(text):
                item["tool_help"] = "printmax in-place --help"
                item["trial"] = ("Keep the shells aligned. Specify the intended travel and a tested minimum gap. "
                                 "Check the sliced first layer, every moving gap, bridge roofs and trapped supports. "
                                 "Cool one joint and test travel, retention and play before repeating.")
            if key == "magnet" and enclosed:
                item["tool_help"] = "printmax pockets --help"
            out["tests"].append(item)
    if (not selected or selected == {"batch"}) and not out["reference_kits"]:
        out["questions"].append(
            "What has to fit, move, hold or look right, and what would count as a failure?"
        )
    if "art" in selected and a.layer_height is not None:
        step = a.layer_height
        minimum = max((Decimal(str(p[4])) for p in a.artwork or []), default=Decimal("0.24"))
        n = int((minimum / step).to_integral_value(rounding=ROUND_CEILING))
        out["swatches"] = [dict(layers=i, mm=float(step * i)) for i in range(n, n + 3)]
    if a.slice:
        out["budget"] = budget(a, out["review"], selected, enclosed)
    elif "batch" in selected:
        out["questions"].append(
            "How many pieces fit on one representative sliced plate, and what spare stock is available?"
        )
    return out


def review_slice(a, doc, review, selected, probes, enclosed):
    import slices

    checks = review["checks"]
    concerns = review["needs_attention"]
    review["gcode_sha256"] = doc["sha256"]
    if doc["errors"]:
        concerns.append(
            "Slice incomplete. Export the plate again before relying on these checks."
        )
        return
    if a.model is not None:
        import hardware

        machine=hardware.machine_name(a.model,a.nozzle)
        review["hardware_match"]=(doc["settings"].get("printer_settings_id")==[machine]
                                and doc["settings"].get("nozzle_diameter")==[f"{a.nozzle:g}"])
        if not review["hardware_match"]:
            concerns.append("Printer or nozzle missing or different. Re-slice for the selected machine before budgeting.")
            return
    review["related_trials"] = owner.related(doc, selected, classify, a.setup)
    if "batch" in selected and a.quantity is None:
        concerns.append(
            "Estimate covers one plate. Supply --quantity and --per-plate for the whole order."
        )
    if "art" in selected:
        if (doc.get("layer_steps") or {}).get("variable_after_first"):
            checks.append("Variable layer heights. Use measured layer tops for artwork depth.")
        if not a.artwork:
            concerns.append(
                "Artwork depth and placement unverified. Supply --artwork or inspect the thinnest stroke in Preview."
            )
        else:
            review["artwork"] = []
            for spec, points in probes:
                buried = any(s["z"] > spec.top + 1e-5 and (s["tools"] or s.get("unknown"))
                             for s in points[0]["samples"])
                probe = slices.measure_depth(spec, doc, points)
                if buried:
                    probe["points"][0].update(status="unassessed", reason="Later coverage above requested surface")
                x, y = spec.xy[0]
                filament, depth = spec.filament, spec.min_mm
                point = probe["points"][0]
                review["artwork"].append(probe)
                actual = point.get("assigned_mm")
                message = (
                    f"At ({x}, {y}) requested filament {filament} needs {depth} mm."
                )
                if actual is not None and point["status"] != "unassessed":
                    message += f" Found {actual:g} mm."
                if point["status"] == "meets-target":
                    checks.append(message + " Check opacity after cooling.")
                else:
                    if point["status"] == "unassessed":
                        concerns.append(
                            message
                            + " Coverage uncertain. Check the coordinates and top height in Preview."
                        )
                    elif point["surface_filament"] != filament:
                        concerns.append(
                            message
                            + f" Top uses filament {point['surface_filament']}. Check the assignment before changing thickness."
                        )
                    else:
                        concerns.append(
                            message
                            + " Correct filament but too thin. Add solid colour and re-slice."
                        )
        if any(v not in ("none", "0") for v in doc["settings"].get("fuzzy_skin", [])):
            concerns.append("Inspect textured edges near lettering and colour boundaries in Preview.")
    if selected & {"snap", "motion", "fit", "magnet", "insert"}:
        if (
            doc["settings"].get("fuzzy_skin") != ["none"]
            or doc["overrides"] is None
            or any(r[2] == "fuzzy_skin" and r[3] != "none" for r in doc["overrides"])
        ):
            concerns.append(
                "Check texture on mating faces. A global setting cannot prove that each contact surface is smooth."
            )
    if "magnet" in selected:
        layers = [str(p["layer"]) for p in doc["pause_commands"]]
        checks.append("Pause layers found — " + (", ".join(layers) or "none"))
        if enclosed:
            concerns.append(
                "Check each insert against its own last open layer with printmax pockets."
                if layers
                else "No pause detected for enclosed hardware. Review insertion before printing."
            )
    for ring in doc["footprint"]["narrow_rings"]:
        message = f"Narrow ring near {tuple(round(c, 1) for c in ring['center_mm'])}."
        if ring["separate_brim"] == "observed":
            checks.append(
                message + " Separate brim paths observed. Check adhesion on the bed."
            )
        else:
            concerns.append(
                message + " Separate brim unverified. Inspect first-layer paths."
            )
    if a.case:
        import trials

        info = trials.recall_slice(a.case, a.setup, doc)
        review["owner_trials"] = []
        for group in info["groups"]:
            record = {
                k: group[k]
                for k in ("context_matches", "passed", "failed", "mixed", "action")
            }
            review["owner_trials"].append(record)
            same = record["context_matches"]
            line = (
                "Matching setup and slice settings"
                if same
                else "Different or unverified setup"
            ) + " — "
            line += (
                f"{record['passed']} passed, {record['failed']} failed, {record['mixed']} mixed. "
                + record["action"]
                + "."
            )
            (concerns if record["failed"] or record["mixed"] else checks).append(
                "Owner trial. " + line
            )
        if not info["groups"]:
            checks.append("No prior trials recorded for this case.")


def budget(a, review, selected, enclosed):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "print-send/scripts"))
    import slices

    if a.plate != 1 and not zipfile.is_zipfile(a.slice):
        raise ValueError("--plate selects a plate inside a sliced archive only")
    probes = []
    for x, y, top, filament, depth in a.artwork or []:
        spec = argparse.Namespace(
            file=a.slice,
            plate=a.plate,
            xy=[[float(x), float(y)]],
            top=float(top),
            filament=count(filament),
            min_mm=float(depth),
        )
        probes.append((spec, slices.coverage_points(spec)))
    doc = slices.inspect(
        a.slice,
        a.plate,
        budget=True,
        coverage=[p for _, points in probes for p in points],
    )
    review_slice(a, doc, review, selected, probes, enclosed)
    errors = list(doc["errors"])
    if review.get("hardware_match") is False:
        errors.append("machine-nozzle")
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
    if indices != {idx for idx, w in enumerate(weights) if w > 0} or len(
        colours
    ) != len(weights):
        warnings.append(
            "Filament mapping unassessed. Check each colour in the slicer before allocating stock."
        )
    else:
        for idx in sorted(indices):
            required = Decimal(str(weights[idx])) * plates
            colour = colours[idx]
            if not re.fullmatch(r"#[0-9a-fA-F]{6,8}", colour):
                colour = "unknown"
            by_filament.append(
                dict(filament=idx + 1, colour=colour, grams=float(required))
            )
            if idx + 1 in a.stock and a.stock[idx + 1] < required:
                warnings.append(
                    f"Project filament {idx + 1} short by {required - a.stock[idx + 1]:g} g."
                )
    if set(a.stock) - {v["filament"] for v in by_filament}:
        warnings.append(
            "Some supplied filament numbers could not be matched. Verify the stock list."
        )
    if a.available_g is not None and grams > a.available_g:
        warnings.append(
            f"Short by {grams - a.available_g:g} g before waste or retries."
        )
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
    for name, item in report["hardware"].items():
        print(f"Measured {name} — diameter {item['diameter_mm']:g} mm, height {item['height_mm']:g} mm. Confirm this part.")
    for note in report["cautions"]:
        print("Review required —", note)
    review = report.get("review", {})
    for trial in review.get("related_trials", []):
        print("Related trial —", trial["setting"] or "same filament labels", trial["value"] if trial["setting"] else "", trial["action"])
    for issue in review.get("needs_attention", []):
        print("Review first —", issue)
    for check in review.get("checks", []):
        print("Evidence —", check)
    if report["tests"]:
        print("\nSuggested experiments")
    for test in report["tests"]:
        print(f"\n[{test['focus']}] {test['risk']}")
        if report["mode"] == "beginner":
            print("  Why —", test["why"])
        print("  Try —", test["trial"])
        print("  Check —", test["check"])
        if "tool_help" in test:
            print("  Tool —", test["tool_help"])
        if test["focus"] == "art" and "swatches" in report:
            print(
                "  Uniform layers —",
                ", ".join(
                    f"{s['layers']} layers ({s['mm']:g} mm)" for s in report["swatches"]
                ),
            )
            print(
                "  At first or variable layers sum the actual assigned heights in Preview instead."
            )
    if report.get("reference_kits"):
        print("\nReference kits — choose one test first")
        for kit in report["reference_kits"]:
            print(f"  {kit['command']} — {kit['trial']}")
    b = report.get("budget")
    if b and b["status"] == "estimate":
        hours, rest = divmod(b["seconds"], 3600)
        print(
            f"\n{b['plates']} full plate(s) · {b['grams']:g} g · {hours}h {rest // 60}m {rest % 60}s"
        )
        print(b["basis"])
        for f in b["by_filament"]:
            print(
                f"  Project filament {f['filament']} {f['colour']} · {f['grams']:g} g"
            )
        for w in b["warnings"]:
            print("Check —", w)
    elif b:
        print("Budget unassessed —", ", ".join(b["reasons"]))
    for question in report["questions"]:
        print(question)


def number(value):
    if (
        not re.fullmatch(r"\d{0,9}(?:\.\d{1,6})?", value)
        or not value
        or Decimal(value) <= 0
    ):
        raise argparse.ArgumentTypeError("Use a positive decimal")
    return Decimal(value)


def count(value):
    value = int(value)
    if not 1 <= value <= 10000000:
        raise argparse.ArgumentTypeError("Use an integer from 1 to 10000000")
    return value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", help="Installed Studio printer name from printmax printers")
    p.add_argument("--nozzle", type=float, help="Installed diameter in mm. Use with --model.")
    p.add_argument("--mode", choices=owner.MODES)
    p.add_argument("job", nargs="*")
    p.add_argument("--list", action="store_true", help="List available checks")
    p.add_argument(
        "--focus",
        action="append",
        choices=TESTS,
        default=[],
        help="Add a check. Repeat as needed.",
    )
    p.add_argument(
        "--layer-height", type=number, help="Uniform artwork layers only, in mm"
    )
    p.add_argument(
        "--slice", type=Path, help="Representative Bambu sliced 3MF or G-code"
    )
    p.add_argument(
        "--artwork",
        nargs=5,
        action="append",
        metavar=("X", "Y", "TOP_Z", "FILAMENT", "MIN_MM"),
        help="Check a point on the sliced design. Use a 1-based project filament number.",
    )
    p.add_argument("--case", help="Look up a named physical trial against this slice")
    p.add_argument(
        "--setup",
        help="Declared printer, material lot, orientation and hardware for trial comparison",
    )
    p.add_argument("--plate", type=count, default=1)
    p.add_argument("--quantity", type=count, help="Total pieces required")
    p.add_argument(
        "--per-plate", type=count, help="Actual pieces in the supplied plate"
    )
    p.add_argument(
        "--available-g", type=number, help="Net grams available, excluding spool weight"
    )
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
        print(
            json.dumps(list(TESTS))
            if a.json
            else "\n".join(f"{k:12} {v[1]}" for k, v in TESTS.items())
        )
        return
    if (
        (a.case is not None or a.artwork)
        and not a.slice
        or a.setup is not None
        and not a.case
        or a.case is not None
        and not a.case.strip()
    ):
        p.error("--case and --artwork require --slice. --setup requires --case.")
    if len(a.artwork or []) > 10:
        p.error("Use up to ten artwork points or run printmax coverage")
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
        argparse.ArgumentTypeError,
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
    if report.get("review", {}).get("artwork") and any(
        p["points"][0]["status"] != "meets-target" for p in report["review"]["artwork"]
    ):
        sys.exit(2)


if __name__ == "__main__":
    main()
