"""Isolated factory benchmark. No user presets, device calls or printable G-code delivery."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from core import require
from inspect_mesh import oriented


def names_for(a):
    ref = a.reference
    return dict(
        machine=ref["machine"],
        process=ref["factory_process"]["name"],
        filament=ref["factory_filament"]["name"],
    )


def compare(mesh, choices, a):
    import prepare

    a.wall_generator = a.seam = None
    tests = []
    with tempfile.TemporaryDirectory(prefix="printmax-compare-") as tmp:
        for orientation in choices:
            root = Path(tmp) / orientation["up"]
            root.mkdir()
            stl = root / "trial.stl"
            oriented(mesh, orientation).export(stl)
            for support in ("normal", "tree"):
                entry = dict(up=orientation["up"], support=support + "(auto)")
                tests.append(entry)
                try:
                    info = prepare.recipe(a, stl, root, support)["slice"]
                    entry.update(finish_review=info["foundations"]["finish_review"],
                                 longest_span_mm=info["foundations"]["longest_span_mm"],
                                 stability=info["footprint"]["stability"], grams=info["grams"], seconds=info["seconds"], slice_sha256=info["sha256"])
                except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
                    entry["unassessed"] = str(exc)
    valid = [t for t in tests if "grams" in t]
    require(valid, "No verified slices. Check Bambu Studio, installed profiles and bed size.")
    best = min(valid, key=lambda t: (bool(t["stability"]), t["finish_review"], t["longest_span_mm"], t["grams"], t["seconds"]))
    return dict(
        next(r for r in choices if r["up"] == best["up"]),
        benchmark=dict(
            selected=best,
            trials=tests,
            factory=names_for(a),
            scope="Single-item factory comparison by stability risk, bridge review, span, grams and time. Both automatic support styles enabled separately. Reapply selected settings and re-slice the packed plate.",
        ),
    )


def verify_swatch(folder, a, trials, top):
    """Slice a disposable two-filament reference and sample actual assigned depths."""
    from types import SimpleNamespace

    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "print-send/scripts"))
    import hardware
    import slices

    exe = Path(
        os.environ.get("BAMBU_STUDIO_BIN", "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")
    )
    names = names_for(a)
    cat = hardware.catalog_for(names["machine"], factory_only=True)
    width, depth, _ = a.reference["factory_machine"]["build_volume_mm"]
    require(width >= 100 and depth >= 100, "Check room for both swatch and tower")
    with tempfile.TemporaryDirectory(prefix="printmax-swatch-") as tmp:
        root = Path(tmp)
        for kind, name in names.items():
            data, _ = cat.resolve(kind, name, True)
            data.pop("include", None)
            data.pop("inherits", None)
            if kind == "process":
                data.update(
                    enable_support="0",
                    curr_bed_type=a.reference["bed_type"],
                    support_type="tree(auto)",
                    layer_height=str(a.layer),
                    initial_layer_print_height=str(a.first),
                    bottom_shell_layers=str(round((top - a.first) / a.layer) + 1),
                    sparse_infill_density="60%",
                    sparse_infill_pattern="rectilinear",
                    filament_colour=["#000000", "#FFFFFF"],
                    filament_map=["1", "1"],
                    filament_map_2=["0", "0"],
                    filament_nozzle_map=["0", "0"],
                    flush_volumes_matrix=["0", "300", "300", "0"],
                    wipe_tower_x=[str(round(width * 0.2, 2))],
                    wipe_tower_y=[str(round(depth * 0.6, 2))],
                )
            (root / (kind + ".json")).write_text(json.dumps(data))
        p = subprocess.run(
            [
                str(exe),
                "--datadir",
                str(root / "data"),
                "--debug",
                "1",
                "--load-settings",
                f"{root}/machine.json;{root}/process.json",
                "--load-filaments",
                f"{root}/filament.json;{root}/filament.json",
                "--slice",
                "0",
                "--outputdir",
                str(root),
                "--arrange",
                "1",
                "--orient",
                "0",
                str((folder / "colour.3mf").resolve()),
            ],
            capture_output=True,
            cwd=root,
            env=dict(os.environ, HOME=tmp, CFFIXED_USER_HOME=tmp),
            timeout=120,
        )
        require(
            p.returncode == 0 and json.loads((root / "result.json").read_text())["return_code"] == 0,
            "Studio could not verify this slice. Check layer heights and profile.",
        )
        info = slices.inspect(root / "plate_1.gcode")
        expected = dict(
            printer_settings_id=names["machine"],
            print_settings_id=names["process"],
            nozzle_diameter=f"{a.nozzle:g}",
            layer_height=f"{a.layer:g}",
            initial_layer_print_height=f"{a.first:g}",
            curr_bed_type=a.reference["bed_type"],
        )
        require(
            not info["errors"]
            and all(info["settings"].get(k) == [v] for k, v in expected.items())
            and info["settings"].get("filament_settings_id") == [names["filament"]] * 2,
            "Swatch settings or toolpaths unverified. Inspect both tools in Studio.",
        )
        report = slices.coverage_depth(
            SimpleNamespace(
                file=root / "plate_1.gcode",
                plate=1,
                xy=[[width / 2 + dx, depth / 2] for dx in (-20, 0, 20)],
                filament=2,
                top=top,
                min_mm=trials[0]["colour_depth_mm"],
            )
        )
        for point, trial in zip(report["points"], trials):
            require(
                point.get("layers") == trial["colour_layers"]
                and not point.get("base_unknown")
                and abs(point["assigned_mm"] - trial["colour_depth_mm"]) < 0.0001,
                "Unexpected sliced coverage. Check the assigned tools, heights and centred placement.",
            )
        return dict(factory=names_for(a), coverage=report)
