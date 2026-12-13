"""Isolated factory benchmark. No user presets, device calls or printable G-code delivery."""

import json, os, sys, subprocess, tempfile
from pathlib import Path
from core import require
from inspect_mesh import oriented


def compare(mesh, choices):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "print-send/scripts"))
    import profiles, slices

    exe = Path(os.environ.get("BAMBU_STUDIO_BIN", "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"))
    cat = profiles.Catalog()
    cat.system = exe.parents[1] / "Resources/profiles/BBL"
    names = {
        "process": "0.20mm Standard @BBL A1",
        "machine": "Bambu Lab A1 0.4 nozzle",
        "filament": "Generic PLA @BBL A1",
    }
    tests = []
    with tempfile.TemporaryDirectory(prefix="printmax-compare-") as tmp:
        root = Path(tmp)
        for kind, name in names.items():
            data, _ = cat.resolve(kind, name, True)
            data.pop("include", None)
            data.pop("inherits", None)
            if kind == "process":
                process = data
            (root / (kind + ".json")).write_text(json.dumps(data))
        for orientation in choices:
            part = oriented(mesh, orientation)
            if max(part.extents) > 246:
                continue
            part.export(root / "trial.stl")
            for support in ("normal(auto)", "tree(auto)"):
                process.update(enable_support="1", support_type=support)
                (root / "process.json").write_text(json.dumps(process))
                entry = dict(up=orientation["up"], support=support)
                folder = root / str(len(tests))
                folder.mkdir()
                tests.append(entry)
                try:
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
                            str(root / "filament.json"),
                            "--slice",
                            "0",
                            "--outputdir",
                            str(folder),
                            "--arrange",
                            "1",
                            "--orient",
                            "0",
                            str(root / "trial.stl"),
                        ],
                        cwd=folder,
                        capture_output=True,
                        timeout=120,
                    )
                    require(
                        p.returncode == 0
                        and json.loads((folder / "result.json").read_text())["return_code"] == 0,
                        "Slice failed",
                    )
                    g = folder / "plate_1.gcode"
                    with g.open(errors="replace") as f:
                        settings = {
                            line[2:].split(" = ", 1)[0]: line.strip().split(" = ", 1)[1]
                            for line in f
                            if line.startswith(("; support_type = ", "; enable_support = "))
                        }
                    info = slices.inspect(g, budget=True)
                    require(
                        settings.get("enable_support") == "1"
                        and settings.get("support_type") == support
                        and info["settings"].get("printer_settings_id") == [names["machine"]],
                        "Profile or support mismatch",
                    )
                    require(
                        not info["errors"] and (info["grams"] or 0) > 0 and (info["seconds"] or 0) > 0,
                        "Invalid estimate",
                    )
                    entry.update(grams=info["grams"], seconds=info["seconds"], slice_sha256=info["sha256"])
                except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
                    entry["unassessed"] = str(exc)
    valid = [t for t in tests if "grams" in t]
    require(valid, "No verified A1 slices. Check Bambu Studio, installed profiles and bed size.")
    best = min(valid, key=lambda t: (t["grams"], t["seconds"]))
    return dict(
        next(r for r in choices if r["up"] == best["up"]),
        benchmark=dict(
            selected=best,
            trials=tests,
            factory=names,
            scope="Single-item factory comparison by total grams then time. Both automatic support styles enabled separately. Reapply selected settings and re-slice the packed plate.",
        ),
    )


def verify_swatch(folder, a, trials, top):
    """Slice a disposable two-filament reference and sample actual assigned depths."""
    from types import SimpleNamespace

    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "print-send/scripts"))
    import profiles, slices

    exe = Path(os.environ.get("BAMBU_STUDIO_BIN", "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"))
    cat = profiles.Catalog()
    cat.system = exe.parents[1] / "Resources/profiles/BBL"
    names = {
        "process": "0.20mm Standard @BBL A1",
        "machine": "Bambu Lab A1 0.4 nozzle",
        "filament": "Generic PLA @BBL A1",
    }
    with tempfile.TemporaryDirectory(prefix="printmax-swatch-") as tmp:
        root = Path(tmp)
        for kind, name in names.items():
            data, _ = cat.resolve(kind, name, True)
            data.pop("include", None)
            data.pop("inherits", None)
            if kind == "process":
                data.update(
                    enable_support="0",
                    support_type="tree(auto)",
                    layer_height=str(a.layer),
                    initial_layer_print_height=str(a.first),
                    sparse_infill_density="60%",
                    sparse_infill_pattern="rectilinear",
                    filament_colour=["#000000", "#FFFFFF"],
                    filament_map=["1", "1"],
                    filament_map_2=["0", "0"],
                    filament_nozzle_map=["0", "0"],
                    flush_volumes_matrix=["0", "300", "300", "0"],
                    wipe_tower_x=["50"],
                    wipe_tower_y=["150"],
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
            timeout=120,
        )
        require(
            p.returncode == 0 and json.loads((root / "result.json").read_text())["return_code"] == 0,
            "Studio could not verify this slice. Check layer heights and profile.",
        )
        report = slices.coverage_depth(
            SimpleNamespace(
                file=root / "plate_1.gcode",
                plate=1,
                xy=[[108, 128], [128, 128], [148, 128]],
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
        return dict(factory=names, coverage=report)
