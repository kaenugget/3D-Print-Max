"""Local Studio experiments for a single rigid print-in-place assembly."""

import base64
import cv2
import shutil
import copy
import html
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

import numpy as np
import in_place
import geometry
import slices
from core import encode
from core import require, hash_file

ROOT = "3D/3dmodel.model"
CONFIG = "Metadata/project_settings.config"
ROTATIONS = {
    "turn": np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]]),
    "side-x": np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]),
    "side-y": np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]]),
}


def rotate(root, points, spec, shells, matrix):
    # Row vectors, plate-centred in XY and seated at Z=0.
    rotated = points @ matrix
    offset = (points.max(0) + points.min(0) - rotated.max(0) - rotated.min(0)) / 2
    offset[2] = -rotated[:, 2].min()
    items = list(re.finditer(rb'<item\s[^>]*?\btransform="([^"]+)"', root))
    require(len(items) == 1, "Need one explicit build transform")
    match = items[0]
    transform = np.array(list(map(float, match[1].split()))).reshape(4, 3) @ matrix
    transform[3] += offset
    payload = " ".join(map(str, transform.flatten())).encode()
    bounds = []
    for shell in shells:
        b = np.array(shell["bounds_mm"]) @ matrix + offset
        bounds.append((b.min(0).tolist(), b.max(0).tolist()))
    require(len(set(map(str, bounds))) == len(bounds), "Ambiguous shell ordering")
    ids = {
        old + 1: new + 1
        for new, old in enumerate(sorted(range(len(bounds)), key=bounds.__getitem__))
    }
    for row in spec["joints"]:
        row["moving"] = ids[row["moving"]]
        for field in ("axis", "pivot_from_center_mm"):
            if field in row:
                row[field] = (row[field] @ matrix).tolist()
        for probe in row.get("capture", []):
            probe["against"] = ids[probe["against"]]
            probe["offset_mm"] = (probe["offset_mm"] @ matrix).tolist()
    return root[: match.start(1)] + payload + root[match.end(1) :], rotated + offset


def paint(xml, triangles, zones):
    # Bambu's unsplit support blocker facet is hex 8.
    normals = np.cross(
        triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
    )
    mask = np.zeros(len(triangles), dtype=bool)
    for low, high in zones:
        mask |= (
            (triangles.max(1) >= low - 0.5) & (triangles.min(1) <= high + 0.5)
        ).all(1)
    mask &= (normals[:, 2] < 0) & (triangles[:, :, 2].max(1) > 0.01)
    require(mask.any(), "No eligible underside in joint region")
    tags = list(re.finditer(rb"<triangle\s[^>]*?/>", xml))
    require(
        len(tags) == len(mask) and b"paint_supports" not in xml,
        "Cannot replace existing paint",
    )
    pieces = []
    start = 0
    for i in np.flatnonzero(mask):
        pos = tags[i].end() - 2
        pieces.extend([xml[start:pos], b' paint_supports="8"'])
        start = pos
    return b"".join([*pieces, xml[start:]]), int(mask.sum())


def make(a, dest, name, shells):
    parts = list(geometry.parts(a.model))
    require(len(parts) == 1, "Save the assembly as one mesh containing separate shells")
    _, points, faces = parts[0]
    points = np.asarray(points)
    spec = json.loads(a.spec.read_text())
    changes = {}
    with zipfile.ZipFile(a.model) as src:
        names = src.namelist()
        require(
            len(names) == len(set(names))
            and CONFIG in names
            and not any(".gcode" in n.lower() for n in names),
            "Need an unsliced Studio project",
        )
        require(
            sum(f.file_size for f in src.infolist()) <= 250000000,
            "Project too large for trials",
        )
        cfg = json.loads(src.read(CONFIG))
        delta = {"enable_support": "0"}
        if name in ("turn", "outer-brim", "turn-brim"):
            delta = {}
        if name in ("outer-brim", "turn-brim"):
            delta.update(brim_type="outer_only", brim_width="5")
        if name == "no-brim":
            delta = {"brim_type": "no_brim"}
        if name in ROTATIONS or name == "turn-brim":
            changes[ROOT], points = rotate(
                src.read(ROOT),
                points,
                spec,
                shells,
                ROTATIONS["turn" if name == "turn-brim" else name],
            )
        if name == "blockers":
            meshes = [n for n in names if n.endswith(".model") and n != ROOT]
            require(len(meshes) == 1, "Need one Studio mesh file for support painting")
            zones = [
                np.array(shells[j["moving"] - 1]["bounds_mm"]) for j in spec["joints"]
            ]
            changes[meshes[0]], count = paint(src.read(meshes[0]), points[faces], zones)
            delta = {"enable_support": "1", "support_type": "normal(auto)"}
        if name == "bridge":
            speeds = cfg["bridge_speed"]
            slower = lambda v: str(round(float(v) * 0.75, 3))
            delta.update(
                bridge_speed=[slower(v) for v in speeds]
                if isinstance(speeds, list)
                else slower(speeds),
                thick_bridges="1",
            )
        cfg.update(delta)
        changes[CONFIG] = json.dumps(cfg).encode()
        with zipfile.ZipFile(dest.model, "x", zipfile.ZIP_DEFLATED) as out:
            for key in names:
                out.writestr(key, changes[key] if key in changes else src.read(key))
    _, saved, indices = next(geometry.parts(dest.model))
    require(
        indices == faces and np.allclose(points, saved, atol=1e-6, rtol=0),
        "Trial geometry drift",
    )
    dest.spec.write_text(json.dumps(spec, indent=2))
    return dict(settings=delta, blocked_facets=count if name == "blockers" else 0)


def reslice(dest):
    exe = os.environ.get(
        "BAMBU_STUDIO_BIN", "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"
    )
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        subprocess.run(
            [
                exe,
                "--datadir",
                base / "data",
                "--debug",
                "1",
                "--outputdir",
                base,
                "--orient",
                "0",
                "--arrange",
                "0",
                "--slice",
                "0",
                "--export-3mf",
                "trial.3mf",
                dest.model.resolve(),
            ],
            cwd=tmp,
            timeout=120,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
            env=dict(os.environ, HOME=tmp, CFFIXED_USER_HOME=tmp),
        )
        require(
            json.loads((base / "result.json").read_text())["return_code"] == 0,
            "Studio failed",
        )
        shutil.copyfile(base / "trial.3mf", dest.slice)


class Projection:
    """Front elevation with support highlighted through the model."""

    def __init__(self, shells):
        bounds = np.asarray([shell["bounds_mm"] for shell in shells])
        low, high = bounds[:, 0].min(0), bounds[:, 1].max(0)
        self.scale = min(560 / (high[0] - low[0]), 270 / (high[2] - low[2]))
        self.cx = (low[0] + high[0]) / 2
        self.parts = np.zeros((300, 600), np.uint8)
        self.support = self.parts.copy()
        self.brim = self.parts.copy()
        self.bridge = self.parts.copy()

    def layer(self, z):
        self.y = round(285 - z * self.scale)

    def move(self, feature, tool, chords, width, z):
        label = (feature or "").lower()
        target = next(
            (
                plane
                for key, plane in (
                    ("support", self.support),
                    ("brim", self.brim),
                    ("bridge", self.bridge),
                )
                if key in label
            ),
            self.parts,
        )
        for (x, _), (u, _) in chords or []:
            a, b = [round(300 + (v - self.cx) * self.scale) for v in (x, u)]
            cv2.line(
                target,
                (a, self.y),
                (b, self.y),
                255,
                max(1, round((width or 0.1) * self.scale)),
            )

    def save(self, path):
        img = np.full((300, 600, 3), 245, np.uint8)
        img[self.parts > 0] = [125, 123, 18]
        img[self.bridge > 0] = [190, 86, 23]
        img[self.brim > 0] = [175, 58, 137]
        img[self.support > 0] = [10, 100, 230]
        path.write_bytes(cv2.imencode(".png", img)[1].tobytes())


def describe(name, path, out, report, edits=None):
    image = Projection(report["shells"])
    info = slices.inspect(path, drawing=image)
    require(info["sha256"] == report["deposited"]["gcode_sha256"], "Slice changed")
    if edits:
        for key, value in edits["settings"].items():
            expected = value if isinstance(value, list) else [value]
            require(
                info["settings"].get(key) == expected, "Slice did not confirm " + key
            )
    image.save(out / "paths.png")
    return dict(
        name=name,
        holds=list(report["holds"]),
        stability=info["footprint"]["stability"],
        profile={
            k: info["settings"].get(k)
            for k in (
                "printer_settings_id",
                "filament_settings_id",
                "nozzle_diameter",
                "layer_height",
                "initial_layer_print_height",
                "wall_loops",
                "filament_colour",
            )
        },
        seconds=info["seconds"],
        grams=info["grams"],
        support=report["deposited"]["support_access"],
        events=report["deposited"]["first_events"],
        slice_sha256=hash_file(path),
    )


def compare(a, folder, report):
    base = folder / "original"
    base.mkdir()
    rows = [describe("original", a.slice, base, report)]
    original = [hash_file(p) for p in (a.model, a.spec, a.slice)]
    names = ["blockers", "unsupported", "bridge", "side-x", "side-y"]
    if rows[0]["stability"]:
        names = ["outer-brim"] + (
            names if set(report["holds"]) - {"stability-review-required"} else []
        )
        if any(r["turn_90"] for r in rows[0]["stability"]):
            names += ["turn", "turn-brim"]
    if "in-place-brim-near-joint" in report["holds"]:
        names.insert(0, "no-brim")
    for name in names:
        out = folder / name
        out.mkdir()
        trial = copy.copy(a)
        trial.model, trial.spec, trial.slice = (
            out / "project.3mf",
            out / "joint.json",
            out / "slice.gcode.3mf",
        )
        trial.correct = False
        try:
            edits = make(a, trial, name, report["shells"])
            reslice(trial)
            result = in_place.run(trial, out)
            (out / "report.json").write_text(encode(result))
            row = dict(**describe(name, trial.slice, out, result, edits), **edits)
            if row["profile"] != rows[0]["profile"] or not all(row["profile"].values()):
                row["holds"].append("profile-unverified")
            if row["stability"]:
                row["holds"].append("stability-review-required")
            rows.append(row)
        except (
            ValueError,
            KeyError,
            TypeError,
            RuntimeError,
            OSError,
            subprocess.SubprocessError,
            zipfile.BadZipFile,
        ) as exc:
            rows.append(dict(name=name, holds=["trial-unverified"], error=str(exc)))
    require(
        original == [hash_file(p) for p in (a.model, a.spec, a.slice)], "Inputs changed"
    )
    viable = [r for r in rows[1:] if not r["holds"] and not r["support"]["layers"]]
    best = min(
        viable,
        key=lambda r: (r["name"] in ROTATIONS, r["seconds"] or float("inf")),
        default=None,
    )
    advice = (
        "Open the proposed copy in Studio. Verify settings, adhesion, bridges and travel. "
        "Re-export, repeat full preflight and cool one sample."
        if best
        else "Keep on hold. Split the captive roof for assembly or chamfer its underside and "
        "shorten the unsupported span. Provide a removal slot outside the motion envelope."
    )
    if not any("support" in r for r in rows[1:]):
        advice = "Keep on hold. No trial was verified. Check Studio availability and the project format before changing geometry."
    elif not best and any("gap" in h or "fused" in h for h in report["holds"]):
        advice = "Keep on hold. Increase separation at the tightest measured point, relieve the first layer and verify that the stops still retain the moving part."
    if rows[0]["stability"] and not best:
        advice = "Inspect stability before retrying. Keep any brim outside moving gaps. If it reaches the joint, try removable tabs on exposed fixed edges and recheck the new slice."
    if best:
        advice = f"Review {best['name']} first. " + advice
    titles = {
        "original": "Original slice",
        "turn": "Quarter-turn on bed",
        "turn-brim": "Quarter-turn and outer brim",
        "outer-brim": "Outer brim",
        "blockers": "Block joint supports",
        "unsupported": "Supports off",
        "bridge": "Slower, thicker bridges",
        "side-x": "Rotate 90° around X",
        "side-y": "Rotate 90° around Y",
        "no-brim": "Remove brim",
    }
    panels = []
    for row in rows:
        name = row["name"]
        img = ""
        if "support" in row:
            src = base64.b64encode((folder / name / "paths.png").read_bytes()).decode(
                "ascii"
            )
            img = f'<img alt="{name} path elevation" src="data:image/png;base64,{src}">'
        access = row.get("support")
        if access:
            note = (
                f"{access['layers']} support layers · {access['blocked']}/{access['samples']} blocked probes"
                if access["layers"]
                else "No support paths"
            )
        else:
            note = "Unable to verify this trial. See report.json."
        reasons = [x.removeprefix("in-place-").replace("-", " ") for x in row["holds"]]
        label = (
            "Review first"
            if row is best
            else ("Held" if reasons else "Inspect manually")
        )
        panels.append(
            f"<section><b>{titles[name]}</b>{img}<small>{note}</small><p>{label} · {html.escape(', '.join(reasons) or 'Full preflight required')}</p></section>"
        )
    style = """body{font:14px/1.45 system-ui;color:var(--foreground,#173f41);margin:0 auto;max-width:1040px}
    main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,275px),1fr));gap:12px}
    section{padding:12px;border:1px solid #d1dede;border-radius:12px}
    img{display:block;width:100%;margin:10px 0;border-radius:6px}
    p{margin:6px 0;color:var(--foreground,#8d4309)}small{color:var(--foreground,#476162)}"""
    (folder / "compare.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Joint trials</title><style>'
        + style
        + "</style><h2>Joint trials</h2>Front views · Orange support, blue bridges and purple brims shown through teal parts · Each view fits its own scale<p>"
        + advice
        + "</p><main>"
        + "".join(panels)
        + "</main>",
        encoding="utf-8",
    )
    return dict(
        trials=rows,
        recommendation=best["name"] if best else None,
        comparison="compare.html",
        next_step=advice,
        approval=None,
    )
