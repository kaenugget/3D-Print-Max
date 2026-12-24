"""Read-only process trials and exact factory lookups. Never writes a project."""

import re
from pathlib import Path

import hardware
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
    p = sub.add_parser("printers", help="List installed Studio machines and nozzle sizes")
    p.add_argument("--model", help="Filter by exact model, e.g. P1S or 'Prusa MINI'")
    p = sub.add_parser(
        "settings", help="Pair a print goal with a filament and optional installed Studio profiles"
    )
    p.add_argument("goal", nargs="?", choices=GOALS)
    p.add_argument("--material", type=str.lower, choices=FILAMENTS)
    p.add_argument("--model", help="Model from printers, e.g. P1S or 'Prusa MINI'")
    p.add_argument("--nozzle", type=float, help="Installed nozzle diameter in mm")


def compatible(catalog, kind, machine, accept):
    for name in sorted(catalog.factory_files(kind)):
        if not accept(name):
            continue
        try:
            d, _ = catalog.resolve(kind, name, True)
            allowed = d.get("compatible_printers")
            if isinstance(allowed, list) and machine in allowed and d.get("name") == name:
                yield d
        except hardware.INVALID:
            continue


def values(profile, *keys):
    data = {k: profiles.at(profile.get(k)) for k in keys}
    for v in data.values():
        if type(v) not in (int, float, str):
            raise ValueError("Missing or invalid profile value")
        hardware.number(str(v).removesuffix("%"))
    return data


def filament(catalog, base, machine):
    matches = []
    for d in compatible(catalog, "filament", machine, lambda name: name.split(" @")[0] == base):
        for plate, prefix in (("Textured PEI Plate", "textured_plate"), ("High Temp Plate", "hot_plate")):
            try:
                fields = values(
                    d,
                    "nozzle_temperature_initial_layer",
                    "nozzle_temperature",
                    prefix + "_temp_initial_layer",
                    prefix + "_temp",
                    "filament_max_volumetric_speed",
                )
            except hardware.INVALID:
                continue
            matches.append((dict(name=d["name"], **fields), plate))
            break
    return matches[0] if len(matches) == 1 else (None, None)


def process(catalog, machine, target):
    # A desired height is a search key only. Never synthesize a process by scaling speeds or widths.
    label, tier = target.split(" ", 1)
    wanted = round(float(label[:-2]) * machine["nozzle_mm"] / 0.4, 4)
    choices, heights = [], set()
    for d in compatible(catalog, "process", machine["name"], lambda n: n[:1].isdigit()):
        try:
            fields = values(
                d,
                "layer_height",
                "wall_loops",
                "sparse_infill_density",
                "top_shell_layers",
                "bottom_shell_layers",
                "initial_layer_print_height",
            )
            height = float(fields["layer_height"])
            if not all(
                machine["min_layer_mm"] <= n <= machine["max_layer_mm"]
                for n in (height, float(fields["initial_layer_print_height"]))
            ):
                continue
        except hardware.INVALID:
            continue
        name = d["name"]
        match = re.fullmatch(r"(\d+(?:\.\d+)?)mm (.+)", name.split(" @")[0])
        if not match or float(match[1]) != height:
            continue
        for key in ("support_top_z_distance", "support_object_xy_distance", "support_interface_top_layers"):
            try:
                fields.update(values(d, key))
            except hardware.INVALID:
                continue
        heights.add(height)
        kind = match[2]
        if height == wanted and kind == tier:
            rank = 0
        elif (
            height == wanted
            and tier in ("Fine", "Optimal", "Draft")
            and kind in ("High Quality", "Standard")
        ):
            rank = 1 if kind == "High Quality" else 2
        elif tier == "Standard" and name == machine["default_process"] and kind == "Standard":
            rank = 3
        else:
            continue
        choices.append((rank, dict(name=name, **fields)))
    machine["layer_heights_mm"] = sorted(heights)
    if not choices:
        return None
    best = min(rank for rank, _ in choices)
    matches = [d for rank, d in choices if rank == best]
    return matches[0] if len(matches) == 1 else None


def reference(model, nozzle, material, target, catalog=None):
    catalog = catalog or profiles.Catalog(factory_only=True)
    ref = dict(
        machine=hardware.machine_name(model, nozzle, catalog),
        nozzle_mm=nozzle,
        factory_filament=None,
        factory_process=None,
    )
    try:
        machine = ref["factory_machine"] = hardware.select(catalog, model, nozzle)
    except ValueError as exc:
        ref["unresolved"] = str(exc)
        return ref
    ref["factory_filament"], ref["bed_type"] = filament(catalog, FILAMENTS[material], machine["name"])
    ref["factory_process"] = process(catalog, machine, target)
    missing = [k for k in ("filament", "process") if not ref["factory_" + k]]
    if missing:
        ref["unresolved"] = (
            "Missing or ambiguous compatible " + " and ".join(missing) + ". Verify manually in Studio."
        )
    else:
        ref["units"] = "Factory references only. Nozzle and bed in °C, flow in mm³/s, layer height in mm."
    return ref


def run(a):
    if (a.model is None) != (a.nozzle is None):
        raise ValueError("Supply --model and --nozzle together")
    if a.model is not None:
        hardware.diameter(a.nozzle)
        hardware.model_name(a.model)
    family = a.material.split("-")[0] if a.material else None
    if not a.goal:
        return dict(
            materials=FILAMENTS, goals=[k for k, v in GOALS.items() if not family or family in v[1].split()]
        )
    process, families, trial, check = GOALS[a.goal]
    if family not in families.split():
        raise ValueError("Choose --material from these families for this trial: " + families)
    result = dict(
        goal=a.goal,
        filament=FILAMENTS[a.material],
        process_target=process,
        nozzle_mm=a.nozzle or 0.4,
        experiment=trial,
        inspect=check,
        material_note=NOTES[family],
        scope="Planning only. Experimental settings are unvalidated. Check actual spool, plate, owner preset and sliced temperatures.",
        guide="skills/print-guide/SLICING.md",
    )
    from community import recipes

    result["community_trials"] = [
        trial
        for trial in recipes(family, a.goal)
        if (not a.model or trial["printer"].casefold() == hardware.model_name(a.model).casefold())
        and (not a.nozzle or trial["nozzle_mm"] == a.nozzle)
        and (not trial["product"] or trial["product"] == result["filament"])
    ]
    if a.material == "tpu-ams":
        result["material_note"] = (
            "Stiffer TPU for AMS. Confirm compatibility with the exact feeder. Retest flexibility."
        )
    if a.model:
        result.update(reference(a.model, a.nozzle, a.material, process))
        selected = result["factory_process"]
        result["process_target"] = selected["name"] if selected else process.split(" ", 1)[1]
        if a.goal == "logo":
            result["experiment"] = (
                "Slice a depth ladder over the actual base colour. Check solid artwork in Preview."
            )
            if selected:
                depths = ", ".join(f"{n * float(selected['layer_height']):g}" for n in (2, 3, 4))
                result["experiment"] = (
                    f"Compare {depths} mm of solid artwork over the actual base colour. Check opacity after cooling."
                )
        if "0.16 mm" in trial:
            result["experiment"] = trial.replace("0.16 mm", "the installed standard process")
    return result
