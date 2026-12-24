"""Discover installed Studio profiles without guessing a compatible printer."""

import math
import os
import re

import profiles

DEFAULT_MODEL = "A1"
DEFAULT_NOZZLE = 0.4
MACHINE = re.compile(r"(.+) (\d+(?:\.\d+)?) nozzle")
ALIASES = {"x1c": "X1 Carbon", "a1mini": "A1 mini"}


def number(value):
    n = float(value)
    if not math.isfinite(n) or n <= 0:
        raise ValueError("Expected a positive dimension in mm")
    return n


def diameter(value):
    if value is None or not 0.1 <= number(value) <= 2:
        raise ValueError("Supply a nozzle diameter in mm between 0.1 and 2")
    return float(value)


def model_name(model):
    model = " ".join(model.split())
    if not model or any(c in model for c in ("/", "\\", "\x00")):
        raise ValueError("Supply a printer model from printmax printers")
    short = re.sub("^Bambu Lab ", "", model, flags=re.I)
    return ALIASES.get(short.casefold(), short)


def machines(catalog, model=None):
    """Enumerate only vendor directories with a Studio index adjacent to BBL."""
    root = catalog.system
    vendors = [root]
    roots = [root]
    if not os.getenv("PRINTMAX_FACTORY") and root.name == "BBL":
        roots.append(profiles.bundled_factory())
    seen = {root.name}
    for base in roots:
        if base.name == "BBL" and base.is_dir():
            for index in sorted(base.parent.glob("*.json")):
                folder = index.with_suffix("")
                if folder.name not in seen and folder.is_dir():
                    vendors.append(folder)
                    seen.add(folder.name)
    query = model_name(model).casefold() if model is not None else None
    for vendor in vendors:
        for path in sorted((vendor / "machine").rglob("* nozzle.json")):
            match = MACHINE.fullmatch(path.stem)
            if not match:
                continue
            label, nozzle = match.groups()
            if query is None or model_name(label).casefold() == query:
                yield vendor, label, float(nozzle), path.stem


def catalog_for(name, *, factory_only=False):
    catalog = profiles.Catalog(factory_only=factory_only)
    match = MACHINE.fullmatch(name)
    if match:
        rows = [r for r in machines(catalog, match[1]) if r[3] == name]
        if len(rows) == 1:
            catalog.system = rows[0][0]
    return catalog


def machine_name(model, nozzle, catalog=None):
    nozzle = diameter(nozzle)
    label = model_name(model)
    candidates = [row for row in machines(catalog or profiles.Catalog(factory_only=True), model) if row[2] == nozzle]
    if len(candidates) > 1:
        raise ValueError("Ambiguous printer profile. Check installed Studio profiles.")
    if candidates:
        return candidates[0][3]
    # Keep a printable reference for offline notes only. Never load a guessed preset.
    if re.fullmatch(r"[APXH]\d\w*(?: mini| Carbon)?", label, re.I):
        label = "Bambu Lab " + label
    return f"{label} {nozzle:g} nozzle"


def dimensions(cfg):
    points = cfg.get("printable_area")
    if not isinstance(points, list) or len(points) != 4:
        raise ValueError("A rectangular build plate is required")
    coords = [tuple(map(float, p.split("x"))) for p in points]
    if not all(len(p) == 2 and all(math.isfinite(n) for n in p) for p in coords):
        raise ValueError("Invalid printable area")
    width, depth = map(max, zip(*coords))
    if set(coords) != {(0, 0), (width, 0), (width, depth), (0, depth)}:
        raise ValueError("Unsupported build plate or origin")
    return [number(width), number(depth), number(cfg["printable_height"])]


def single(cfg):
    diameters = profiles.items(cfg.get("nozzle_diameter"))
    if len(diameters) != 1:
        raise ValueError("Multiple or missing nozzle diameters. Select extruders in Studio.")
    return diameter(diameters[0])


def read_machine(catalog, row):
    folder, label, nozzle, name = row
    catalog.system = folder
    cfg, _ = catalog.resolve("machine", name, True)
    if (
        cfg["name"] != name
        or cfg["printer_model"] != label
        or number(cfg["printer_variant"]) != nozzle
        or single(cfg) != nozzle
    ):
        raise ValueError("Factory printer identity or nozzle mismatch")
    low, high = [number(profiles.at(cfg[k])) for k in ("min_layer_height", "max_layer_height")]
    if not low <= high < nozzle:
        raise ValueError("Invalid factory layer range")
    return dict(
        name=name,
        model=label,
        nozzle_mm=nozzle,
        build_volume_mm=dimensions(cfg),
        excluded_area=cfg.get("bed_exclude_area", []),
        min_layer_mm=low,
        max_layer_mm=high,
        default_process=cfg.get("default_print_profile"),
    )


INVALID = (OSError, ValueError, TypeError, AttributeError, IndexError, KeyError)


def inventory(model=None):
    cat = profiles.Catalog(factory_only=True)
    available, skipped = {}, []
    for row in list(machines(cat, model)):
        try:
            info = read_machine(cat, row)
        except INVALID:
            skipped.append(row[3])
            continue
        available.setdefault(info["model"], []).append(info["nozzle_mm"])
    return dict(
        printers=[dict(model=m, nozzles_mm=sorted(sizes)) for m, sizes in available.items()],
        unsupported=skipped,
        scope="Installed single-nozzle Studio machines. Use settings to check an exact process and material. No connected printer detection.",
    )


def select(catalog, model, nozzle):
    valid = list(machines(catalog, model))
    matches = [row for row in valid if row[2] == diameter(nozzle)]
    if len(matches) != 1:
        options = ", ".join(f"{n:g}" for n in sorted({row[2] for row in valid}))
        raise ValueError(
            "No unique installed printer match. "
            + (f"Installed nozzle sizes in mm: {options}" if options else "Run printmax printers.")
        )
    try:
        return read_machine(catalog, matches[0])
    except INVALID as exc:
        raise ValueError(
            "Unsupported or incomplete factory machine profile. "
            + (str(exc) if isinstance(exc, ValueError) else "Check the printer in Studio.")
        ) from exc
