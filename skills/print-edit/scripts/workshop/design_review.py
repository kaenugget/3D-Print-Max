"""Bounded mesh checks and true-scale test cuts. Coordinates are in the original mesh frame."""

import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import inspect_mesh
import numpy as np
import trimesh as tm
from core import bounded, check, hash_file, load, require, save
from surface import FACES


def configure(tool):
    compare = tool("orient")
    compare.add_argument("model", type=Path)
    compare.add_argument("--load-axis", choices=FACES, help="Predominant tensile direction on the model")
    compare.add_argument("--show-face", choices=FACES)
    compare.add_argument("--benchmark-a1", action="store_true")
    compare.add_argument("--material", choices=("pla", "petg", "tpu"), default="pla")
    compare.add_argument("--bed", type=float, nargs=3, default=[256] * 3)
    compare.add_argument("--margin", type=float, default=5)
    compare.add_argument("--angle", type=float, default=45)
    compare.set_defaults(run=compare_prints)
    coupon = tool("coupon")
    coupon.add_argument("model", type=Path)
    target = coupon.add_mutually_exclusive_group(required=True)
    target.add_argument("--bore", type=int, help="One-based round feature from analyze")
    target.add_argument("--box", type=float, nargs=6, metavar=("X0", "Y0", "Z0", "X1", "Y1", "Z1"))
    coupon.add_argument("--margin", type=float, default=3)
    coupon.set_defaults(run=extract)


def access(m):
    shells = m.split(only_watertight=False)
    voids = [
        dict(centre_mm=s.center_mass, volume_mm3=-s.volume)
        for s in shells
        if s.is_watertight and s.volume < 0
    ]
    # A ray to open space is necessary but not sufficient for straight tool access.
    ids = np.flatnonzero(
        (m.face_normals[:, 2] < -0.7071) & (m.triangles_center[:, 2] > m.bounds[0, 2] + 0.01)
    )
    ids = ids[np.argsort(-m.area_faces[ids])[:512]]
    trapped = []
    if len(ids):
        centres = m.triangles_center[ids]
        starts = centres + m.face_normals[ids] * 1e-4
        directions = np.array([[0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]])
        blocked = np.ones(len(ids), bool)
        for axis in directions:
            blocked &= m.ray.intersects_any(starts, np.tile(axis, (len(ids), 1)))
        trapped = centres[blocked].tolist()
    return dict(
        inward_shells=voids,
        undersides_sampled=len(ids),
        blocked_in_five_directions=len(trapped),
        locations_mm=trapped[:16],
        limits="Check these roofs for trapped supports. Inward shells may be intentional voids. Centre rays ignore tool thickness and angled removal.",
    )


def extract(a, out):
    m = load(a.model)
    check(m)
    ref = None
    if a.bore is not None:
        features = inspect_mesh.bores(m)
        require(1 <= a.bore <= len(features), "Select an existing round feature from analyze")
        ref = features[a.bore - 1]
        half = ref["diameter_mm"] / 2 + bounded(a.margin)
        centre = np.array(ref["centre_mm"])
        lo, hi = centre - half, centre + half
        lo[2], hi[2] = m.bounds[:, 2]
    else:
        lo, hi = np.array(a.box).reshape(2, 3)
    require(np.isfinite([lo, hi]).all() and np.all(hi > lo), "Choose ordered, finite crop coordinates")
    lo = np.maximum(lo, m.bounds[0])
    hi = np.minimum(hi, m.bounds[1])
    require(np.all(hi > lo), "Crop misses the model")
    size = hi - lo
    # Avoid a coplanar cutter on any preserved outer boundary.
    cutter = tm.creation.box(extents=size + 2e-5).apply_translation((hi + lo) / 2)
    cut = tm.boolean.intersection([m, cutter], engine="manifold")
    require(len(cut.faces) > 0, "No solid in the selected window")
    check(cut)
    require(cut.volume < m.volume * (1 - 1e-6), "Window contains the entire part")
    require(cut.body_count == 1, "Cut disconnected the sample. Enlarge the window to include the root.")
    offset = -cut.bounds[0].copy()
    cut.apply_translation(offset)
    result = save(out, "coupon", cut)
    reread = load(out / result["file"])
    if ref:
        require(
            any(
                abs(x["diameter_mm"] - ref["diameter_mm"]) < 0.002
                and np.linalg.norm(x["centre_mm"] - np.array(ref["centre_mm"]) - offset) < 0.002
                for x in inspect_mesh.bores(reread)
            ),
            "Opening changed after extraction",
        )
    return dict(
        source_sha256=hash_file(a.model),
        window_mm=[lo, hi],
        translation_mm=offset,
        feature=ref,
        sample=result,
        retained_volume_fraction=cut.volume / m.volume,
        simplified=True,
        limits="Geometry only. Preserve orientation and slicer settings. Compare spring length, roots, walls, infill and mating travel. Cut faces and reduced stiffness can change the result.",
    )


def compare_prints(a, out):
    m = load(a.model)
    check(m)
    require(m.body_count == 1, "Compare a single connected solid")
    if a.benchmark_a1:
        require(a.bed == [256] * 3, "Reference slice uses the A1 bed")
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "print-send/scripts"))
        import prepare
    rows = inspect_mesh.directions(m, a)
    candidates = []
    for row in rows:
        up = row["up"]
        row["across_layers"] = bool(a.load_axis and a.load_axis[-1] == up[-1]) if a.load_axis else None
        row["show_face"] = (
            ("up" if up == a.show_face else "down" if up[-1] == a.show_face[-1] else "side")
            if a.show_face
            else None
        )
        if not row["fits"]:
            continue
        sub = out / up
        sub.mkdir()
        part = inspect_mesh.oriented(m, row)
        row["sample"] = save(sub, "part", part)
        if a.benchmark_a1:
            try:
                result = prepare.recipe(
                    Namespace(material=a.material, wall_generator=None, seam=None),
                    sub / "part.stl",
                    sub,
                    "normal",
                )
                info = result["slice"]
                require(info["seconds"] and info["grams"], "Missing estimate")
                row.update(
                    seconds=info["seconds"],
                    grams=info["grams"],
                    support_layers=len(info["support_layers"]),
                    support_filament_mm=round(
                        sum(
                            mm
                            for features in info["labelled_extrusion_mm"].values()
                            for label, mm in features.items()
                            if "support" in label.lower()
                        ),
                        3,
                    ),
                    slice_sha256=info["sha256"],
                )
            except (ValueError, OSError, subprocess.SubprocessError) as e:
                row["unassessed"] = str(e)
                continue
        candidates.append(row)
    # Prioritize stability, tensile direction and requested finish. Use cost to break ties.
    candidates.sort(
        key=lambda r: (
            r["stability_risk"],
            bool(r["across_layers"]),
            {None: 0, "up": 0, "side": 1, "down": 2}[r["show_face"]],
            r.get("seconds", r["score"]),
            r.get("support_filament_mm", 0),
            r.get("grams", 0),
        )
    )
    return dict(
        source_sha256=hash_file(a.model),
        orientations=rows,
        ranking=[r["up"] for r in candidates],
        holds=[] if candidates else ["no-assessed-orientation"],
        limits="Principal axes. Stability, tensile direction and show face precede time. Strength and scarring are heuristics. Without --benchmark-a1, overhang scores are geometric estimates. A1 uses 0.4 mm factory profiles, automatic normal supports and slicer estimates only.",
    )
