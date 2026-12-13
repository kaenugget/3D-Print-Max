"""Compare real sliced toolpaths offline. No printer or saved user profile involved."""

import json, sys, subprocess, tempfile, hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/print-send/scripts"))
import profiles, slices

EXE = Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")
MODEL = ROOT / "examples/workshop/support/ledge.stl"


def main():
    catalog = profiles.Catalog()
    catalog.system = EXE.parents[1] / "Resources/profiles/BBL"
    rows = []
    for filament in ("Generic PLA", "Generic PETG", "Generic TPU"):
        for gap in ("0.2", "0.24", "0.28"):
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp)
                names = {
                    "machine": "Bambu Lab A1 0.4 nozzle",
                    "process": "0.20mm Standard @BBL A1",
                    "filament": filament + " @BBL A1",
                }
                config = dict(
                    enable_support="1",
                    support_type="tree(auto)",
                    support_style="tree_strong" if filament == "Generic TPU" else "tree_slim",
                    support_threshold_angle="35",
                    support_top_z_distance=gap,
                    support_interface_top_layers="2",
                    support_object_xy_distance="0.35",
                    support_on_build_plate_only="1",
                )
                for kind, name in names.items():
                    d, _ = catalog.resolve(kind, name, True)
                    for k in ("include", "inherits"):
                        d.pop(k, None)
                    if kind == "process":
                        d.update(config, curr_bed_type="Textured PEI Plate")
                    (p / (kind + ".json")).write_text(json.dumps(d))
                run = subprocess.run(
                    [
                        EXE,
                        "--datadir",
                        str(p / "data"),
                        "--debug",
                        "1",
                        "--load-settings",
                        f"{p}/machine.json;{p}/process.json",
                        "--load-filaments",
                        str(p / "filament.json"),
                        "--slice",
                        "0",
                        "--outputdir",
                        str(p),
                        "--arrange",
                        "1",
                        "--orient",
                        "0",
                        str(MODEL),
                    ],
                    cwd=p,
                    capture_output=True,
                    timeout=120,
                )
                if run.returncode:
                    raise ValueError((run.returncode, run.stderr[-500:], run.stdout[-350:]))
                g = p / "plate_1.gcode"
                doc = slices.inspect(g, budget=True)
                if (
                    doc["errors"]
                    or doc["settings"].get("printer_settings_id") != [names["machine"]]
                    or doc["settings"].get("curr_bed_type") != ["Textured PEI Plate"]
                    or doc["settings"].get("filament_settings_id") != [names["filament"]]
                ):
                    raise ValueError((doc["errors"], doc["settings"].get("filament_settings_id")))
                fields = {}
                paths = set()
                z = None
                feature = ""
                for line in g.read_text(errors="replace").splitlines():
                    if line.startswith("; ") and " = " in line:
                        k, v = line[2:].split(" = ", 1)
                        if k in config:
                            fields[k] = v.strip()
                    if line.startswith("; Z_HEIGHT:"):
                        z = float(line.split(":")[1])
                    if line.startswith("; FEATURE:"):
                        feature = line.split(":")[1].strip().lower()
                    if (
                        "support" in feature
                        and "interface" in feature
                        and line.startswith("G1 ")
                        and " E" in line
                        and (" X" in line or " Y" in line)
                    ):
                        paths.add(z)
                if fields != config or not paths or None in paths:
                    raise ValueError((fields, config, paths))
                rows.append(
                    dict(
                        filament=filament,
                        plate=doc["settings"]["curr_bed_type"][0],
                        settings=fields,
                        interface_z_mm=sorted(paths),
                        nominal_roof_gap_mm=round(16 - max(paths), 4),
                        seconds=doc["seconds"],
                        grams=doc["grams"],
                        sha256=doc["sha256"],
                    )
                )
                print(f"{filament} {gap} mm -> {sorted(paths)}", file=sys.stderr, flush=True)
    print(
        json.dumps(
            dict(
                model_sha256=hashlib.sha256(MODEL.read_bytes()).hexdigest(),
                machine=names["machine"],
                process=names["process"],
                trials=rows,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
