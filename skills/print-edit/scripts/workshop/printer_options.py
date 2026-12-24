"""Bind the workshop to a matched Studio profile or explicit geometry dimensions."""

import sys
from pathlib import Path

from core import bounded, require


def configure(cmd, *, benchmark=False, swatch=False):
    cmd.add_argument("--model", dest="printer_model", help="Installed Studio model from printmax printers")
    cmd.add_argument("--nozzle", type=float, help="Nozzle diameter in mm")
    if benchmark:
        cmd.add_argument(
            "--benchmark", action="store_true", help="Compare actual slices for this --model and --nozzle"
        )
    if swatch:
        cmd.add_argument(
            "--verify", action="store_true", help="Verify both colour paths with this --model and --nozzle"
        )
        cmd.set_defaults(layer=None, first=None)


def bind(a):
    if not hasattr(a, "printer_model"):
        return None
    legacy = getattr(a, "benchmark_a1", False) or getattr(a, "verify_a1", False)
    requested = getattr(a, "benchmark", False) or getattr(a, "verify", False)
    swatch = getattr(a, "kind", None) == "colour"
    if legacy:
        require(
            not requested and a.printer_model is None and a.nozzle in (None, 0.4),
            "Choose either the A1 0.4 reference or an explicit printer trial",
        )
        a.printer_model, a.nozzle = "A1", 0.4
    if a.nozzle is not None:
        bounded(a.nozzle, 0.1, 2)
    if a.printer_model is None:
        require(not requested, "Supply --model and --nozzle to slice the comparison")
        if swatch:
            require(a.nozzle is None, "Supply --model with --nozzle for a colour trial")
            a.layer = 0.12 if a.layer is None else a.layer
            a.first = 0.2 if a.first is None else a.first
        else:
            if a.bed is None:
                a.bed = [256] * 3
            a.nozzle = a.nozzle or 0.4
            if getattr(a, "first_layer", None) is None:
                a.first_layer = min(0.2, a.nozzle / 2)
        return None
    require(a.nozzle is not None, "Supply --nozzle with --model")
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "print-send/scripts"))
    import hardware
    import profiles
    import settings

    cat = profiles.Catalog(factory_only=True)
    machine = hardware.select(cat, a.printer_model, a.nozzle)
    if legacy or requested:
        a.reference = settings.reference(
            a.printer_model, a.nozzle, getattr(a, "material", "pla"), settings.GOALS["everyday"][0]
        )
        require("unresolved" not in a.reference, a.reference.get("unresolved", ""))
        machine = a.reference["factory_machine"]
        process = a.reference["factory_process"]
    else:
        process = settings.process(cat, machine, settings.GOALS["everyday"][0])
    if not swatch:
        require(
            a.bed in (None, machine["build_volume_mm"]), "Manual bed conflicts with the selected printer"
        )
        a.bed = machine["build_volume_mm"]
        points = machine["excluded_area"]
        if points and points != ["0x0"]:
            # Conservatively reserve one envelope around all declared keep-outs.
            coords = [tuple(map(float, p.split("x"))) for p in points]
            require(
                len(coords) >= 3 and all(len(c) == 2 for c in coords), "Check the excluded areas in Studio"
            )
            xs, ys = zip(*coords)
            for axis, limit in ((xs, a.bed[0]), (ys, a.bed[1])):
                require(all(0 <= value <= limit for value in axis), "Invalid printer exclusion zone")
            a.keepout = (min(xs), min(ys), max(xs), max(ys))
    if swatch or a.command == "surface" or getattr(a, "surface", False):
        first = a.first if swatch else a.first_layer
        if first is None:
            require(process is not None, "Check the first layer in Studio and supply its height")
            first = float(process["initial_layer_print_height"])
        low, high = machine["min_layer_mm"], machine["max_layer_mm"]
        require(low <= first <= high, "First layer outside the selected machine range")
        if swatch:
            if a.layer is None:
                require(process is not None, "Specify a verified layer height")
                a.layer = 0.12 if legacy else float(process["layer_height"])
            require(low <= a.layer <= high, "Layer height outside the selected machine range")
            a.first = first
        else:
            a.first_layer = first
    return machine
