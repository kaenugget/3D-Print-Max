"""Saved-file workflows, isolated in the pinned geometry environment."""

from pathlib import Path
import json
import zipfile
import hashlib
import re
import math
import numpy as np
import trimesh as tm
from core import require, load, check, hash_file, bounded


def configure(tool):
    p = tool("recover")
    p.add_argument("spec", type=Path)
    import printer_options
    printer_options.configure(p)
    p.add_argument("--bed", nargs=3, type=float)
    p.add_argument("--spacing", type=float, default=6)
    p.set_defaults(
        run=recover,
        upright=True,
        surface=False,
        benchmark_a1=False,
        benchmark=False,
        show_face=None,
        angle=45,
        margin=5,
        copies=1,
    )
    p = tool("joint")
    p.add_argument("spec", type=Path)
    p.set_defaults(run=joint)
    p = tool("revision")
    p.add_argument("model", type=Path)
    p.add_argument("--previous", type=Path)
    p.add_argument("--reference", type=Path)
    p.add_argument("--allow", action="append", default=[])
    p.add_argument("--source", type=Path)
    p.set_defaults(run=revision)


def whole(v):
    require(type(v) is int and 0 <= v <= 100000, "Invalid quantity")
    return v


def recover(a, folder):
    from inspect_mesh import layout

    data = json.loads(a.spec.read_text())
    binding = data.get("slice")
    if binding is not None:
        path = a.spec.parent / binding["file"]
        plate = whole(binding.get("plate", 1))
        require(plate > 0, "Invalid plate")
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                member = f"Metadata/plate_{plate}.gcode"
                require(z.namelist().count(member) == 1, "Missing or ambiguous plate")
                with z.open(member) as f:
                    digest = hashlib.file_digest(f, "sha256").hexdigest()
        else:
            require(plate == 1, "Single plate only")
            digest = hash_file(path)
        require(digest == binding["sha256"], "Slice changed. Recheck object progress.")
    total = whole(data["sets"])
    require(total and data["parts"], "Specify the order")
    a.models, a.groups, a.piece_ids = [], [], []
    results, observed = {}, set()
    for key, row in data["parts"].items():
        require(
            re.fullmatch("[A-Za-z0-9_-]{1,64}", key), "Use stable alphanumeric part IDs"
        )
        need = total * whole(row["per_set"])
        require(need > 0 and row["spool"], "Missing quantity or spool")
        good = whole(row.get("good", 0))
        pending = whole(row.get("pending", 0))
        failed = row.get("failed_ids", [])
        require(
            isinstance(failed, list)
            and all(isinstance(x, str) and x for x in failed)
            and not observed.intersection(failed),
            "Check failed instance IDs",
        )
        observed.update(failed)
        missing = max(0, need - good - pending)
        results[key] = dict(
            needed=need,
            good=good,
            pending=pending,
            failed=len(set(failed)),
            replace=missing,
        )
        require(
            len(a.models) + missing <= 500,
            "Split recovery into batches of at most 500 pieces",
        )
        if not missing:
            continue
        model = a.spec.parent / row["file"]
        require(
            model.suffix.lower() in (".stl", ".obj"),
            "Use one upright STL or OBJ per part",
        )
        if "sha256" in row:
            require(hash_file(model) == row["sha256"], "Replacement model changed")
        for i in range(missing):
            a.models.append(str(model))
            a.groups.append(row["spool"])
            a.piece_ids.append(f"{key}.{i + 1:03}")
    packed = layout(a, folder) if a.models else dict(plates=[])
    return dict(
        **packed,
        parts=results,
        slice=binding,
        spec_sha256=hash_file(a.spec),
        review="Confirm pending pieces, re-slice each 3MF and inspect independent skip groups. No printer changes.",
    )


def vector(v):
    value = np.asarray(v, dtype=float)
    require(
        value.shape == (3,) and np.isfinite(value).all(),
        "Expected three finite coordinates",
    )
    return value


def joint(a, folder):
    import manifold3d as md

    data = json.loads(a.spec.read_text())

    def part(key):
        path = a.spec.parent / data[key]
        mesh = load(path)
        check(mesh)
        body = md.Manifold(
            md.Mesh(
                np.asarray(mesh.vertices, dtype=np.float32),
                np.asarray(mesh.faces, dtype=np.uint32),
            )
        )
        require(
            body.status() == md.Error.NoError and not body.is_empty(), "Invalid solid"
        )
        return mesh, body, hash_file(path)

    fixed, housing, fixed_hash = part("fixed")
    moving, plug, moving_hash = part("moving")
    pivot = vector(data["pivot"])
    travel = bounded(data["travel_mm"])
    steps = whole(data.get("steps", 20))
    require(1 <= steps <= 200, "Use 1–200 intervals")
    clearance = bounded(data.get("min_gap_mm", 0), 0, 100)
    poses, holds = [], []
    angles = data.get("angles", [0, 180])
    require(1 <= len(angles) <= 12, "Specify one to twelve orientations")
    for i, angle in enumerate(angles):
        theta = math.radians(bounded(angle, -360, 360))
        rotation = tm.transformations.rotation_matrix(theta, [0, 0, 1], point=pivot)
        body = plug.transform(rotation[:3])
        samples = []
        for step in range(steps + 1):
            dz = travel * (steps - step) / steps
            at = body.translate((0, 0, dz))
            overlap = housing ^ at
            require(overlap.status() == md.Error.NoError, "Boolean unassessed")
            volume = abs(overlap.volume())
            gap = housing.min_gap(at, max(1, clearance + 1))
            require(
                math.isfinite(volume) and math.isfinite(gap), "Invalid distance result"
            )
            if volume > 0 or gap < clearance:
                holds.append([angle, step])
            samples.append(dict(offset_mm=dz, overlap_mm3=volume, gap_capped_mm=gap))
        scene = tm.Scene()
        scene.add_geometry(fixed, node_name="fixed")
        scene.add_geometry(moving.copy().apply_transform(rotation), node_name="moving")
        scene.export(str(folder / f"seated-{i}.glb"))
        poses.append(dict(angle=angle, samples=samples))
    # The owner identifies the mating zones. Full-body minimum gap may include intentional stops.
    for band in data.get("interfaces", []):
        low, high = [bounded(x, -5000, 5000) for x in band["plug_z"]]
        base, top = [bounded(x, -5000, 5000) for x in band["socket_z"]]
        require(low < high and base < top, "Check interface datums")
        overlap = max(0, min(high, top) - max(low, base))
        band["engagement_mm"] = overlap
        if overlap < bounded(band["minimum_mm"]):
            holds.append("insufficient-engagement")
    return dict(
        poses=poses,
        holds=holds,
        fixed_sha256=fixed_hash,
        moving_sha256=moving_hash,
        spec_sha256=hash_file(a.spec),
        interfaces=data.get("interfaces", []),
        gap_cap_mm=max(1, clearance + 1),
        limits="Rigid samples along +Z to seated position. Engagement uses supplied datums. No continuous path, friction, polarity or load verdict.",
    )


def model_scene(path):
    with path.open("rb") as f:
        scene = tm.load_scene(
            f,
            file_type=path.suffix[1:].lower(),
            allow_remote=False,
            skip_materials=True,
        )
    if path.suffix.lower() == ".3mf" and scene.units:
        scene.apply_scale(tm.units.unit_conversion(scene.units, "mm"))
    ids = {}
    for node in scene.graph.nodes_geometry:
        transform, name = scene.graph[node]
        part = scene.geometry[name].copy().apply_transform(transform)
        # Stable for reordered triangle records and cyclic rotation, sensitive to winding.
        tris = np.array(part.triangles, dtype="<f8")
        tris[tris == 0] = 0
        records = sorted(
            min(np.roll(t, i, axis=0).tobytes() for i in range(3)) for t in tris
        )
        label = (
            node
            if path.suffix.lower() == ".3mf"
            else ("mesh" if len(scene.graph.nodes_geometry) == 1 else node)
        )
        ids[label] = hashlib.sha256(b"".join(records)).hexdigest()
    mesh = scene.to_mesh()
    require(len(mesh.faces) and np.isfinite(mesh.vertices).all(), "Missing model")
    return mesh, ids


def revision(a, folder):
    import cv2
    import shutil

    def copy(path, name):
        require(
            path.suffix.lower() in (".3mf", ".stl", ".obj"),
            "Use a mesh or project file",
        )
        dest = folder / (name + path.suffix.lower())
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(path, dest)
        require(hash_file(path) == hash_file(dest), "Source changed")
        return dest

    current = copy(a.model, "current")
    files = [("Current", current)]
    if a.previous:
        files.insert(0, ("Previous", copy(a.previous, "iterations/previous")))
    sources = {}
    if a.source:
        dest = folder / ("editable" + a.source.suffix)
        shutil.copyfile(a.source, dest)
        sources[dest.name] = hash_file(dest)
    meshes, parts, palettes = {}, {}, {}
    for title, path in files:
        meshes[title], parts[title] = model_scene(path)
        if path.suffix.lower() == ".3mf":
            with zipfile.ZipFile(path) as z:
                settings = "Metadata/project_settings.config"
                if settings in z.namelist():
                    cfg = json.loads(z.read(settings))
                    palettes[title] = {
                        k: cfg.get(k) for k in ("filament_colour", "filament_type")
                    }
        sources[str(path.relative_to(folder))] = hash_file(path)
    changed, holds = [], []
    if a.previous:
        left, right = parts["Previous"], parts["Current"]
        changed = sorted(
            k for k in left.keys() | right.keys() if left.get(k) != right.get(k)
        )
        if a.allow:
            holds = sorted(set(changed) - set(a.allow))
            require(set(a.allow) <= left.keys() | right.keys(), "Unknown allowed part")
    else:
        require(not a.allow, "Need previous geometry to verify protected parts")
    if a.previous and palettes and palettes.get("Previous") != palettes.get("Current"):
        holds.append("check-plate-palette")
    bounds = np.array([m.bounds for m in meshes.values()])
    center = (bounds[:, 0].min(axis=0) + bounds[:, 1].max(axis=0)) / 2
    scale = 465 / max(
        np.linalg.norm(bounds[:, 1].max(axis=0) - bounds[:, 0].min(axis=0)), 1e-6
    )

    def render(m, title, eye):
        eye = np.array(eye, dtype=float)
        eye /= np.linalg.norm(eye)
        side = np.cross([0, 0, 1] if eye[2] < 0.99 else [0, 1, 0], eye)
        side /= np.linalg.norm(side)
        basis = np.stack([side, np.cross(side, eye), eye])
        pts = (m.vertices - center) @ basis.T
        xy = pts[:, :2] * (2 * scale) + [540, 598]
        normals = m.face_normals @ basis.T
        intensity = np.clip(normals @ [-0.35, -0.6, 0.7], 0, 1)
        depth = np.full((1120, 1080), -np.inf)
        high = np.full((1120, 1080, 3), 248, np.uint8)
        # Interpolate true signed depth at each subpixel. Sorting triangle
        # centres lets a large rear triangle cover a smaller front surface.
        for j, face in enumerate(m.faces):
            tri = xy[face]
            (x0, y0), (x1, y1), (x2, y2) = tri
            denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(denom) < 1e-10:
                continue
            left, top = np.ceil(tri.min(axis=0)).astype(int)
            right, bottom = np.floor(tri.max(axis=0)).astype(int)
            if left > right or top > bottom:
                continue
            y, x = np.ogrid[top : bottom + 1, left : right + 1]
            u = ((y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)) / denom
            v = ((y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)) / denom
            za, zb, zc = pts[face, 2]
            z = zc + (za - zc) * u + (zb - zc) * v
            window = np.s_[top : bottom + 1, left : right + 1]
            mask = (
                (u >= -1e-8) & (v >= -1e-8) & (u + v <= 1 + 1e-8) & (z > depth[window])
            )
            depth[window][mask] = z[mask]
            shade = 65 + 130 * float(intensity[j])
            high[window][mask] = (shade + 19, shade + 9, shade - 8)
        image = cv2.resize(high, (540, 560), interpolation=cv2.INTER_AREA)
        cv2.putText(image, title, (18, 30), 0, 0.64, (43, 42, 32), 1, cv2.LINE_AA)
        return image

    if a.reference:
        ref = cv2.imread(str(a.reference))
        require(ref is not None, "Unreadable reference")
        sources["reference_sha256"] = hash_file(a.reference)
        ratio = min(510 / ref.shape[1], 500 / ref.shape[0])
        resized = cv2.resize(ref, None, fx=ratio, fy=ratio)
        canvas = np.full((560, 540, 3), 246, np.uint8)
        x, y = (540 - resized.shape[1]) // 2, 40 + (500 - resized.shape[0]) // 2
        canvas[y : y + resized.shape[0], x : x + resized.shape[1]] = resized
        cv2.putText(
            canvas,
            "Reference / uncalibrated",
            (18, 30),
            0,
            0.64,
            (43, 42, 32),
            1,
            cv2.LINE_AA,
        )
    views = {}
    for view, eye in {
        "front": [0, -1, 0],
        "right": [1, 0, 0],
        "top": [0, 0, 1],
        "assembled": [1, -1, 0.65],
    }.items():
        images = [
            render(mesh, title + " / " + view, eye) for title, mesh in meshes.items()
        ]
        if a.reference and view == "front":
            images.insert(0, canvas)
        dest = folder / (view + ".png")
        require(cv2.imwrite(str(dest), np.hstack(images)), "Preview export failed")
        views[dest.name] = hash_file(dest)
    return dict(
        files=sources,
        views=views,
        palettes=palettes,
        parts=parts,
        changed=changed,
        holds=holds,
        limits="Shared-scale projected geometry with flat shading. Check hidden detail in Studio. No material, texture, automatic likeness or assembly inference.",
    )
