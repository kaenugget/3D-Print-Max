"""Geometry helpers. All distances are in millimetres."""

import json, hashlib
from pathlib import Path
import numpy as np
import trimesh as tm
from shapely.geometry import Polygon


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def bounded(x, lo=0.01, hi=2000):
    x = float(x)
    require(lo <= x <= hi, f"Value must be in [{lo}, {hi}]")
    return x


def hash_file(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def box(x, y, z, dx, dy, dz):
    require(min(dx, dy, dz) > 0, "Invalid box size")
    return tm.creation.box([dx, dy, dz]).apply_translation([x + dx / 2, y + dy / 2, z + dz / 2])


def cylinder(x, y, z, diameter, h):
    return tm.creation.cylinder(radius=diameter / 2, height=h, sections=96).apply_translation(
        [x, y, z + h / 2]
    )


def extrude(poly, h):
    if not isinstance(poly, Polygon):
        poly = Polygon(poly)
    require(poly.is_valid and poly.area > 0, "Invalid outline")
    return tm.creation.extrude_polygon(poly, h, engine="manifold")


def add(*items):
    return tm.boolean.union(items, engine="manifold")


def cut(base, *items):
    return tm.boolean.difference([base, *items], engine="manifold")


def load(path):
    path = Path(path)
    require(path.suffix.lower() in (".3mf", ".obj", ".stl", ".ply"), "Use a 3MF, STL, OBJ or PLY mesh")
    # File streams avoid resolving external material references.
    with path.open("rb") as f:
        scene = tm.load_scene(f, file_type=path.suffix[1:].lower(), allow_remote=False, skip_materials=True)
    mesh = scene.to_mesh()
    if path.suffix.lower() == ".3mf" and scene.units:
        mesh.apply_scale(tm.units.unit_conversion(scene.units, "mm"))
    require(
        len(mesh.faces) > 0 and np.isfinite(mesh.vertices).all() and min(mesh.extents) > 0,
        "Missing or invalid geometry",
    )
    return mesh


def check(m):
    require(
        m.is_volume and np.isfinite(m.vertices).all() and m.area_faces.min() > 1.0e-10,
        "Invalid closed solid. Check dimensions and mesh winding.",
    )


def save(folder, name, m, solid=True):
    if solid:
        check(m)
    path = folder / (name + ".stl")
    path.write_bytes(m.export(file_type="stl"))
    read = load(path)
    if solid:
        check(read)
    require(np.allclose(read.bounds, m.bounds, rtol=1e-6, atol=0.0001), "Saved bounds changed")
    return {
        "file": path.name,
        "size_mm": read.extents.round(5).tolist(),
        "shells": int(read.body_count),
        "sha256": hash_file(path),
    }


def default(v):
    if isinstance(v, np.generic):
        return v.item()
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, Path):
        return str(v)
    raise TypeError(type(v).__name__)


def encode(data):
    return json.dumps(data, indent=2, allow_nan=False, default=default) + "\n"


def export_set(folder, parts):
    return [save(folder, n, m) for n, m in parts.items()]
