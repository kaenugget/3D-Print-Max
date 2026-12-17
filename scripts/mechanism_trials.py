"""Run isolated Bambu Studio slices and inspect selected moving clearances."""

import hashlib
import json
import plistlib
import sys

from filament_trials import EXE, ROOT, profiles, slice_sample

KINDS = "in-place-hinge captive-slider button-release sliding-lock ratchet gears adjustable-hinge gasket leak-cup".split()


def probes(kind):
    # Offsets from the centre of the supplied part's AABB. Verify registration
    # with positive witnesses on both sides of each empty region.
    if kind == "in-place-hinge":
        return [
            (x, y, start, end, filled)
            for side in (-1, 1)
            for x, y, start, end, filled in (
                (0, side * 2.3, 2, 8, True),
                (0, side * 2.825, 2, 8, False),
                (0, side * 3.4, 2, 8, True),
                (0, side * 4.3, 0.2, 0.2, False),
                (0, side * 4.3, 10, 10, False),
                (0, side * 6.2, 0.2, 10, True),
            )
        ]
    if kind == "captive-slider":
        return [
            (0, y, start, end, filled)
            for y, start, end, filled in (
                (-4, 0.2, 0.2, True),
                (-2.95, 0.2, 0.2, False),
                (0, 0.2, 0.2, True),
                (2.95, 0.2, 0.2, False),
                (4, 0.2, 0.2, True),
                (0, 5, 5, True),
                (0, 5.2, 5.6, False),
                (0, 5.8, 5.8, True),
            )
        ]
    return []


def verify(kind, points):
    rows = []
    for (x, y, start, end, filled), point in zip(probes(kind), points, strict=True):
        samples = [s for s in point["samples"] if start - 1e-4 <= s["z"] <= end + 1e-4]
        if len(samples) != round((end - start) / 0.2) + 1 or any(
            s.get("unknown") or bool(s["tools"]) != filled for s in samples
        ):
            raise ValueError(
                (kind, point["xy"], start, end, [(s["z"], s["tools"]) for s in samples])
            )
        rows.append(
            dict(
                offset_xy_mm=[x, y],
                z_mm=[start, end],
                checks=len(samples),
                deposition=filled,
            )
        )
    return rows


def main():
    catalog = profiles.Catalog()
    catalog.system = EXE.parents[1] / "Resources/profiles/BBL"
    version = plistlib.loads((EXE.parents[1] / "Info.plist").read_bytes())[
        "CFBundleShortVersionString"
    ]
    report = dict(
        studio=version,
        machine="Bambu Lab A1 0.4 nozzle",
        process="0.20mm Standard @BBL A1",
        plate="Textured PEI Plate",
        physical_test="pending",
        scope="One original STL per offline slice. Probe positions are relative to the plate centre. Nominal material at selected points cannot prove continuous clearance, movement or sealing.",
        samples={},
    )
    for kind in KINDS:
        kit = report["samples"][kind] = dict(files={}, trials=[])
        for model in sorted((ROOT / "examples/workshop" / kind).glob("*.stl")):
            print(kind, model.name, file=sys.stderr, flush=True)
            kit["files"][model.name] = hashlib.sha256(model.read_bytes()).hexdigest()
            settings = dict(
                enable_support="0",
                layer_height="0.2",
                wall_generator="arachne",
                brim_type="no_brim",
            )
            points = [
                dict(xy=(128 + x, 128 + y), samples=[]) for x, y, *_ in probes(kind)
            ]
            d = slice_sample(catalog, model, "Generic PLA", settings, coverage=points)
            if not d["grams"] or not d["seconds"] or not d["object_layers"]:
                raise ValueError("Missing toolpaths or estimates")
            row = dict(
                file=model.name,
                filament="Generic PLA",
                settings=settings,
                layers=d["layers"],
                seconds=d["seconds"],
                grams=d["grams"],
            )
            if points:
                row["probes"] = verify(kind, points)
            kit["trials"].append(row)
        if not kit["files"]:
            raise ValueError(f"Missing files for {kind}")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
