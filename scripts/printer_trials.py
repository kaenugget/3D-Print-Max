"""Optional offline Studio smoke tests. Keep review packets, never contact a printer."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRIALS = (
    ("A1", "0.4", "pla"),
    ("A1 mini", "0.2", "pla"),
    ("P1S", "0.6", "pla"),
    ("X1C", "0.8", "pla"),
    ("P1P", "0.4", "pla"),
    ("P2S", "0.6", "petg"),
    ("H2S", "0.4", "tpu"),
    ("Prusa MINI", "0.4", "pla"),
    ("Creality Ender-3 V2", "0.4", "pla"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="New results directory")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    env = dict(os.environ, PRINTMAX_HOME=str(out / "profile"), PRINTMAX_STUDIO=str(out / "studio"))
    errors = []
    summary = []
    for i, (model, nozzle, product) in enumerate(TRIALS):
        target = out / f"trial-{i + 1}"
        command = [
            sys.executable,
            "-B",
            str(ROOT / "printmax"),
            "prepare",
            str(ROOT / "examples/workshop/flow-tile/flow-tile.stl"),
            "--material",
            product,
            "--model",
            model,
            "--nozzle",
            nozzle,
            "--out",
            str(target),
            "--upright",
            "--finish",
            "auto",
        ]
        run = subprocess.run(command, env=env, cwd=ROOT, capture_output=True, text=True, timeout=300)
        (out / f"trial-{i + 1}.log").write_text(run.stdout + run.stderr)
        if run.returncode:
            errors.append(model)
            print(model, "hold, see", target.name + ".log", flush=True)
            continue
        report = json.loads((target / "review.json").read_text())
        machine = report["hardware"]
        expected = {"X1C": "Bambu Lab X1 Carbon"}.get(
            model, model if " " in model and model != "A1 mini" else "Bambu Lab " + model
        )
        trial = report["trials"][0]
        if (
            machine["name"] != f"{expected} {nozzle} nozzle"
            or report["cosmetic_review"]["nozzle_mm"] != float(nozzle)
            or trial["slice"]["layers"] != trial["reopened_slice"]["layers"]
            or not trial["slice"]["seconds"]
            or report["holds"]
        ):
            errors.append(model)
            print(model, "hardware or evidence mismatch", flush=True)
        else:
            print(machine["name"], product, trial["slice"]["layers"], "layers", flush=True)
            summary.append(
                dict(
                    machine=machine["name"],
                    material=product,
                    layers=trial["slice"]["layers"],
                    report=f"{target.name}/review.json",
                )
            )
    for model, nozzle in (("A1 mini", "0.2"), ("P1S", "0.6"), ("X1C", "0.8"), ("H2S", "0.4")):
        target = out / f"swatch-{nozzle}"
        command = [
            sys.executable,
            "-B",
            str(ROOT / "printmax"),
            "calibrate",
            "colour",
            "--verify",
            "--target",
            "0.36",
            "--model",
            model,
            "--nozzle",
            nozzle,
            "--out",
            str(target),
        ]
        run = subprocess.run(command, env=env, cwd=ROOT, capture_output=True, text=True, timeout=300)
        (out / f"{target.name}.log").write_text(run.stdout + run.stderr)
        if run.returncode:
            errors.append(target.name)
            continue
        report = json.loads((target / "report.json").read_text())
        points = report["reference_slice"]["coverage"]["points"]
        depths = [p["assigned_mm"] for p in points]
        if (
            len(points) != 3
            or any(p["base_unknown"] or p["surface_filament"] != 2 for p in points)
            or min(depths) < 0.36
            or not depths[0] < depths[1] < depths[2]
        ):
            errors.append(target.name)
        print(model, "assigned depths in mm", depths, flush=True)
        summary.append(
            dict(machine=report["hardware"]["name"], colour_mm=depths, report=f"{target.name}/report.json")
        )
    (out / "summary.json").write_text(
        json.dumps(dict(offline_only=True, results=summary, unverified=errors), indent=2)
    )
    if errors:
        raise SystemExit("Unverified: " + ", ".join(errors))


if __name__ == "__main__":
    main()
