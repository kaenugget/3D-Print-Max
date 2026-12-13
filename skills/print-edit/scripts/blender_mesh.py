#!/usr/bin/env python3
"""Headless Blender mesh engine for 3D Print Max (print-edit): check, highlight, repair, and CAD-edit.

Invoked by printedit.py via:
    blender --background --factory-startup --python blender_mesh.py -- <cmd> [args...]

Supports .3mf (Core + Production Extension), .stl, .obj, and .ply.
Uses only Blender's built-in Python modules (bpy, bmesh, mathutils, numpy) + stdlib.
"""
import argparse
import collections
import json
import math
import os
import re
import sys
import tempfile
import uuid
import zipfile
import xml.etree.ElementTree as ET

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

NS_CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NS_PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def parse_3mf_transform(text):
    """Parse a 3MF 12-number row-vector transform string into a Blender 4x4 Matrix."""
    if not text:
        return Matrix.Identity(4)
    vals = [float(x) for x in text.strip().split()]
    if len(vals) != 12:
        return Matrix.Identity(4)
    m00, m01, m02, m10, m11, m12, m20, m21, m22, m30, m31, m32 = vals
    # 3MF multiplies row vector [x y z 1] * M, so Blender column-vector matrix is M^T.
    return Matrix((
        (m00, m10, m20, m30),
        (m01, m11, m21, m31),
        (m02, m12, m22, m32),
        (0.0, 0.0, 0.0, 1.0),
    ))


def _local_tag(tag):
    return tag.split("}", 1)[1] if "}" in tag else tag


def _read_bambu_names(z):
    """Read human-readable object and part names from Metadata/model_settings.config if present."""
    obj_names = {}
    part_names = {}
    if "Metadata/model_settings.config" not in z.namelist():
        return obj_names, part_names
    try:
        root = ET.fromstring(z.read("Metadata/model_settings.config"))
    except ET.ParseError:
        return obj_names, part_names
    for o in root.findall("object"):
        oid = o.get("id")
        om = {m.get("key"): m.get("value") for m in o.findall("metadata") if m.get("key")}
        if oid and om.get("name"):
            obj_names[oid] = om["name"]
        for p in o.findall("part"):
            pid = p.get("id")
            pm = {m.get("key"): m.get("value") for m in p.findall("metadata") if m.get("key")}
            if oid and pid and pm.get("name"):
                part_names[(oid, pid)] = pm["name"]
    return obj_names, part_names


def _parse_model_objects(xml_bytes):
    """Parse all <object> nodes from a 3MF .model file into meshes and component lists."""
    root = ET.fromstring(xml_bytes)
    meshes = {}
    components = {}
    names = {}
    res = None
    for child in root:
        if _local_tag(child.tag) == "resources":
            res = child
            break
    if res is None:
        return root, meshes, components, names
    for obj in res:
        if _local_tag(obj.tag) != "object":
            continue
        oid = obj.get("id")
        if obj.get("name"):
            names[oid] = obj.get("name")
        for sub in obj:
            st = _local_tag(sub.tag)
            if st == "mesh":
                verts = []
                tris = []
                for mchild in sub:
                    mt = _local_tag(mchild.tag)
                    if mt == "vertices":
                        for v in mchild:
                            verts.append((float(v.get("x")), float(v.get("y")), float(v.get("z"))))
                    elif mt == "triangles":
                        for t in mchild:
                            tris.append((int(t.get("v1")), int(t.get("v2")), int(t.get("v3"))))
                meshes[oid] = (verts, tris)
            elif st == "components":
                comps = []
                for c in sub:
                    if _local_tag(c.tag) == "component":
                        cpath = c.get(f"{{{NS_PROD}}}path") or c.get("path")
                        coid = c.get("objectid")
                        ctr = parse_3mf_transform(c.get("transform"))
                        comps.append((cpath, coid, ctr))
                components[oid] = comps
    return root, meshes, components, names


def import_3mf(path):
    """Load a 3MF archive into Blender mesh objects (world-space coordinates in mm)."""
    created = []
    with zipfile.ZipFile(path) as z:
        obj_names, part_names = _read_bambu_names(z)
        main_path = "3D/3dmodel.model"
        if main_path not in z.namelist():
            candidates = [n for n in z.namelist() if n.endswith(".model")]
            if not candidates:
                raise ValueError("No .model entry found inside 3MF archive")
            main_path = candidates[0]

        cache = {}

        def get_parsed(mpath):
            norm = mpath.lstrip("/")
            if norm not in cache:
                cache[norm] = _parse_model_objects(z.read(norm))
            return cache[norm]

        root, _, _, _ = get_parsed(main_path)
        build_items = []
        for child in root:
            if _local_tag(child.tag) == "build":
                for item in child:
                    if _local_tag(item.tag) == "item":
                        build_items.append((item.get("objectid"), parse_3mf_transform(item.get("transform"))))

        def instantiate(mpath, oid, xform, root_oid, name_hint=None):
            _, meshes, components, names = get_parsed(mpath)
            if oid in meshes:
                verts, tris = meshes[oid]
                if not verts or not tris:
                    return
                label = name_hint or part_names.get((root_oid, oid)) or names.get(oid) or obj_names.get(oid) or f"part_{oid}"
                me = bpy.data.meshes.new(label)
                # Apply xform directly to vertices so object stays at identity with clean mm coordinates
                if xform != Matrix.Identity(4):
                    v_arr = np.array(verts, dtype=np.float64)
                    mat = np.array(xform, dtype=np.float64)
                    v_h = np.hstack([v_arr, np.ones((len(v_arr), 1))])
                    v_out = (v_h @ mat.T)[:, :3]
                    verts_xf = [tuple(row) for row in v_out.tolist()]
                else:
                    verts_xf = verts
                me.from_pydata(verts_xf, [], tris)
                me.update()
                ob = bpy.data.objects.new(label, me)
                ob["printedit_root_oid"] = str(root_oid)
                ob["printedit_part_oid"] = str(oid)
                ob["printedit_model_path"] = mpath.lstrip("/")
                bpy.context.scene.collection.objects.link(ob)
                created.append(ob)
            elif oid in components:
                for cpath, coid, ctr in components[oid]:
                    target_path = cpath.lstrip("/") if cpath else mpath
                    cname = part_names.get((root_oid, coid)) or names.get(coid)
                    instantiate(target_path, coid, xform @ ctr, root_oid, name_hint=cname)

        if build_items:
            for oid, tr in build_items:
                instantiate(main_path, oid, tr, oid, name_hint=obj_names.get(oid))
        else:
            _, meshes, _, names = get_parsed(main_path)
            for oid in meshes:
                instantiate(main_path, oid, Matrix.Identity(4), oid, name_hint=names.get(oid))
    return created


def load_model(path):
    """Load .3mf, .stl, .obj, or .ply into a fresh empty Blender scene."""
    clear_scene()
    ext = os.path.splitext(path)[1].lower()
    if ext == ".3mf":
        objs = import_3mf(path)
    elif ext == ".stl":
        bpy.ops.wm.stl_import(filepath=os.path.abspath(path))
        objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=os.path.abspath(path))
        objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    elif ext == ".ply":
        bpy.ops.wm.ply_import(filepath=os.path.abspath(path))
        objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    else:
        raise ValueError(f"Unsupported model extension: {ext}")
    # Ensure all object transforms are baked into mesh vertices
    for o in objs:
        if o.matrix_world != Matrix.Identity(4):
            o.data.transform(o.matrix_world)
            o.matrix_world = Matrix.Identity(4)
            o.data.update()
    if not objs:
        raise ValueError(f"No mesh geometry loaded from {path}")
    return objs


def export_generic_3mf_from_objs(objs, dst_path, title=None):
    """Write Blender mesh objects into a clean, printer-independent Core 3MF archive."""
    model_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<model unit="millimeter" xml:lang="en-US" xmlns="{NS_CORE}">',
        f'  <metadata name="Application">3d-print-max-blender</metadata>',
        f'  <metadata name="Title">{_xml_escape(title or os.path.splitext(os.path.basename(dst_path))[0])}</metadata>',
        '  <resources>',
    ]
    build_lines = ['  <build>']
    for idx, ob in enumerate(objs, 1):
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        name = _xml_escape(ob.name)
        model_lines.append(f'    <object id="{idx}" name="{name}" type="model">')
        model_lines.append('      <mesh>')
        model_lines.append('        <vertices>')
        for v in bm.verts:
            co = v.co
            model_lines.append(f'          <vertex x="{co.x:.6f}" y="{co.y:.6f}" z="{co.z:.6f}"/>')
        model_lines.append('        </vertices>')
        model_lines.append('        <triangles>')
        for f in bm.faces:
            if len(f.verts) == 3:
                model_lines.append(
                    f'          <triangle v1="{f.verts[0].index}" v2="{f.verts[1].index}" v3="{f.verts[2].index}"/>'
                )
        model_lines.append('        </triangles>')
        model_lines.append('      </mesh>')
        model_lines.append('    </object>')
        build_lines.append(f'    <item objectid="{idx}"/>')
        bm.free()
    model_lines.append('  </resources>')
    build_lines.append('  </build>')
    model_lines.extend(build_lines)
    model_lines.append('</model>\n')

    ct_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<Types xmlns="{NS_CT}">\n'
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
        '  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
        '</Types>\n'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<Relationships xmlns="{NS_REL}">\n'
        '  <Relationship Target="/3D/3dmodel.model" Id="rel-1" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
        '</Relationships>\n'
    )
    with zipfile.ZipFile(dst_path, "w", zipfile.ZIP_DEFLATED) as zout:
        zout.writestr("[Content_Types].xml", ct_xml)
        zout.writestr("_rels/.rels", rels_xml)
        zout.writestr("3D/3dmodel.model", "\n".join(model_lines))


def _xml_escape(s):
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def save_model(objs, dst_path):
    """Save mesh objects to .3mf, .stl, or .obj."""
    ext = os.path.splitext(dst_path)[1].lower()
    if ext == ".3mf":
        export_generic_3mf_from_objs(objs, dst_path)
    elif ext == ".stl":
        bpy.ops.object.select_all(action="DESELECT")
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        bpy.ops.wm.stl_export(filepath=os.path.abspath(dst_path), export_selected_objects=True)
    elif ext == ".obj":
        bpy.ops.object.select_all(action="DESELECT")
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        bpy.ops.wm.obj_export(filepath=os.path.abspath(dst_path), export_selected_objects=True)
    else:
        raise ValueError(f"Unsupported output extension: {ext}")


def assembly_bounds(objs):
    mins = [float("inf")] * 3
    maxs = [float("-inf")] * 3
    for ob in objs:
        for v in ob.data.vertices:
            co = v.co
            for i in range(3):
                if co[i] < mins[i]:
                    mins[i] = co[i]
                if co[i] > maxs[i]:
                    maxs[i] = co[i]
    return Vector(mins), Vector(maxs)


def _find_shells(bm):
    """Partition faces into connected shells (list of sets of face indices)."""
    visited = set()
    shells = []
    for f in bm.faces:
        if f.index in visited:
            continue
        comp = []
        queue = collections.deque([f])
        visited.add(f.index)
        while queue:
            cur = queue.popleft()
            comp.append(cur)
            for e in cur.edges:
                for nf in e.link_faces:
                    if nf.index not in visited:
                        visited.add(nf.index)
                        queue.append(nf)
        shells.append(comp)
    return shells


def _shell_depths(shells):
    """Bounded, same-object nesting test. None means manual inspection required."""
    if len(shells) < 2:
        return [0] * len(shells)
    if len(shells) > 512:
        return [None] * len(shells)
    tol = 1e-5
    bounds = []
    for comp in shells:
        points = {v for f in comp for v in f.verts}
        bounds.append([(min(v.co[k] for v in points), max(v.co[k] for v in points)) for k in range(3)])
    trees = {}

    def tree(i):
        if i not in trees:
            comp = shells[i]
            if any(not e.is_contiguous for f in comp for e in f.edges) or any(
                    f.calc_area() < 1e-10 for f in comp):
                trees[i] = None
            else:
                idx = {v: n for n, v in enumerate({v for f in comp for v in f.verts})}
                polys = [[idx[v] for v in f.verts] for f in comp]
                trees[i] = BVHTree.FromPolygons([v.co for v in idx], polys)
        return trees[i]

    def inside(bvh, point):
        votes = set()
        for xyz in ((1,.217,.438),(-.231,1,.537),(.376,-.245,1)):
            direction = Vector(xyz).normalized()
            origin = point.copy()
            for count in range(256):
                hit, normal, _, distance = bvh.ray_cast(origin, direction)
                if hit is None:
                    votes.add(count % 2)
                    break
                if distance < tol or abs(normal.dot(direction)) < 1e-5:
                    return None
                origin = hit + direction * (4 * tol)
                if (origin - hit).length < tol:
                    return None
            else:
                return None
        return votes.pop() if len(votes) == 1 else None

    depths = [0] * len(shells)
    for i, outer in enumerate(bounds):
        for j, inner in enumerate(bounds):
            if i == j or any(a > c + tol or b < d - tol for (a,b),(c,d) in zip(outer, inner)):
                continue
            if (any(a >= c - tol or b <= d + tol for (a,b),(c,d) in zip(outer, inner))
                    or tree(i) is None or tree(j) is None or tree(i).overlap(tree(j))):
                depths[j] = None
                continue
            # Connected, disjoint closed surfaces should agree everywhere.
            votes = {inside(tree(i), shells[j][n].verts[0].co)
                     for n in (0, len(shells[j])//2, -1)}
            if None in votes or len(votes) != 1:
                depths[j] = None
            elif depths[j] is not None:
                depths[j] += votes.pop()
    return depths


def analyze_scene(objs, nozzle=0.4, overhang_deg=45.0, build_volume=(256.0, 256.0, 256.0)):
    """Analyze geometry & printability of all objects, returning report dict + per-object face issue sets."""
    bmin, bmax = assembly_bounds(objs)
    size = bmax - bmin
    overhang_nz = -math.sin(math.radians(overhang_deg))
    bed_tol = 0.25

    # Build combined BVH for cross-part thin-wall and floating support checks
    combined_bm = bmesh.new()
    for ob in objs:
        combined_bm.from_mesh(ob.data)
    bmesh.ops.triangulate(combined_bm, faces=combined_bm.faces[:])
    combined_bvh = BVHTree.FromBMesh(combined_bm)

    parts_report = []
    face_tags = {}  # ob.name -> dict of sets: non_manifold, inverted, thin_crit, thin_warn, overhang, floating

    total_tris = 0
    total_verts = 0
    total_open_edges = 0
    total_non_manifold_edges = 0
    total_degenerate = 0
    total_inverted_shells = 0
    total_shells = 0
    total_floating_shells = 0
    total_overhang_area = 0.0
    total_surface_area = 0.0
    total_footprint_area = 0.0
    footprint_pts_x = []
    footprint_pts_y = []
    worst_overhang_deg = 0.0
    overhang_z_min, overhang_z_max = float("inf"), float("-inf")
    min_wall_thickness = None
    thin_crit_samples = 0
    thin_warn_samples = 0
    total_wall_samples = 0

    for ob in objs:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        tags = {
            "non_manifold": set(),
            "inverted": set(),
            "thin_crit": set(),
            "thin_warn": set(),
            "overhang": set(),
            "floating": set(),
        }
        face_tags[ob.name] = tags

        open_edges = 0
        nm_edges = 0
        for e in bm.edges:
            n = len(e.link_faces)
            if n == 1:
                open_edges += 1
                for f in e.link_faces:
                    tags["non_manifold"].add(f.index)
            elif n != 2:
                nm_edges += 1
                for f in e.link_faces:
                    tags["non_manifold"].add(f.index)

        loose_verts = sum(1 for v in bm.verts if len(v.link_edges) == 0)
        degenerate = 0
        part_area = 0.0
        part_overhang_area = 0.0
        part_footprint_area = 0.0

        for f in bm.faces:
            area = f.calc_area()
            part_area += area
            if area < 1e-6:
                degenerate += 1
                continue
            zs = [v.co.z for v in f.verts]
            f_max_z = max(zs)
            f_min_z = min(zs)
            nz = f.normal.z
            # Bed contact face
            if f_max_z <= bmin.z + bed_tol and nz < -0.9:
                part_footprint_area += area
                for v in f.verts:
                    footprint_pts_x.append(v.co.x)
                    footprint_pts_y.append(v.co.y)
            # Steep overhang (above bed contact zone; skip faces resting flush on another stacked part)
            elif f_min_z > bmin.z + bed_tol and nz < overhang_nz:
                is_mated = False
                if len(objs) > 1:
                    fc = f.calc_center_median()
                    hit = combined_bvh.ray_cast(fc + Vector((0, 0, -0.02)), Vector((0, 0, -1)), 0.22)
                    if hit[0] is not None:
                        is_mated = True
                if not is_mated:
                    tags["overhang"].add(f.index)
                    part_overhang_area += area
                    ang = math.degrees(math.asin(min(1.0, max(0.0, -nz))))
                    if ang > worst_overhang_deg:
                        worst_overhang_deg = ang
                    if f_min_z < overhang_z_min:
                        overhang_z_min = f_min_z
                    if f_max_z > overhang_z_max:
                        overhang_z_max = f_max_z

        shells = _find_shells(bm)
        inverted_shells = 0
        floating_shells = 0
        part_volume = 0.0
        depths = _shell_depths(shells)
        cavities = 0
        for comp, depth in zip(shells, depths):
            # Signed volume of this shell
            vol = 0.0
            s_min_z = float("inf")
            s_cx, s_cy = 0.0, 0.0
            s_open = False
            for f in comp:
                for e in f.edges:
                    if len(e.link_faces) != 2:
                        s_open = True
                verts = [v.co for v in f.verts]
                for v in verts:
                    if v.z < s_min_z:
                        s_min_z = v.z
                c = f.calc_center_median()
                s_cx += c.x
                s_cy += c.y
                # Fan triangulate for signed volume
                v0 = verts[0]
                for i in range(1, len(verts) - 1):
                    vol += v0.dot(verts[i].cross(verts[i + 1])) / 6.0
            part_volume += vol
            if depth is None:
                continue
            if depth % 2 and vol < -1e-4:
                cavities += 1
            if not s_open and (vol < -1e-4 if depth % 2 == 0 else vol > 1e-4):
                inverted_shells += 1
                for f in comp:
                    tags["inverted"].add(f.index)
            # Check if shell floats in mid-air (bottom > bed + 0.35 mm and not resting on / touching another shell)
            if depth % 2 == 0 and s_min_z > bmin.z + 0.35:
                low_faces = sorted(comp, key=lambda ff: min(v.co.z for v in ff.verts))[:min(12, len(comp))]
                supported = False
                for lf in low_faces:
                    lc = lf.calc_center_median()
                    # Start slightly above lc when probing downward to catch coplanar/overlapping stacked parts
                    for origin_pt, ray_dir, max_d in (
                        (lc + Vector((0, 0, -0.02)), Vector((0, 0, -1)), 0.35),
                        (lc + Vector((0, 0, 0.05)), Vector((0, 0, -1)), 0.35),
                        (lc + lf.normal * 0.02, lf.normal, 0.2),
                    ):
                        hit = combined_bvh.ray_cast(origin_pt, ray_dir, max_d)
                        if hit[0] is not None and (origin_pt - hit[0]).length > 0.005:
                            # If probing downward from above lc, make sure we hit something OTHER than lf's own plane
                            if abs(hit[0].z - lc.z) > 0.005 or (hit[1] is not None and hit[1].dot(lf.normal) < -0.5):
                                supported = True
                                break
                    if supported:
                        break
                if not supported:
                    floating_shells += 1
                    for f in comp:
                        tags["floating"].add(f.index)

        # Stratified thin-wall raycast check
        n_faces = len(bm.faces)
        max_samples = min(n_faces, max(500, 3000 // max(1, len(objs))))
        step = max(1, n_faces // max(1, max_samples))
        part_min_wall = None
        part_thin_crit = 0
        part_thin_warn = 0
        part_sampled = 0
        max_ray = max(2.5 * nozzle, 1.2)
        for idx in range(0, n_faces, step):
            f = bm.faces[idx]
            if f.calc_area() < 1e-4:
                continue
            n = f.normal
            if n.length < 0.5:
                continue
            origin = f.calc_center_median() - n * 0.015
            hit_loc, hit_norm, _, dist = combined_bvh.ray_cast(origin, -n, max_ray)
            part_sampled += 1
            if hit_loc is not None and hit_norm is not None:
                # Opposite-facing surface indicates a wall thickness, not a grazing corner or coplanar part seam
                if hit_norm.dot(n) < -0.5:
                    thick = dist + 0.015
                    if len(objs) > 1 and thick < 0.05:
                        continue
                    if part_min_wall is None or thick < part_min_wall:
                        part_min_wall = thick
                    if thick < nozzle * 0.95:
                        part_thin_crit += 1
                        tags["thin_crit"].add(f.index)
                    elif thick < nozzle * 1.95:
                        part_thin_warn += 1
                        tags["thin_warn"].add(f.index)

        if part_min_wall is not None:
            if min_wall_thickness is None or part_min_wall < min_wall_thickness:
                min_wall_thickness = part_min_wall

        tris = sum(max(1, len(f.verts) - 2) for f in bm.faces)
        total_tris += tris
        total_verts += len(bm.verts)
        total_open_edges += open_edges
        total_non_manifold_edges += nm_edges
        total_degenerate += degenerate
        total_inverted_shells += inverted_shells
        total_shells += len(shells)
        total_floating_shells += floating_shells
        total_overhang_area += part_overhang_area
        total_surface_area += part_area
        total_footprint_area += part_footprint_area
        thin_crit_samples += part_thin_crit
        thin_warn_samples += part_thin_warn
        total_wall_samples += part_sampled

        parts_report.append({
            "name": ob.name,
            "triangles": tris,
            "vertices": len(bm.verts),
            "shells": len(shells),
            "volume_mm3": round(abs(part_volume), 2),
            "open_edges": open_edges,
            "non_manifold_edges": nm_edges,
            "degenerate_faces": degenerate,
            "loose_vertices": loose_verts,
            "inverted_shells": inverted_shells,
            "enclosed_cavities": cavities,
            "nested_shells": sum(d is not None and d > 0 for d in depths),
            "uncertain_nesting": depths.count(None),
            "floating_shells": floating_shells,
            "overhang_area_mm2": round(part_overhang_area, 2),
            "min_wall_mm": round(part_min_wall, 3) if part_min_wall is not None else None,
            "thin_crit_samples": part_thin_crit,
            "thin_warn_samples": part_thin_warn,
        })
        bm.free()

    combined_bm.free()

    # Footprint / stability metrics
    xy_bbox_area = max(size.x * size.y, 1e-6)
    footprint_ratio = total_footprint_area / xy_bbox_area
    if footprint_pts_x and footprint_pts_y:
        fp_w = max(footprint_pts_x) - min(footprint_pts_x)
        fp_d = max(footprint_pts_y) - min(footprint_pts_y)
        min_fp_span = max(min(fp_w, fp_d), 0.1)
    else:
        fp_w, fp_d, min_fp_span = 0.0, 0.0, 0.1
    height_to_base = size.z / min_fp_span if size.z > 0 else 0.0

    # Build structured findings with severity and actionable fix layers
    issues = []

    nesting = {k: sum(part[k] for part in parts_report)
               for k in ("enclosed_cavities", "nested_shells", "uncertain_nesting")}
    if nesting["nested_shells"] or nesting["uncertain_nesting"]:
        issues.append({
            "severity": "warning",
            "code": "nested_shell_review",
            "summary": (f'{nesting["enclosed_cavities"]} inward cavity shell(s), '
                        f'{nesting["uncertain_nesting"]} unresolved nesting relationship(s)'),
            "fix_layer": "cad_or_slicer",
            "suggestion": "Check internal voids and the closing layer in Preview. Preserve intentional magnet pockets.",
        })
    if total_open_edges > 0 or total_non_manifold_edges > 0:
        issues.append({
            "severity": "error",
            "code": "non_manifold",
            "summary": f"Non-manifold geometry: {total_open_edges} open boundary edge(s), {total_non_manifold_edges} non-manifold edge(s)",
            "fix_layer": "repair",
            "suggestion": "Run `printedit.py repair IN OUT --fix-all` (or `--remesh 0.2` if holes are complex).",
        })
    if total_inverted_shells > 0:
        issues.append({
            "severity": "error",
            "code": "inverted_normals",
            "summary": f"{total_inverted_shells} shell(s) have inverted (inside-out) normals",
            "fix_layer": "repair",
            "suggestion": "Run `printedit.py repair IN OUT --fix-normals`.",
        })
    if total_floating_shells > 0:
        issues.append({
            "severity": "error",
            "code": "floating_islands",
            "summary": f"{total_floating_shells} floating shell(s) sit above the bed with no solid underneath",
            "fix_layer": "slicer_or_repair",
            "suggestion": "Check orientation (`repair --auto-orient`), enable supports (`Everyday tree supports`), or drop/join parts in CAD.",
        })
    if abs(bmin.z) > 0.05:
        issues.append({
            "severity": "warning",
            "code": "off_bed",
            "summary": f"Model bottom is at Z = {bmin.z:.2f} mm (not resting at Z = 0)",
            "fix_layer": "repair",
            "suggestion": "Run `printedit.py repair IN OUT --drop-to-bed`.",
        })
    if total_overhang_area > 5.0 and (total_overhang_area / max(total_surface_area, 1.0)) > 0.01:
        pct = 100.0 * total_overhang_area / max(total_surface_area, 1.0)
        z_span = f" (Z {overhang_z_min:.1f}–{overhang_z_max:.1f} mm)" if overhang_z_min < float("inf") else ""
        issues.append({
            "severity": "warning",
            "code": "steep_overhangs",
            "summary": f"Steep overhangs > {overhang_deg:.0f}°: {total_overhang_area:.1f} mm² ({pct:.1f}% of surface), worst {worst_overhang_deg:.0f}°{z_span}",
            "fix_layer": "slicer_or_cad",
            "suggestion": "Re-orient (`repair --auto-orient`), apply tree supports (`printedit.py set ... $(guide.py preset args Everyday tree supports)`), or add 45° chamfers in CAD.",
        })
    if thin_crit_samples > 0:
        pct = 100.0 * thin_crit_samples / max(total_wall_samples, 1)
        issues.append({
            "severity": "error",
            "code": "thin_walls_critical",
            "summary": f"Walls thinner than {nozzle:.2f} mm nozzle detected (min {min_wall_thickness:.2f} mm, {pct:.1f}% of sampled surface)",
            "fix_layer": "cad_or_repair",
            "suggestion": "Thicken walls in CAD (recommended ≥ 1.2 mm for 0.4 mm nozzle), or try `wall_generator=arachne` / `repair --solidify`.",
        })
    elif thin_warn_samples > 0 and (thin_warn_samples / max(total_wall_samples, 1)) > 0.03:
        pct = 100.0 * thin_warn_samples / max(total_wall_samples, 1)
        issues.append({
            "severity": "warning",
            "code": "thin_walls_single",
            "summary": f"Single-perimeter thin walls (< {2 * nozzle:.2f} mm; min {min_wall_thickness:.2f} mm, {pct:.1f}% of sampled surface)",
            "fix_layer": "slicer_or_cad",
            "suggestion": "Switch to `wall_generator=arachne` in slicer, or thicken in CAD if part needs strength.",
        })
    if build_volume:
        bx, by, bz = build_volume
        if size.x > bx or size.y > by or size.z > bz:
            issues.append({
                "severity": "error",
                "code": "exceeds_build_volume",
                "summary": f"Model ({size.x:.1f} × {size.y:.1f} × {size.z:.1f} mm) exceeds build volume ({bx:.0f} × {by:.0f} × {bz:.0f} mm)",
                "fix_layer": "edit_or_cad",
                "suggestion": "Scale down (`edit-mesh --scale ...`) or split into pieces (`edit-mesh --cut-z ...`).",
            })

    # Bulky solid: a big, mostly-solid block costs far more filament and time than the job usually needs.
    total_volume = sum(p["volume_mm3"] for p in parts_report)
    bbox_volume = max(size.x * size.y * size.z, 1e-6)
    fill_ratio = total_volume / bbox_volume
    thinnest_side = min(size.x, size.y, size.z)
    if total_volume > 100_000.0 and fill_ratio > 0.5 and thinnest_side > 20.0:
        pla_g = total_volume / 1000.0 * 1.24
        issues.append({
            "severity": "warning",
            "code": "bulky_solid",
            "summary": (f"Large solid shape, confirm the purpose: {total_volume / 1000:.0f} cm³ inside the outline "
                        f"({fill_ratio * 100:.0f}% of its {size.x:.0f} × {size.y:.0f} × {size.z:.0f} mm box; "
                        f"about {pla_g:.0f} g in PLA if printed solid)"),
            "fix_layer": "cad_or_slicer",
            "suggestion": ("Check this against what the part is for (`guide.py purpose WORDS`). Bulk is right when mass, compression "
                           "or wear is the job (weighted base, doorstop, vise jaws), and even then a ballast pocket filled with steel beats solid plastic. "
                           "If it only needs stiffness, hollow it: a 2–4 mm shell with ribs or a honeycomb underneath, and the purpose's infill."),
        })

    if nesting["nested_shells"] or nesting["uncertain_nesting"]:
        for issue in issues:
            if "repair" in issue["fix_layer"]:
                issue["fix_layer"] = "cad_or_slicer"
                issue["suggestion"] = "Inspect shell orientation and voids in CAD and Preview before changing geometry."
    report = {
        "summary": {
            **nesting,
            "parts": len(objs),
            "triangles": total_tris,
            "vertices": total_verts,
            "shells": total_shells,
            "size_mm": [round(size.x, 2), round(size.y, 2), round(size.z, 2)],
            "min_mm": [round(bmin.x, 2), round(bmin.y, 2), round(bmin.z, 2)],
            "max_mm": [round(bmax.x, 2), round(bmax.y, 2), round(bmax.z, 2)],
            "manifold": total_open_edges == 0 and total_non_manifold_edges == 0 and total_inverted_shells == 0 and not nesting["uncertain_nesting"],
            "open_edges": total_open_edges,
            "non_manifold_edges": total_non_manifold_edges,
            "degenerate_faces": total_degenerate,
            "inverted_shells": total_inverted_shells,
            "floating_shells": total_floating_shells,
            "overhang_area_mm2": round(total_overhang_area, 2),
            "overhang_pct": round(100.0 * total_overhang_area / max(total_surface_area, 1.0), 2),
            "worst_overhang_deg": round(worst_overhang_deg, 1),
            "min_wall_mm": round(min_wall_thickness, 3) if min_wall_thickness is not None else None,
            "bed_contact_mm2": round(total_footprint_area, 2),
            "volume_mm3": round(total_volume, 1),
            "fill_ratio": round(fill_ratio, 3),
            "height_to_base_ratio": round(height_to_base, 2),
            "nozzle_mm": nozzle,
            "overhang_threshold_deg": overhang_deg,
        },
        "issues": issues,
        "parts": parts_report,
    }
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import adhesion
    adhesion.assess(report)
    return report, face_tags


def _make_mat(name, rgba):
    mat = bpy.data.materials.new(name=name)
    mat.diffuse_color = rgba
    mat.roughness = 0.45
    return mat


def render_diagnostic_sheet(objs, face_tags, out_png):
    """Render a 2x2 color-coded diagnostic sheet (front-iso, back-iso, underside, top) with legend."""
    bmin, bmax = assembly_bounds(objs)
    center = (bmin + bmax) * 0.5
    size = bmax - bmin
    radius = max(size.length * 0.5, 1.0)

    # Create color-coded materials
    mat_ok = _make_mat("pp_ok", (0.76, 0.78, 0.82, 1.0))
    mat_nm = _make_mat("pp_non_manifold", (0.94, 0.14, 0.14, 1.0))      # Red
    mat_thin = _make_mat("pp_thin", (0.90, 0.12, 0.58, 1.0))            # Magenta
    mat_float = _make_mat("pp_floating", (0.06, 0.78, 0.90, 1.0))       # Cyan
    mat_over = _make_mat("pp_overhang", (0.97, 0.52, 0.06, 1.0))        # Orange
    mats = [mat_ok, mat_nm, mat_thin, mat_float, mat_over]

    for ob in objs:
        ob.data.materials.clear()
        for m in mats:
            ob.data.materials.append(m)
        tags = face_tags.get(ob.name, {})
        nm = tags.get("non_manifold", set()) | tags.get("inverted", set())
        thin = tags.get("thin_crit", set()) | tags.get("thin_warn", set())
        flt = tags.get("floating", set())
        ovh = tags.get("overhang", set())
        for poly in ob.data.polygons:
            i = poly.index
            if i in nm:
                poly.material_index = 1
            elif i in flt:
                poly.material_index = 3
            elif i in thin:
                poly.material_index = 2
            elif i in ovh:
                poly.material_index = 4
            else:
                poly.material_index = 0
        ob.data.update()

    # Add a subtle reference build plate plane at Z = min_z
    plate_size = max(size.x, size.y, 20.0) * 1.35
    bpy.ops.mesh.primitive_plane_add(size=plate_size, location=(center.x, center.y, bmin.z - 0.05))
    plate = bpy.context.active_object
    plate.name = "_pp_plate"
    plate_mat = _make_mat("pp_plate", (0.18, 0.20, 0.24, 1.0))
    plate.data.materials.append(plate_mat)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = "WORLD"
    scene.display.shading.show_object_outline = True
    scene.display.shading.object_outline_color = (0.08, 0.09, 0.11)
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    scene.world.color = (0.11, 0.12, 0.15)

    w, h = 640, 480
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    cam_data = bpy.data.cameras.new("pp_cam")
    cam_data.lens = 50.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = max(10000.0, radius * 50.0)
    cam = bpy.data.objects.new("pp_cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    dist = radius * 3.1
    # 4 views: Front-Right Iso, Back-Left Iso, Underside (plate hidden so overhangs show!), Top-Down
    views = [
        ("front_iso", Vector((0.85, -1.0, 0.72)).normalized(), True),
        ("back_iso", Vector((-0.85, 1.0, 0.72)).normalized(), True),
        ("underside", Vector((0.75, -0.85, -0.80)).normalized(), False),
        ("top", Vector((0.0, -0.15, 1.0)).normalized(), True),
    ]

    tmpdir = tempfile.mkdtemp(prefix="pp-render-")
    tiles = []
    for name, direction, show_plate in views:
        plate.hide_render = not show_plate
        cam.location = center + direction * dist
        look = (center - cam.location).to_track_quat("-Z", "Y")
        cam.rotation_euler = look.to_euler()
        tile_path = os.path.join(tmpdir, f"{name}.png")
        scene.render.filepath = tile_path
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(tile_path)
        arr = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        tiles.append(arr)
        bpy.data.images.remove(img)

    # Composite into 2x2 grid + 44px legend bar at bottom (Blender image origin is bottom-left)
    bar_h = 44
    out_w = w * 2
    out_h = h * 2 + bar_h
    canvas = np.zeros((out_h, out_w, 4), dtype=np.float32)
    canvas[:, :, 0] = 0.08
    canvas[:, :, 1] = 0.09
    canvas[:, :, 2] = 0.11
    canvas[:, :, 3] = 1.0

    # Top row: front_iso (left), back_iso (right)
    canvas[bar_h + h : bar_h + 2 * h, 0:w, :] = tiles[0]
    canvas[bar_h + h : bar_h + 2 * h, w : 2 * w, :] = tiles[1]
    # Bottom row: underside (left), top (right)
    canvas[bar_h : bar_h + h, 0:w, :] = tiles[2]
    canvas[bar_h : bar_h + h, w : 2 * w, :] = tiles[3]

    # Subtle 2px divider lines between quadrants
    div_col = np.array([0.22, 0.24, 0.29, 1.0], dtype=np.float32)
    canvas[bar_h + h - 1 : bar_h + h + 1, :, :] = div_col
    canvas[bar_h:, w - 1 : w + 1, :] = div_col
    canvas[bar_h - 1 : bar_h + 1, :, :] = div_col

    # Color swatches in the bottom legend bar: Gray=OK, Red=Manifold/Hole, Orange=Overhang, Magenta=Thin, Cyan=Floating
    swatches = [
        (0.76, 0.78, 0.82, 1.0),
        (0.94, 0.14, 0.14, 1.0),
        (0.97, 0.52, 0.06, 1.0),
        (0.90, 0.12, 0.58, 1.0),
        (0.06, 0.78, 0.90, 1.0),
    ]
    labels = ["OK", "MANIFOLD/HOLE", "OVERHANG", "THIN WALL", "FLOATING"]
    # Draw crisp swatch squares + tiny pixel-font labels
    _draw_legend(canvas, swatches, labels, bar_h)

    out_img = bpy.data.images.new("pp_sheet", width=out_w, height=out_h, alpha=True)
    out_img.pixels.foreach_set(canvas.ravel())
    out_img.filepath_raw = os.path.abspath(out_png)
    out_img.file_format = "PNG"
    out_img.save()

    # Clean up temporary plate and camera
    bpy.data.objects.remove(plate, do_unlink=True)
    bpy.data.objects.remove(cam, do_unlink=True)
    for f in os.listdir(tmpdir):
        try:
            os.remove(os.path.join(tmpdir, f))
        except OSError:
            pass
    try:
        os.rmdir(tmpdir)
    except OSError:
        pass


# Minimal 5x7 uppercase bitmap font for clean zero-dependency legend & view labels
_FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def _draw_text(canvas, x, y_top, text, color=(0.90, 0.92, 0.96, 1.0), scale=2):
    """Draw uppercase text onto a bottom-up RGBA float32 canvas."""
    h, w, _ = canvas.shape
    cx = x
    col = np.array(color, dtype=np.float32)
    for ch in text.upper():
        glyph = _FONT.get(ch, _FONT[" "])
        for ry, row in enumerate(glyph):
            for rx, bit in enumerate(row):
                if bit == "1":
                    py = y_top - ry * scale
                    px = cx + rx * scale
                    if 0 <= py - scale + 1 and py < h and 0 <= px and px + scale <= w:
                        canvas[py - scale + 1 : py + 1, px : px + scale, :] = col
        cx += 6 * scale


def _draw_legend(canvas, swatches, labels, bar_h):
    h, w, _ = canvas.shape
    # Quadrant labels in top-left of each tile
    _draw_text(canvas, 14, h - 14, "FRONT ISO", scale=2)
    _draw_text(canvas, w // 2 + 14, h - 14, "BACK ISO", scale=2)
    _draw_text(canvas, 14, bar_h + (h - bar_h) // 2 - 14, "UNDERSIDE", scale=2)
    _draw_text(canvas, w // 2 + 14, bar_h + (h - bar_h) // 2 - 14, "TOP", scale=2)

    # Legend swatches along bottom bar
    x = 24
    for rgba, label in zip(swatches, labels):
        canvas[12:32, x : x + 20, :] = np.array(rgba, dtype=np.float32)
        _draw_text(canvas, x + 28, 29, label, scale=2)
        x += 28 + len(label) * 12 + 34


def _drop_to_bed(objs):
    bmin, _ = assembly_bounds(objs)
    if abs(bmin.z) > 1e-6:
        shift = Matrix.Translation((0.0, 0.0, -bmin.z))
        for ob in objs:
            ob.data.transform(shift)
            ob.data.update()
        return -bmin.z
    return 0.0


def _score_orientation(bm_combined, rot_mat, overhang_deg=45.0):
    """Score a candidate rotation: higher bed contact area & lower overhang area is better."""
    overhang_nz = -math.sin(math.radians(overhang_deg))
    rot3 = rot_mat.to_3x3()
    zs = [(rot_mat @ v.co).z for v in bm_combined.verts]
    min_z = min(zs)
    max_z = max(zs)
    height = max_z - min_z
    bed_area = 0.0
    over_area = 0.0
    for f in bm_combined.faces:
        area = f.calc_area()
        if area < 1e-6:
            continue
        nz = (rot3 @ f.normal).z
        f_zs = [(rot_mat @ v.co).z for v in f.verts]
        if max(f_zs) <= min_z + 0.25 and nz < -0.92:
            bed_area += area
        elif min(f_zs) > min_z + 0.25 and nz < overhang_nz:
            over_area += area
    return bed_area - 2.5 * over_area - 0.15 * height, bed_area, over_area


def _auto_orient(objs, overhang_deg=45.0):
    """Find best printable orientation from 6 axis directions + largest planar face clusters."""
    bm = bmesh.new()
    for ob in objs:
        bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()

    # Quantize face normals to collect largest planar normal directions
    buckets = collections.defaultdict(float)
    bucket_vec = {}
    for f in bm.faces:
        a = f.calc_area()
        if a < 1e-4:
            continue
        n = f.normal.normalized()
        key = (round(n.x, 1), round(n.y, 1), round(n.z, 1))
        buckets[key] += a
        bucket_vec[key] = n

    candidates = [
        ("identity", Matrix.Identity(4)),
        ("flip_180_x", Matrix.Rotation(math.pi, 4, "X")),
        ("rot_+90_x", Matrix.Rotation(math.pi / 2, 4, "X")),
        ("rot_-90_x", Matrix.Rotation(-math.pi / 2, 4, "X")),
        ("rot_+90_y", Matrix.Rotation(math.pi / 2, 4, "Y")),
        ("rot_-90_y", Matrix.Rotation(-math.pi / 2, 4, "Y")),
    ]
    down = Vector((0.0, 0.0, -1.0))
    top_planes = sorted(buckets.items(), key=lambda kv: -kv[1])[:6]
    for idx, (k, _) in enumerate(top_planes):
        n = bucket_vec[k]
        q = n.rotation_difference(down)
        candidates.append((f"plane_{idx}", q.to_matrix().to_4x4()))

    best_name, best_mat, best_score = "identity", Matrix.Identity(4), -1e18
    for cname, cmat in candidates:
        sc, _, _ = _score_orientation(bm, cmat, overhang_deg)
        if sc > best_score:
            best_score = sc
            best_name = cname
            best_mat = cmat
    bm.free()

    if best_name != "identity":
        for ob in objs:
            ob.data.transform(best_mat)
            ob.data.update()
    _drop_to_bed(objs)
    return best_name


def _select_targets(objs, part_regex):
    if not part_regex:
        return list(objs)
    rx = re.compile(part_regex, re.I)
    hits = [o for o in objs if rx.search(o.name)]
    if not hits:
        raise ValueError(f"No part/object matched regex {part_regex!r}. Available: {[o.name for o in objs]}")
    return hits


def cmd_check(args):
    objs = load_model(args.input)
    bvol = tuple(float(x) for x in args.build_volume.split(",")) if args.build_volume else None
    report, face_tags = analyze_scene(objs, nozzle=args.nozzle, overhang_deg=args.overhang, build_volume=bvol)
    if args.render:
        render_diagnostic_sheet(objs, face_tags, args.render)
        report["render"] = os.path.abspath(args.render)
    print(json.dumps(report, indent=2))


def cmd_repair(args):
    objs = load_model(args.input)
    before, _ = analyze_scene(objs, nozzle=args.nozzle, overhang_deg=args.overhang)
    actions = []
    targets = _select_targets(objs, args.part)

    do_holes = args.fix_all or args.fill_holes
    do_normals = args.fix_all or args.fix_normals
    do_drop = args.fix_all or args.drop_to_bed

    if do_holes or do_normals or args.solidify or args.remesh:
        for part in before["parts"]:
            if part["name"] in {ob.name for ob in targets} and (part["nested_shells"] or part["uncertain_nesting"]):
                raise ValueError("Nested or uncertain shells. Inspect internal voids in CAD before repair.")
    if do_holes or do_normals:
        for ob in targets:
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            if do_holes:
                bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.001)
                bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=1e-5)
                loose = [v for v in bm.verts if len(v.link_edges) == 0]
                if loose:
                    bmesh.ops.delete(bm, geom=loose, context="VERTS")
                open_edges = [e for e in bm.edges if len(e.link_faces) == 1]
                if open_edges:
                    bmesh.ops.holes_fill(bm, edges=open_edges, sides=args.max_hole_sides)
            if do_normals:
                bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            bm.to_mesh(ob.data)
            ob.data.update()
            bm.free()
        if do_holes:
            actions.append(f"cleaned duplicates/degenerates & filled holes (max {args.max_hole_sides} sides)")
        if do_normals:
            actions.append("recalculated outward normals")

    if args.solidify:
        for ob in targets:
            mod = ob.modifiers.new(name="pp_solidify", type="SOLIDIFY")
            mod.thickness = args.solidify
            mod.offset = 0.0
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.modifier_apply(modifier=mod.name)
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            bm.to_mesh(ob.data)
            ob.data.update()
            bm.free()
        actions.append(f"solidified by {args.solidify} mm")

    if args.remesh:
        for ob in targets:
            mod = ob.modifiers.new(name="pp_remesh", type="REMESH")
            mod.mode = "VOXEL"
            mod.voxel_size = args.remesh
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.modifier_apply(modifier=mod.name)
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            bm.to_mesh(ob.data)
            ob.data.update()
            bm.free()
        actions.append(f"voxel remeshed at {args.remesh} mm")

    if args.auto_orient:
        chosen = _auto_orient(objs, overhang_deg=args.overhang)
        actions.append(f"auto-oriented ({chosen}) and dropped to bed")
    elif do_drop:
        dz = _drop_to_bed(objs)
        if abs(dz) > 1e-4:
            actions.append(f"dropped to bed (Z shift {dz:+.2f} mm)")

    save_model(objs, args.output)
    after, after_tags = analyze_scene(objs, nozzle=args.nozzle, overhang_deg=args.overhang)
    if args.render:
        render_diagnostic_sheet(objs, after_tags, args.render)
    out = {
        "input": os.path.abspath(args.input),
        "output": os.path.abspath(args.output),
        "actions": actions,
        "before": before["summary"],
        "after": after["summary"],
        "remaining_issues": after["issues"],
    }
    if args.render:
        out["render"] = os.path.abspath(args.render)
    print(json.dumps(out, indent=2))


def _apply_boolean(target, cutter, operation):
    mod = target.modifiers.new(name="pp_bool", type="BOOLEAN")
    mod.operation = operation
    mod.solver = "EXACT"
    mod.object = cutter
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    bm = bmesh.new()
    bm.from_mesh(target.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(target.data)
    target.data.update()
    bm.free()


def cmd_edit_mesh(args):
    objs = load_model(args.input)
    before, _ = analyze_scene(objs, nozzle=args.nozzle, overhang_deg=args.overhang)
    targets = _select_targets(objs, args.part)
    actions = []

    # 1. Scaling / target dimensions
    bmin, bmax = assembly_bounds(targets)
    cur_size = bmax - bmin
    sx = sy = sz = 1.0
    if args.scale:
        sx = sy = sz = args.scale
    elif args.scale_xyz:
        sx, sy, sz = [float(x) for x in args.scale_xyz.split(",")]
    elif args.size_x or args.size_y or args.size_z:
        rx = args.size_x / cur_size.x if args.size_x and cur_size.x > 0 else None
        ry = args.size_y / cur_size.y if args.size_y and cur_size.y > 0 else None
        rz = args.size_z / cur_size.z if args.size_z and cur_size.z > 0 else None
        given = [r for r in (rx, ry, rz) if r is not None]
        if len(given) == 1:
            sx = sy = sz = given[0]
        else:
            sx, sy, sz = rx or 1.0, ry or 1.0, rz or 1.0
    if (sx, sy, sz) != (1.0, 1.0, 1.0):
        center = (bmin + bmax) * 0.5
        smat = Matrix.Translation(center) @ Matrix.Diagonal((sx, sy, sz, 1.0)) @ Matrix.Translation(-center)
        for ob in targets:
            ob.data.transform(smat)
            ob.data.update()
        actions.append(f"scaled ({sx:.4f}, {sy:.4f}, {sz:.4f})")

    # 2. Rotation
    if args.rotate_xyz:
        rx, ry, rz = [math.radians(float(x)) for x in args.rotate_xyz.split(",")]
        bmin, bmax = assembly_bounds(targets)
        center = (bmin + bmax) * 0.5
        rmat = (
            Matrix.Translation(center)
            @ Matrix.Rotation(rz, 4, "Z")
            @ Matrix.Rotation(ry, 4, "Y")
            @ Matrix.Rotation(rx, 4, "X")
            @ Matrix.Translation(-center)
        )
        for ob in targets:
            ob.data.transform(rmat)
            ob.data.update()
        actions.append(f"rotated ({args.rotate_xyz} deg)")

    # 3. Tolerance / clearance offset (uniform or XY-only)
    if args.offset or args.offset_xy:
        amt = args.offset if args.offset else args.offset_xy
        xy_only = bool(args.offset_xy)
        for ob in targets:
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            bm.normal_update()
            for v in bm.verts:
                n = v.normal.copy()
                if xy_only:
                    n.z = 0.0
                if n.length > 1e-6:
                    n.normalize()
                    v.co += n * amt
            bm.to_mesh(ob.data)
            ob.data.update()
            bm.free()
        actions.append(f"{'XY' if xy_only else 'uniform'} surface offset by {amt:+.3f} mm")

    # 4. Flatten bottom (bisect plane cut at min_z + MM, keep top, cap watertight)
    if args.flatten_bottom:
        bmin, _ = assembly_bounds(targets)
        cut_z = bmin.z + args.flatten_bottom
        for ob in targets:
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
            ret = bmesh.ops.bisect_plane(
                bm, geom=geom, plane_co=(0.0, 0.0, cut_z), plane_no=(0.0, 0.0, 1.0),
                clear_inner=True,
            )
            cut_edges = [g for g in ret["geom_cut"] if isinstance(g, bmesh.types.BMEdge)]
            if cut_edges:
                bmesh.ops.edgenet_fill(bm, edges=cut_edges)
                bmesh.ops.triangulate(bm, faces=bm.faces[:])
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            bm.to_mesh(ob.data)
            ob.data.update()
            bm.free()
        actions.append(f"flattened bottom by {args.flatten_bottom} mm")

    # 5. Plane cut at Z
    if args.cut_z is not None:
        keep_top = args.keep == "top"
        for ob in targets:
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
            ret = bmesh.ops.bisect_plane(
                bm, geom=geom, plane_co=(0.0, 0.0, args.cut_z), plane_no=(0.0, 0.0, 1.0),
                clear_inner=keep_top, clear_outer=not keep_top,
            )
            cut_edges = [g for g in ret["geom_cut"] if isinstance(g, bmesh.types.BMEdge)]
            if cut_edges:
                bmesh.ops.edgenet_fill(bm, edges=cut_edges)
                bmesh.ops.triangulate(bm, faces=bm.faces[:])
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            bm.to_mesh(ob.data)
            ob.data.update()
            bm.free()
        actions.append(f"plane cut at Z={args.cut_z} mm (kept {args.keep})")

    # 6. Boolean cylindrical holes (X,Y,Z,DIA,DEPTH[,AXIS])
    for spec in args.add_hole:
        parts = spec.split(",")
        if len(parts) < 5:
            raise ValueError(f"--add-hole expects X,Y,Z,DIA,DEPTH[,AXIS], got {spec!r}")
        x, y, z, dia, depth = [float(p) for p in parts[:5]]
        axis = parts[5].upper() if len(parts) > 5 else "Z"
        rot = (0.0, 0.0, 0.0)
        if axis == "X":
            rot = (0.0, math.pi / 2, 0.0)
        elif axis == "Y":
            rot = (math.pi / 2, 0.0, 0.0)
        for ob in targets:
            bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=dia * 0.5, depth=depth, location=(x, y, z), rotation=rot)
            cutter = bpy.context.active_object
            _apply_boolean(ob, cutter, "DIFFERENCE")
        actions.append(f"cut hole dia={dia} mm depth={depth} mm at ({x},{y},{z}) axis={axis}")

    # 7. Boolean rectangular pocket / box cut (X,Y,Z,W,D,H)
    for spec in args.add_box_cut:
        parts = spec.split(",")
        if len(parts) != 6:
            raise ValueError(f"--add-box-cut expects X,Y,Z,W,D,H, got {spec!r}")
        x, y, z, w, d, h = [float(p) for p in parts]
        for ob in targets:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, y, z))
            cutter = bpy.context.active_object
            cutter.scale = (w, d, h)
            bpy.context.view_layer.objects.active = cutter
            bpy.ops.object.transform_apply(scale=True)
            _apply_boolean(ob, cutter, "DIFFERENCE")
        actions.append(f"cut box {w}x{d}x{h} mm at ({x},{y},{z})")

    # 8. Boolean cylindrical boss / peg (X,Y,Z,DIA,HEIGHT[,AXIS])
    for spec in args.add_boss:
        parts = spec.split(",")
        if len(parts) < 5:
            raise ValueError(f"--add-boss expects X,Y,Z,DIA,HEIGHT[,AXIS], got {spec!r}")
        x, y, z, dia, height = [float(p) for p in parts[:5]]
        axis = parts[5].upper() if len(parts) > 5 else "Z"
        rot = (0.0, 0.0, 0.0)
        if axis == "X":
            rot = (0.0, math.pi / 2, 0.0)
        elif axis == "Y":
            rot = (math.pi / 2, 0.0, 0.0)
        for ob in targets:
            bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=dia * 0.5, depth=height, location=(x, y, z), rotation=rot)
            boss = bpy.context.active_object
            _apply_boolean(ob, boss, "UNION")
        actions.append(f"added boss dia={dia} mm height={height} mm at ({x},{y},{z}) axis={axis}")

    if not args.no_drop_to_bed:
        dz = _drop_to_bed(objs)
        if abs(dz) > 1e-4:
            actions.append(f"dropped to bed (Z shift {dz:+.2f} mm)")

    save_model(objs, args.output)
    after, after_tags = analyze_scene(objs, nozzle=args.nozzle, overhang_deg=args.overhang)
    if args.render:
        render_diagnostic_sheet(objs, after_tags, args.render)
    out = {
        "input": os.path.abspath(args.input),
        "output": os.path.abspath(args.output),
        "actions": actions,
        "before": before["summary"],
        "after": after["summary"],
        "remaining_issues": after["issues"],
    }
    if args.render:
        out["render"] = os.path.abspath(args.render)
    print(json.dumps(out, indent=2))


# --- Journal snapshot: compact mesh + per-vertex change against the previous step ---

def _b64(arr):
    import base64
    return base64.b64encode(np.ascontiguousarray(arr).tobytes()).decode("ascii")


def _scene_arrays(objs, max_tris):
    """Triangulated positions/indices of all parts, decimated for viewing when very dense."""
    total = 0
    for ob in objs:
        total += sum(max(len(p.vertices) - 2, 1) for p in ob.data.polygons)
    ratio = min(1.0, max_tris / max(total, 1))
    if ratio < 1.0:
        for ob in objs:
            mod = ob.modifiers.new(name="pm_view_decimate", type="DECIMATE")
            mod.ratio = ratio
    dg = bpy.context.evaluated_depsgraph_get()
    pos_list, idx_list, off = [], [], 0
    for ob in objs:
        bm = bmesh.new()
        bm.from_object(ob, dg)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.verts.index_update()
        co = np.array([v.co[:] for v in bm.verts], dtype=np.float32).reshape(-1, 3)
        tri = np.array([[v.index for v in f.verts] for f in bm.faces], dtype=np.uint32).reshape(-1, 3)
        bm.free()
        pos_list.append(co)
        idx_list.append(tri + off)
        off += len(co)
    return np.concatenate(pos_list), np.concatenate(idx_list), total, ratio < 1.0


def cmd_snapshot(args):
    objs = load_model(args.input)
    report, _ = analyze_scene(objs, nozzle=args.nozzle, overhang_deg=args.overhang)
    pos, idx, full_tris, decimated = _scene_arrays(objs, args.max_tris)
    np.savez(args.out_npz, pos=pos, idx=idx)
    mesh = {"pos": _b64(pos), "idx": _b64(idx), "verts": int(len(pos)), "tris": int(len(idx))}
    max_change = None
    if args.prev and os.path.exists(args.prev):
        prev = np.load(args.prev)
        bvh = BVHTree.FromPolygons([tuple(v) for v in prev["pos"].tolist()], [tuple(t) for t in prev["idx"].tolist()])
        frm = np.empty_like(pos)
        dist = np.zeros(len(pos), dtype=np.float32)
        for i, v in enumerate(pos):
            loc, _n, _i, d = bvh.find_nearest(Vector(v.tolist()))
            if loc is None:
                frm[i] = v
            else:
                frm[i] = loc[:]
                dist[i] = d
        mesh["from"] = _b64(frm)
        mesh["dist"] = _b64(dist)
        # Material that was removed leaves no vertex on the new shape, so measure the other way too.
        cur = BVHTree.FromPolygons([tuple(v) for v in pos.tolist()], [tuple(t) for t in idx.tolist()])
        removed = 0.0
        for v in prev["pos"]:
            hit = cur.find_nearest(Vector(v.tolist()))
            if hit[0] is not None and hit[3] > removed:
                removed = hit[3]
        added = float(dist.max()) if len(dist) else 0.0
        max_change = max(added, removed)
        mesh["max_change_mm"] = round(max_change, 3)
        mesh["max_added_mm"] = round(added, 3)
        mesh["max_removed_mm"] = round(removed, 3)
    with open(args.out_json, "w") as f:
        json.dump(mesh, f)
    out = {
        "summary": report["summary"],
        "issues": [{"severity": i["severity"], "code": i["code"], "summary": i["summary"]} for i in report["issues"]],
        "full_triangles": int(full_tris),
        "view_triangles": int(len(idx)),
        "decimated": decimated,
        "max_change_mm": None if max_change is None else round(max_change, 3),
    }
    print(json.dumps(out))


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="3D Print Max (print-edit) Blender mesh engine")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check")
    c.add_argument("input")
    c.add_argument("--nozzle", type=float, default=0.4)
    c.add_argument("--overhang", type=float, default=45.0)
    c.add_argument("--build-volume", default="256,256,256")
    c.add_argument("--render", help="write 2x2 color-coded diagnostic PNG")
    c.set_defaults(fn=cmd_check)

    r = sub.add_parser("repair")
    r.add_argument("input")
    r.add_argument("output")
    r.add_argument("--part")
    r.add_argument("--fix-all", action="store_true")
    r.add_argument("--fix-normals", action="store_true")
    r.add_argument("--fill-holes", action="store_true")
    r.add_argument("--max-hole-sides", type=int, default=64)
    r.add_argument("--drop-to-bed", action="store_true")
    r.add_argument("--auto-orient", action="store_true")
    r.add_argument("--solidify", type=float)
    r.add_argument("--remesh", type=float)
    r.add_argument("--nozzle", type=float, default=0.4)
    r.add_argument("--overhang", type=float, default=45.0)
    r.add_argument("--render")
    r.set_defaults(fn=cmd_repair)

    e = sub.add_parser("edit-mesh")
    e.add_argument("input")
    e.add_argument("output")
    e.add_argument("--part")
    e.add_argument("--scale", type=float)
    e.add_argument("--scale-xyz")
    e.add_argument("--size-x", type=float)
    e.add_argument("--size-y", type=float)
    e.add_argument("--size-z", type=float)
    e.add_argument("--rotate-xyz")
    e.add_argument("--offset", type=float)
    e.add_argument("--offset-xy", type=float)
    e.add_argument("--flatten-bottom", type=float)
    e.add_argument("--cut-z", type=float)
    e.add_argument("--keep", choices=("top", "bottom"), default="top")
    e.add_argument("--add-hole", action="append", default=[])
    e.add_argument("--add-box-cut", action="append", default=[])
    e.add_argument("--add-boss", action="append", default=[])
    e.add_argument("--no-drop-to-bed", action="store_true")
    e.add_argument("--nozzle", type=float, default=0.4)
    e.add_argument("--overhang", type=float, default=45.0)
    e.add_argument("--render")
    e.set_defaults(fn=cmd_edit_mesh)

    sn = sub.add_parser("snapshot")
    sn.add_argument("input")
    sn.add_argument("out_json")
    sn.add_argument("out_npz")
    sn.add_argument("--prev")
    sn.add_argument("--max-tris", type=int, default=150000)
    sn.add_argument("--nozzle", type=float, default=0.4)
    sn.add_argument("--overhang", type=float, default=45.0)
    sn.set_defaults(fn=cmd_snapshot)

    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
