"""Read-only process trials and exact factory lookups. Never writes a project."""

from pathlib import Path
import json
import math

import profiles

GUIDE = Path(__file__).resolve().parents[2] / "print-guide"
FILAMENTS = {
    "pla": "Generic PLA",
    "pla-basic": "Bambu PLA Basic",
    "pla-matte": "Bambu PLA Matte",
    "pla-silk": "Bambu PLA Silk+",
    "petg": "Generic PETG",
    "petg-hf": "Bambu PETG HF",
    "tpu": "Generic TPU",
    "tpu-hf": "Bambu TPU 95A HF",
    "tpu-ams": "Bambu TPU for AMS",
}
# profile label, material families, one small experiment, evidence to inspect
GOALS = {
    "everyday": (
        "0.20mm Standard",
        "pla petg tpu",
        "Start with the stock process. Keep the exact spool profile.",
        "Check the first layer and corners before printing more.",
    ),
    "draft": (
        "0.24mm Draft",
        "pla petg",
        "Use this for shape and reach. Keep the final orientation.",
        "Repeat mating and spring tests at the intended final layer height.",
    ),
    "detail": (
        "0.12mm Fine",
        "pla petg",
        "Compare a curved or embossed section with 0.16 mm.",
        "Inspect strokes in Preview. Thinner layers improve Z detail, not missing XY lines.",
    ),
    "logo": (
        "0.16mm Optimal",
        "pla petg",
        "Test 0.32, 0.48 and 0.64 mm of solid artwork over the actual base colour.",
        "Check contiguous colour paths and inspect the cooled swatch in daylight. Test purge separately if only the first strokes are stained.",
    ),
    "flat-top": (
        "0.16mm Optimal",
        "pla",
        "Compare topmost ironing off and on using the same flat tile.",
        "Inspect edges, lettering and gloss under side lighting. Keep ironing off if strokes smear.",
    ),
    "bracket": (
        "0.20mm Strength",
        "pla petg",
        "Orient the load along continuous perimeters. Compare Standard with the heavier Strength preset.",
        "Inspect roots, holes and layer splits. Test the actual application before relying on it.",
    ),
    "snap": (
        "0.16mm Optimal",
        "pla petg",
        "Keep the full spring length and root radius. Change only the catch engagement.",
        "Check insertion force, whitening and retention after repeated cycles.",
    ),
    "magnet": (
        "0.16mm Optimal",
        "pla petg",
        "Measure the actual magnet. Trial three bore sizes in the final orientation with the same surrounding wall.",
        "Inspect the sliced bore and test a cooled coupon. For enclosed pockets verify the pause and roof in Preview.",
    ),
    "threads": (
        "0.12mm Fine",
        "pla petg",
        "Print a short mating pair at full diameter with three clearances.",
        "Check the first thread, binding and backlash after cooling.",
    ),
    "grip": (
        "0.20mm Standard",
        "tpu",
        "Compare two and three walls at the same 15% infill. Keep the flex length intact.",
        "Measure retention and recovery after repeated insertion.",
    ),
    "bumper": (
        "0.20mm Standard",
        "tpu",
        "Hold two walls fixed and try 10%, 20% and 30% gyroid infill.",
        "Check compression under the same load and recovery after release.",
    ),
    "texture": (
        "0.20mm Standard",
        "pla petg",
        "Compare a smooth side with external fuzzy skin on a test patch. Mask all mating faces.",
        "Inspect outer dimensions, touch and clearances before copying the finish.",
    ),
    "wide": (
        "0.20mm Standard",
        "pla petg",
        "Keep the full footprint. Compare brim off and on with the same first-layer settings.",
        "Inspect actual brim contact, corners and cooled flatness.",
    ),
    "bridge": (
        "0.20mm Standard",
        "pla petg",
        "Compare orientations first. Print a span ladder at the actual bridge width.",
        "Inspect the underside and sag at each span. Add local supports where needed.",
    ),
    "supports": (
        "0.20mm Standard",
        "pla petg tpu",
        "Compare rotated, normal and tree-supported slices of the same overhang.",
        "Check unsupported islands, removal access, scarring and material use.",
    ),
    "joint": (
        "0.16mm Optimal",
        "pla petg",
        "Print the full hinge cross-section with three gaps. Keep supports out of the joint.",
        "Check the first layer for fused paths. Test free movement and play after cooling.",
    ),
    "seam": (
        "0.20mm Standard",
        "pla petg tpu",
        "Compare --seam aligned and --seam scarf on the same curved wall. Try --seam back for a hidden rear edge.",
        "Locate the join in Preview. Compare the cooled wall in side light for a ridge, pit or wide shiny band. Retest fit.",
    ),
    "vase": (
        "0.20mm Standard",
        "pla petg",
        "Use one solid model in spiral mode with an open top. Slice one object.",
        "Confirm one continuous perimeter above the base. Test for leaks separately.",
    ),
    "batch": (
        "0.20mm Standard",
        "pla petg tpu",
        "Print one complete sample first. Compare grouped colours with a mixed plate.",
        "Compare per-good-part time, purge and mass. Inspect corners across the entire bed.",
    ),
}
NOTES = {
    "pla": "Use the exact PLA variant. Confirm your own preset before using a generic temperature.",
    "petg": "Check dryness and the plate maker’s release instructions. PETG can bond too strongly to smooth PEI.",
    "tpu": "Dry to the spool maker’s instructions. Use the external spool for ordinary TPU. Keep the feed path easy and respect the exact profile flow limit.",
}


def configure(sub):
    p = sub.add_parser(
        "settings", help="Pair a print goal with a filament and optional installed Studio profiles"
    )
    p.add_argument("goal", nargs="?", choices=GOALS)
    p.add_argument("--material", type=str.lower, choices=FILAMENTS)
    p.add_argument("--model", help="Bambu model such as A1. Omit for offline trials.")
    p.add_argument("--nozzle", type=float, help="These process trials require a 0.4 mm nozzle")


def lookup(catalog, kind, base, machine):
    folder = catalog.system / kind
    keys = (
        (
            "nozzle_temperature_initial_layer",
            "nozzle_temperature",
            "textured_plate_temp_initial_layer",
            "textured_plate_temp",
            "filament_max_volumetric_speed",
        )
        if kind == "filament"
        else (
            "layer_height",
            "wall_loops",
            "sparse_infill_density",
            "top_shell_layers",
            "bottom_shell_layers",
        )
    )
    matches = []
    for file in sorted(folder.glob(base + " @*.json")):
        try:
            d, _ = catalog.resolve(kind, file.stem, True)
            compatible = d.get("compatible_printers")
            if not isinstance(compatible, list) or machine not in compatible or d.get("name") != file.stem:
                continue
            values = {key: profiles.at(d.get(key)) for key in keys}
            if any(
                not isinstance(v, (int, float, str))
                or not math.isfinite(float(str(v).rstrip("%")))
                or float(str(v).rstrip("%")) <= 0
                for v in values.values()
            ):
                continue
            matches.append(dict(name=file.stem, **values))
        except (OSError, ValueError, TypeError, AttributeError, IndexError):
            continue
    return matches[0] if len(matches) == 1 else None


def run(a):
    if a.nozzle not in (None, 0.4):
        raise ValueError("Trials cover 0.4 mm only. Select a matching nozzle process in Studio.")
    family = a.material.split("-")[0] if a.material else None
    if not a.goal:
        return dict(
            materials=FILAMENTS, goals=[k for k, v in GOALS.items() if not family or family in v[1].split()]
        )
    process, families, trial, check = GOALS[a.goal]
    if family not in families.split():
        raise ValueError("Choose --material from these families for this trial: " + families)
    if a.model and a.nozzle is None:
        raise ValueError("Supply the installed --nozzle in mm with --model")
    result = dict(
        goal=a.goal,
        filament=FILAMENTS[a.material],
        process_target=process,
        nozzle_mm=0.4,
        experiment=trial,
        inspect=check,
        material_note=NOTES[family],
        scope="Planning only. Experimental settings are unvalidated. Check actual spool, plate, owner preset and sliced temperatures.",
        guide="skills/print-guide/SLICING.md",
    )
    from community import recipes

    result["community_trials"] = [
        trial for trial in recipes(family, a.goal)
        if (not a.model or trial["printer"] == a.model)
        and (not a.nozzle or trial["nozzle_mm"] == a.nozzle)
        and (not trial["product"] or trial["product"] == result["filament"])
    ]
    if a.material == "tpu-ams":
        result["material_note"] = (
            "Stiffer TPU for AMS. Confirm compatibility with the exact feeder. Retest flexibility."
        )
    if a.model:
        machine = f"Bambu Lab {a.model.strip()} 0.4 nozzle"
        catalog = profiles.Catalog()
        result["machine"] = machine
        for kind, target in (("filament", result["filament"]), ("process", process)):
            result["factory_" + kind] = lookup(catalog, kind, target, machine)
        if not result["factory_filament"] or not result["factory_process"]:
            result["unresolved"] = "Missing or ambiguous factory match. Verify manually in Studio."
        else:
            result["units"] = (
                "Factory references only. Nozzle and textured PEI in °C, flow in mm³/s, layer height in mm."
            )
    return result
