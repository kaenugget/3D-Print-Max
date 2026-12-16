"""An offline walkthrough that measures a deliberately flawed synthetic slice twice."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import profiles
import slices


def configure(sub):
    p = sub.add_parser("demo", help="Catch two coaster mistakes and measure the correction offline")
    p.add_argument("--json", action="store_true")
    p.add_argument("--proofs", type=Path, help="Create before and after proof sheets with the workshop")


def fixture(out, fixed=False):
    lines = [
        "; Synthetic measurement exercise only. Never print.",
        "; total layer number: 3",
        "; model printing time: 2m; total estimated time: 4m",
        "; total filament weight [g] : 1,2",
        "; filament_type = PLA;PLA",
        "; filament_colour = #FFFFFF;#E90091",
        "; LINE_WIDTH: 0.38",
        "M83",
        "M109 S190",
    ]
    regions = []
    for i, (left, right) in enumerate(((2, 16), (21, 35), (40, 54))):
        regions.append(
            {
                "role": f"stroke {i + 1}",
                "slot": "A2",
                "colour": "#E90091",
                "min_mm": 0.36,
                "tool": 1,
                "polygon": [[left - 0.1, 1.9], [right + 0.1, 1.9], [right + 0.1, 11.7], [left - 0.1, 11.7]],
            }
        )
    for layer, z in enumerate((0.2, 0.32, 0.48)):
        lines.extend(["; CHANGE_LAYER", f"; Z_HEIGHT: {z}", "; FEATURE: Top surface"])
        for i, (left, right) in enumerate(((2, 16), (21, 35), (40, 54))):
            lines.append("T1" if fixed or i == 0 or (i == 1 and layer > 0) else "T0")
            for row in range(33):
                y = 2 + row * 0.3
                lines.extend([f"G0 X{left} Y{y:.1f}", f"G1 X{right} Y{y:.1f} E1"])
    (out / "sample.gcode.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "design.json").write_text(json.dumps({"regions": regions}, indent=2), encoding="utf-8")
    return regions


def measure(folder, regions, check):
    points = []
    for item in regions:
        start, _, end, _ = item["polygon"]
        points.append(
            {
                "role": item["role"],
                "xy": [(a + b) / 2 for a, b in zip(start, end)],
                "top": 0.48,
                "expected_slot": item["slot"],
                "expected_colour": profiles.colour(item["colour"]),
                "min_mm": item["min_mm"],
                "samples": [],
            }
        )
    plate = slices.inspect(folder / "sample.gcode.txt", coverage=points)
    routes = {
        str(i): {"slot": f"A{i + 1}", "colour": col, "slice_colour": observed}
        for i, (observed, col) in enumerate(zip(plate["settings"]["filament_colour"], ["white", "#e90091"]))
    }
    issues = []
    check(points, plate, routes, issues)
    return [
        {
            "stroke": i,
            "status": p["status"],
            "slot": (p.get("observed") or {}).get("slot"),
            "magenta_mm": p.get("depth", {}).get("assigned_mm", 0 if p["status"] == "mismatch" else None),
        }
        for i, p in enumerate(points, 1)
    ]


def run(a, check):
    report = {"exercise": "Synthetic coaster artwork", "target_mm": 0.36}
    if a.proofs:
        if a.proofs.exists() or a.proofs.is_symlink():
            raise ValueError("Choose a new folder for the proof sheets")
        a.proofs.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=a.proofs.parent if a.proofs else None) as tmp:
        folder = Path(tmp)
        for stage, expected in (("before", ["match", "thin", "mismatch"]), ("after", ["match"] * 3)):
            regions = fixture(folder, fixed=(stage == "after"))
            report[stage] = measure(folder, regions, check)
            if [p["status"] for p in report[stage]] != expected:
                raise ValueError(f"Unexpected results on the {stage} slice. Check this installation.")
            if a.proofs:
                out = folder / "proofs" / stage
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(Path(__file__).with_name("printmax.py")),
                        "proof",
                        str(folder / "sample.gcode.txt"),
                        "--design",
                        str(folder / "design.json"),
                        "--out",
                        str(out),
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                if proc.returncode != (2 if stage == "before" else 0) or not (out / "proof.png").exists():
                    raise ValueError(
                        "Unable to generate proof sheets. Check printmax doctor --require workshop."
                    )
                # Remove the ephemeral command paths from the walkthrough export.
                path = out / "report.json"
                proof = json.loads(path.read_text(encoding="utf-8"))
                proof.pop("command", None)
                path.write_text(json.dumps(proof, indent=2), encoding="utf-8")
        if a.proofs:
            (folder / "proofs").rename(a.proofs)
    if a.json:
        print(json.dumps(report, indent=2))
        return 0
    print("3D PRINT MAX    /    First check    /    Synthetic example\n")
    print("1   Before printing 80 coasters, check one logo.")
    print("    Each stroke needs at least 0.36 mm of magenta from A2. A1 is white.\n")
    print("2   The sliced design needs two fixes.")
    print("    Stroke       Colour depth    Slot    Finding")
    for p in report["before"]:
        finding = {"match": "Meets target", "thin": "Too thin", "mismatch": "Wrong spool"}[p["status"]]
        print(f"    {p['stroke']}            {p['magenta_mm']:.2f} mm         {p['slot']}      {finding}")
    print("\n3   Assign stroke 3 to A2. Extend magenta through the bottom layer of stroke 2.")
    values = " / ".join(f"{p['magenta_mm']:.2f}" for p in report["after"])
    print(f"    Rechecked all three strokes on A2, in mm    {values}")
    if a.proofs:
        print(f"    Open the before and after proof.png files in {a.proofs}")
    print("\nYour turn    Try one cooled swatch over your real backing to check opacity.")
    print("Ask your agent to check your original design against a sliced plate before printing.")
    return 0
