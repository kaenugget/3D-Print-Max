"""Read printable 3MF instances and their transforms, including Bambu part files."""

import math
import xml.etree.ElementTree as ET
import zipfile

IDENTITY = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0)


def apply(p, matrix):
    x, y, z = p
    return tuple(x * matrix[j] + y * matrix[j + 3] + z * matrix[j + 6] + matrix[j + 9] for j in range(3))


def parts(path):
    with zipfile.ZipFile(path) as archive:
        tables = {}
        root = "3D/3dmodel.model"

        def read(name):
            if name not in tables:
                if archive.namelist().count(name) != 1 or archive.getinfo(name).file_size > 125000000:
                    raise ValueError("Missing, duplicate or oversized 3MF model")
                model = ET.fromstring(archive.read(name))
                if model.get("unit", "millimeter") != "millimeter":
                    raise ValueError("Use a millimetre project")
                items = model.findall("{*}resources/{*}object")
                objects = {o.attrib["id"]: o for o in items}
                if len(objects) != len(items):
                    raise ValueError("Duplicate object IDs")
                tables[name] = model, objects
            return tables[name]

        count = 0

        def visit(node, name, parents, instance, seen):
            nonlocal count
            name = next((v.lstrip("/") for k, v in node.attrib.items() if k.endswith("}path")), name)
            oid = node.attrib["objectid"]
            key = (name, oid)
            if key in seen or len(seen) > 24:
                raise ValueError("Recursive component")
            obj = read(name)[1][oid]
            tr = (
                tuple(map(float, node.attrib["transform"].split()))
                if "transform" in node.attrib
                else IDENTITY
            )
            if len(tr) != 12 or not all(map(math.isfinite, tr)):
                raise ValueError("Invalid 3MF transform")
            chain = [tr] + parents
            mesh = obj.find("{*}mesh")
            if mesh is not None:
                points = []
                for vertex in mesh.findall("{*}vertices/{*}vertex"):
                    p = tuple(float(vertex.attrib[axis]) for axis in "xyz")
                    for matrix in chain:
                        p = apply(p, matrix)
                    if not all(math.isfinite(v) and abs(v) < 1e5 for v in p):
                        raise ValueError("Invalid vertex")
                    points.append(p)
                faces = [
                    tuple(int(t.attrib[k]) for k in ("v1", "v2", "v3"))
                    for t in mesh.findall("{*}triangles/{*}triangle")
                ]
                if (
                    not faces
                    or not points
                    or any(min(f) < 0 or max(f) >= len(points) or len(set(f)) != 3 for f in faces)
                ):
                    raise ValueError("Invalid or empty triangle mesh")
                count += len(faces)
                if count > 2000000:
                    raise ValueError("Too many triangles")
                yield instance + "/" + oid, points, faces
            else:
                children = obj.findall("{*}components/{*}component")
                if not children:
                    raise ValueError("Unsupported object")
                for child in children:
                    yield from visit(child, name, chain, instance, seen | {key})

        for i, item in enumerate(read(root)[0].findall("{*}build/{*}item"), 1):
            if item.get("printable", "1") not in ("0", "false"):
                yield from visit(item, root, [], str(i), set())


def audit(path):
    rows = []
    for part, points, faces in parts(path):
        box = [[fn(axis) for axis in zip(*points)] for fn in (min, max)]
        if any(a >= b for a, b in zip(*box)):
            raise ValueError("Flat or collapsed part")
        rows.append(dict(part=part, bounds_mm=box, triangles=len(faces)))
    if not rows:
        raise ValueError("No printable instances")
    return rows
