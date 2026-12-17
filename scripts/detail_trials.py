"""Slice the workshop references locally with stock Bambu Studio. Never send a job."""

import argparse
import hashlib
import json
import math
import plistlib
import sys
from collections import defaultdict
from pathlib import Path

from filament_trials import EXE, ROOT, profiles, slice_sample, slices

KITS = ROOT / "examples/workshop"
WIDTHS = (0.20, 0.25, 0.30, 0.35, 0.40, 0.50, 0.60, 0.80, 1.00)
TESTS = {
    "linework": [{"wall_generator": mode} for mode in ("classic", "arachne")],
    "contour": [{"layer_height": h} for h in ("0.2", "0.12")],
    "seam": [slices.SEAMS[mode] for mode in ("aligned", "scarf")],
    "support-channel": [{"support_top_z_distance": z} for z in ("0.2", "0.24", "0.28")],
    "dimensions": [{}],
}
MECHANISMS = ("turn-button", "nut-trap", "keyhole", "cable-clip")


class Interface:
    def __init__(self):
        self.heights = set()

    def layer(self, z):
        pass

    def move(self, feature, tool, chords, width, z):
        if feature.lower() == "support interface":
            if not chords:
                raise ValueError("Unknown support motion")
            self.heights.add(z)


class StrokePlot:
    """Draw actual nominal beads on the second raised layer, with no machine commands."""

    def __init__(self):
        self.paths = []

    def layer(self, z):
        pass

    def move(self, feature, tool, chords, width, z):
        if z == 1.6:
            for (x1, y1), (x2, y2) in chords:
                self.paths.append(
                    f'<path d="M{x1 - 100:.4f},{126 - y1:.4f} L{x2 - 100:.4f},{126 - y2:.4f}" stroke-width="{width:g}"/>'
                )

    def group(self, y):
        if not self.paths:
            raise ValueError("Missing raised paths")
        return (
            f'<g transform="translate(152 {y}) scale(12)" stroke="#006d65" stroke-linecap="round">'
            + "".join(self.paths)
            + "</g>"
        )


def plot(destination, plots):
    elements = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="840" height="376" viewBox="0 0 840 376">',
        "<title>Raised strokes at Z 1.60 mm on the A1, Generic PLA</title>",
        '<rect width="840" height="376" fill="#f5f8fa"/>',
        '<g font-family="Arial,sans-serif" font-size="19" fill="#153047">',
        '<text x="18" y="33" font-weight="bold">Width (mm)</text>',
    ]
    for i, w in enumerate(WIDTHS):
        x = 216 + i * 72
        elements.append(f'<text x="{x}" y="33" text-anchor="middle">{w:.2f}</text>')
    for i, (label, y) in enumerate((("Classic", 62), ("Arachne", 220))):
        elements.extend(
            [
                f'<text x="18" y="{y + 65}" font-weight="bold">{label}</text>',
                f'<rect x="178" y="{y - 12}" width="652" height="144" fill="white"/>',
            ]
        )
        for j in range(9):
            elements.append(
                f'<rect x="{184 + 72 * j}" y="{y - 8}" width="64" height="136" rx="5" fill="#e8eff3"/>'
            )
        elements.append(plots[i].group(y))
    elements.append("</g></svg>")
    with destination.open("x", encoding="utf-8") as dest:
        dest.write("\n".join(elements) + "\n")


def stroke_points():
    # Bambu Studio arranges the lone 56 x 28 card on the A1 bed centre.
    # Check translation and the clipped corner before interpreting the probes.
    points = [
        {"xy": p, "samples": [], "mark": mark}
        for p, mark in (
            ((101, 115), "cut"),
            ((101, 141), "solid"),
            ((155, 115), "solid"),
            ((155, 141), "solid"),
            ((128, 114.15), "solid"),
            ((128, 113.85), "cut"),
            ((100.15, 128), "solid"),
            ((99.85, 128), "cut"),
        )
    ]
    for i, w in enumerate(WIDTHS):
        for mark, y in (("raised", 116), ("engraved", 130)):
            for dx, dy in [(0, 2), (0, 5), (0, 8), (1.2, w / 2), (2.3, w / 2)]:
                points.append(
                    {"xy": (104 + 6 * i + dx, y + dy), "samples": [], "mark": mark, "width": w}
                )
                # An empty centre without plastic to either side could be a missing section.
                if mark == "engraved":
                    for offset in (-1.1, 1.1):
                        a, b = (offset, 0) if dx == 0 else (0, offset)
                        points.append(
                            {"xy": (104 + 6 * i + dx + a, y + dy + b), "samples": [], "mark": "flank"}
                        )
    return points


def read_strokes(points):
    counts = defaultdict(lambda: defaultdict(int))
    for p in points:
        mark = p["mark"]
        target = {
            "solid": (0.4,),
            "cut": (0.4,),
            "raised": (1.4, 1.6, 1.8),
            "engraved": (0.8, 1.0, 1.2),
            "flank": (1.2,),
        }[mark]
        steps = [s for s in p["samples"] if any(math.isclose(s["z"], z, abs_tol=1e-5) for z in target)]
        if len(steps) != len(target) or any(s.get("unknown") or s["tools"] - {1} for s in steps):
            raise ValueError("Unassessed layer or tool")
        if mark == "flank":
            if not steps[0]["tools"]:
                raise ValueError(("Unverified groove wall", p["xy"]))
        elif mark in ("solid", "cut"):
            if bool(steps[0]["tools"]) != (mark == "solid"):
                raise ValueError("Verify orientation and registration on the A1 plate")
        else:
            counts[mark][p["width"]] += sum(bool(s["tools"]) == (mark == "raised") for s in steps)
    return {mark + "_matches": [counts[mark][w] for w in WIDTHS] for mark in ("raised", "engraved")}


def run(catalog, kind, model, material, params, plots):
    settings = {"enable_support": "0", "layer_height": "0.2"}
    if kind == "support-channel":
        settings.update(
            enable_support="1",
            support_type="tree(auto)",
            support_style="tree_strong" if material == "TPU" else "tree_slim",
            support_threshold_angle="35",
            support_interface_top_layers="2",
            support_object_xy_distance="0.35",
            support_on_build_plate_only="1",
        )
    settings.update(params)
    points = stroke_points() if kind == "linework" else None
    interface = Interface() if kind == "support-channel" else None
    drawing = interface
    if points and material == "PLA":
        drawing = StrokePlot()
        plots.append(drawing)
    d = slice_sample(catalog, model, "Generic " + material, settings, drawing=drawing, coverage=points)
    if not d["grams"] or not d["seconds"] or not d["object_layers"]:
        raise ValueError("Missing deposition or estimates")
    row = {
        "file": model.name,
        "filament": "Generic " + material,
        "settings": settings,
        "layers": d["layers"],
        "seconds": d["seconds"],
        "grams": d["grams"],
    }
    if points:
        row.update(read_strokes(points))
    if interface:
        gap = round(12 - max(interface.heights), 4)
        if abs(gap - float(params["support_top_z_distance"])) > 0.001:
            raise ValueError(("Unexpected top gap", gap, settings))
        row["interface_z_mm"] = sorted(interface.heights)
        row["roof_gap_mm"] = gap
    if kind == "seam":
        row["rising_outer_wall_layers"] = len(d["rising_outer_wall_layers"])
        if bool(row["rising_outer_wall_layers"]) != (params["seam_slope_type"] == "external"):
            raise ValueError(("Inspect the seam paths", row))
    if kind == "contour":
        row["layer_steps"] = d["layer_steps"]
        if any(
            abs(row["layer_steps"][k] - float(settings["layer_height"])) > 0.001
            for k in ("min_mm", "max_mm")
        ):
            raise ValueError(("Inspect actual layer increments", row))
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plot", type=Path, help="Optional new SVG path for the PLA stroke comparison")
    args = parser.parse_args()
    plots = []
    catalog = profiles.Catalog()
    catalog.system = EXE.parents[1] / "Resources/profiles/BBL"
    version = plistlib.loads((EXE.parents[1] / "Info.plist").read_bytes())["CFBundleShortVersionString"]
    report = {
        "studio": version,
        "machine": "Bambu Lab A1 0.4 nozzle",
        "process": "0.20mm Standard @BBL A1",
        "plate": "Textured PEI Plate",
        "physical_test": "pending",
        "scope": "Factory CLI, each file alone with the listed overrides. Verify your actual slice and cooled result.",
        "samples": {},
    }
    for kind in (*TESTS, *MECHANISMS):
        kit = {"files": {}, "trials": []}
        report["samples"][kind] = kit
        if kind == "linework":
            kit["widths_mm"] = WIDTHS
            kit["measure"] = (
                "Matches out of 15 per width. Five centre points on the two legs at three heights. "
                "Raised needs nominal deposited material, engraved needs an empty centre. "
                "Samples cannot prove continuous coverage, width, legibility or colour depth."
            )
        for model in sorted((KITS / kind).glob("*.stl")):
            kit["files"][model.name] = hashlib.sha256(model.read_bytes()).hexdigest()
            for material in ("PLA", "PETG", "TPU") if kind in TESTS else ("PLA",):
                for params in TESTS.get(kind, [{}]):
                    row = run(catalog, kind, model, material, params, plots)
                    kit["trials"].append(row)
                    print(
                        model.name,
                        material,
                        params,
                        row["layers"],
                        row.get("raised_matches", ""),
                        row.get("engraved_matches", ""),
                        file=sys.stderr,
                        flush=True,
                    )
        if not kit["files"]:
            raise ValueError(f"Missing kit {kind}")
    if args.plot:
        plot(args.plot, plots)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
