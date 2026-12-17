"""Offline smoke slices of the new samples. No printer connection or user profiles."""
import hashlib
import json
import plistlib
import subprocess
import tempfile
from pathlib import Path
from support_trials import EXE, ROOT, profiles, slices

SAMPLES = "first-layer flow-tile stringing bridge overhang texture ironing flex swatch corner".split()


def slice_sample(catalog, model, filament, settings, *, drawing=None, coverage=None):
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)
        names = dict(machine="Bambu Lab A1 0.4 nozzle", process="0.20mm Standard @BBL A1",
                     filament=filament + " @BBL A1")
        for category, name in names.items():
            config, _ = catalog.resolve(category, name, True)
            for field in ("include", "inherits"):
                config.pop(field, None)
            if category == "process":
                config.update(curr_bed_type="Textured PEI Plate", enable_support="0")
                config.update(settings)
            (p / (category + ".json")).write_text(json.dumps(config))
        subprocess.run([EXE, "--datadir", str(p / "data"), "--debug", "1",
                        "--load-settings", f"{p}/machine.json;{p}/process.json",
                        "--load-filaments", str(p / "filament.json"), "--slice", "0",
                        "--outputdir", str(p), "--arrange", "1", "--orient", "0", model],
                       cwd=p, capture_output=True, check=True, timeout=120)
        data = slices.inspect(p / "plate_1.gcode", budget=True, drawing=drawing, coverage=coverage)
        if (data["errors"] or data["settings"].get("printer_settings_id") != [names["machine"]]
                or data["settings"].get("filament_settings_id") != [names["filament"]]
                or data["settings"].get("curr_bed_type") != ["Textured PEI Plate"]
                or any(data["settings"].get(k) != [v] for k, v in settings.items())):
            raise ValueError((model.name, data["errors"], data["settings"]))
        return data


def trial(catalog, kind, filament):
    model = ROOT / "examples/workshop" / kind / (kind + ".stl")
    data = slice_sample(catalog, model, filament, {})
    if ((kind == "first-layer" and data["layers"] != 1)
            or (kind == "swatch" and data["layers"] != 5)):
        raise ValueError((kind, data))
    return {key: data[key] for key in ("layers", "grams", "seconds")}


if __name__ == "__main__":
    catalog = profiles.Catalog()
    catalog.system = EXE.parents[1] / "Resources/profiles/BBL"
    version = plistlib.loads((EXE.parents[1] / "Info.plist").read_bytes())["CFBundleShortVersionString"]
    report = dict(studio=version, machine="Bambu Lab A1 0.4 nozzle", process="0.20mm Standard",
                  plate="Textured PEI Plate", supports=False, physical_test="pending", samples={})
    for material in ("Generic PLA", "Generic PETG", "Generic TPU"):
        for sample in SAMPLES:
            model = ROOT / "examples/workshop" / sample / (sample + ".stl")
            digest = hashlib.sha256(model.read_bytes()).hexdigest()
            row = report["samples"].setdefault(sample, {"sha256": digest})
            row[material] = trial(catalog, sample, material)
    print(json.dumps(report, indent=2))
