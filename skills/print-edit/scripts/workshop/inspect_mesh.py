"""Sample visible features, trace planar silhouettes and pack rectangular envelopes."""

from core import bounded, require, load, extrude, save, check, hash_file
import math
import numpy as np
import trimesh as tm
import surface
import printer_options
from shapely.geometry import Polygon


def configure(tool):
    surface.configure(tool)
    parts = tool("pieces")
    parts.add_argument("model")
    parts.set_defaults(run=pieces)
    t = tool("trace")
    t.add_argument("photo")
    scale = t.add_mutually_exclusive_group(required=True)
    scale.add_argument("--width", type=float, help="Measured outside width of the silhouette in mm")
    scale.add_argument("--reference", nargs=5, type=float, metavar=("X1", "Y1", "X2", "Y2", "MM"))
    t.add_argument("--thickness", required=True, type=float)
    t.add_argument("--check-height", type=float)
    t.add_argument("--tolerance", type=float, default=0.25)
    t.add_argument("--light-part", action="store_true")
    t.set_defaults(run=trace)
    for name in ("analyze", "layout"):
        cmd = tool(name, out=name == "layout")
        cmd.add_argument(
            "--bed",
            type=float,
            nargs=3,
            default=None,
            metavar=("X", "Y", "Z"),
            help="Usable envelope in mm",
        )
        cmd.add_argument("--margin", type=float, default=5)
        cmd.add_argument("--angle", type=float, default=45, help="Overhang threshold from vertical")
        if name == "analyze":
            cmd.add_argument("model")
            printer_options.configure(cmd)
            cmd.add_argument("--wall", type=float, help="Screen walls below this mm width (default two nozzle diameters)")
            cmd.add_argument("--gap", type=float, default=0.3)
            cmd.set_defaults(run=analyze)
        else:
            cmd.add_argument("models", nargs="+")
            cmd.add_argument("--show-face", choices=surface.FACES)
            cmd.add_argument("--surface", action="store_true")
            surface.hardware_options(cmd, benchmark=True)
            cmd.add_argument("--material",choices=("pla","petg","tpu"),default="pla")
            cmd.add_argument(
                "--groups",
                nargs="+",
                help="One spool or material key per model. Different keys use separate plates.",
            )
            cmd.add_argument("--spacing", type=float, default=6)
            cmd.add_argument("--copies", type=int, default=1)
            cmd.add_argument("--upright", action="store_true")
            cmd.add_argument(
                "--benchmark-a1",
                action="store_true",
                help="Use Bambu Studio offline to compare normal and tree support",
            )
            cmd.set_defaults(run=layout)


def trace(a, folder):
    import cv2

    im = cv2.imread(a.photo, cv2.IMREAD_GRAYSCALE)
    require(im is not None, "Unreadable photo")
    h, w = im.shape
    th, mask = cv2.threshold(
        im, 0, 255, (cv2.THRESH_BINARY if a.light_part else cv2.THRESH_BINARY_INV) | cv2.THRESH_OTSU
    )
    contours, tree = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    require(tree is not None, "No foreground")
    root = max(range(len(contours)), key=lambda i: cv2.contourArea(contours[i]))
    x, y, width, height = cv2.boundingRect(contours[root])
    require(
        x > 0 and y > 0 and x + width < w and y + height < h and min(width, height) >= 40,
        "Clipped, tiny or inverted silhouette",
    )
    if a.width:
        unit = bounded(a.width) / (width - 1)
    else:
        x1, y1, x2, y2, mm = a.reference
        length = math.hypot(x1 - x2, y1 - y2)
        require(
            0 <= min(x1, x2) <= max(x1, x2) < w and 0 <= min(y1, y2) <= max(y1, y2) < h and length >= 20,
            "Use a longer in-frame reference",
        )
        unit = bounded(mm) / length
    indices = [
        i
        for i, c in enumerate(contours)
        if cv2.contourArea(c) >= max(9, cv2.contourArea(contours[root]) * 0.0001)
    ]
    require(
        all(i == root or tree[0, i, 3] == root for i in indices),
        "Multiple objects or nested islands. Isolate one flat silhouette.",
    )
    outlines = [cv2.approxPolyDP(contours[i], 0.8, True) for i in [root] + [i for i in indices if i != root]]
    rgb = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    cv2.drawContours(rgb, outlines, -1, (30, 40, 255), 2)
    require(cv2.imwrite(str(folder / "outline.png"), rgb), "Could not write check image")
    points = [(c[:, 0, :] - [x, y + height - 1]) * [unit, -unit] for c in outlines]
    poly = Polygon(points[0], points[1:])
    m = extrude(poly, bounded(a.thickness))
    error = None
    if a.check_height is not None:
        error = abs(m.extents[1] - bounded(a.check_height))
        require(
            error <= bounded(a.tolerance),
            "Measured height disagrees. Recheck perspective, outline and scale.",
        )
    require(abs(m.extents[0] - (width - 1) * unit) <= unit * 2, "Outline lost a width extremum")
    return dict(
        file=save(folder, "traced", m),
        photo_sha256=hash_file(a.photo),
        mm_per_pixel=unit,
        holes=len(points) - 1,
        ignored_contours=len(contours) - len(indices),
        height_error_mm=error,
        instructions="Review outline.png against the original. Verify all holes, lengths and thickness with calipers. Perspective, hidden geometry and subpixel features remain unknown.",
    )


def usable(a):
    bed = np.array([bounded(n, 1, 5000) for n in a.bed])
    bed[:2] -= 2 * bounded(a.margin, 0, 500)
    require(min(bed) > 0, "Margin consumes plate")
    return bed


def placement(a, bed, w, h, x=0, y=0, new_row=True):
    if x + w > bed[0] + 1e-6 or y + h > bed[1] + 1e-6:
        return None
    bounds = getattr(a,"keepout",None)
    if not bounds:
        return x,y
    # x and y are relative to the usable bed origin. Keep the same margin
    # on the inside of excluded regions as around the plate perimeter.
    left,bottom,right,top = bounds
    if x+w+2*a.margin<=left or x>=right or y+h+2*a.margin<=bottom or y>=top:
        return x,y
    if right+w<=bed[0]+1e-6:
        return right,y
    if new_row and top+h<=bed[1]+1e-6:
        return x,top
    return None


def directions(m, a):
    results = []
    bed = usable(a)
    threshold = -math.sin(math.radians(bounded(a.angle, 1, 89)))
    for idx, u in enumerate(np.vstack([np.eye(3), -np.eye(3)])):
        if getattr(a, "upright", False) and idx != 2:
            continue
        rot = tm.geometry.align_vectors(u, [0, 0, 1])
        pts = m.vertices @ rot[:3, :3].T
        size = np.ptp(pts, axis=0)
        ok = size[2] <= bed[2] and any(placement(a,bed,w,h) is not None
                                       for w,h in (size[:2],size[:2][::-1]))
        nz = m.face_normals @ u
        z = pts[:, 2] - min(pts[:, 2])
        base = (z[m.faces].max(axis=1) < 0.005) & (nz < -0.99)
        contact = m.area_faces[base].sum()
        over = (nz < threshold) & ~base
        down = m.area_faces[over] * -nz[over]
        projected = down.sum()
        proxy = np.dot(down, z[m.faces[over]].mean(axis=1))
        stability_risk = bool(contact < max(0.5, 0.01 * size[0] * size[1]) or size[2] > 6 * min(size[:2]))
        score = proxy + 2 * projected + size[2] + (size[0] * size[1]) / (1 + contact)
        results.append(
            dict(
                up=("+", "-")[idx // 3] + "XYZ"[idx % 3],
                fits=bool(ok),
                size_mm=size,
                stability_risk=stability_risk,
                bed_mm2=contact,
                projected_overhang_mm2=projected,
                unsupported_column_proxy_mm3=proxy,
                score=score,
                rotation=rot,
            )
        )
    return sorted(results, key=lambda item: (not item["fits"], item["stability_risk"], item["score"]))


def sample(m, sign, limit, horizontal_axis=None):
    # Area-weighted rays from triangle interiors. Retain precise witness locations.
    rng = np.random.default_rng(19)
    weights = m.area_faces
    if horizontal_axis is not None:
        weights = np.where(abs(m.face_normals[:, horizontal_axis]) < .05, weights, 0.)
    n = min(int(np.count_nonzero(weights)), 2000)
    ids = rng.choice(len(m.faces), size=n, replace=False, p=weights / weights.sum()) if n else []
    points = m.triangles_center[ids]
    axes = m.face_normals[ids] * sign
    distances = []
    for first in range(0, n, 64):
        starts = points[first : first + 64]
        hit, rays, faces = m.ray.intersects_location(
            starts + axes[first : first + 64] * 1.0e-5, axes[first : first + 64], multiple_hits=False
        )
        if not len(hit):
            continue
        for k, d in enumerate(np.linalg.norm(hit - starts[rays], axis=1)):
            r = rays[k]
            if 1.0e-5 < d < limit and m.face_normals[faces[k]].dot(axes[first + r]) * sign < -0.5:
                distances.append((float(d), first + r, hit[k]))
    distances.sort(key=lambda x: x[0])
    return dict(
        sampled_faces=n,
        below_threshold=len(distances),
        threshold_mm=limit,
        witnesses=[dict(mm=d, xyz=points[i], opposite_xyz=hit) for d, i, hit in distances[:8]],
    )


def bores(m):
    found = []
    # Detect circular openings on horizontal planar facets. Report circles at both ends independently.
    for facet, edges in zip(m.facets, m.facets_boundary):
        if abs(m.face_normals[facet[0], 2]) < 0.99999:
            continue
        for loop in tm.graph.connected_components(edges):
            if len(loop) < 12:
                continue
            pts = m.vertices[loop, :2]
            centre = (pts.min(axis=0) + pts.max(axis=0)) / 2
            radii = np.linalg.norm(pts - centre, axis=1)
            if radii.min() < 0.05 or np.ptp(radii) > 0.012 * radii.mean():
                continue
            # Require surrounding face material outside the ring (excludes cylinders).
            if np.linalg.norm(m.triangles_center[facet, :2] - centre, axis=1).max() <= radii.max():
                continue
            if np.max(np.diff(np.unwrap(np.sort(np.arctan2(*(pts - centre).T[::-1]))))) > 1:
                continue
            found.append(
                dict(centre_mm=[*centre, m.vertices[loop[0], 2]], diameter_mm=round(2 * radii.mean(), 4))
            )
    return found


def analyze(a, folder):
    m = load(a.model)
    opts = directions(m, a)
    flags = []
    report = dict(
        source_sha256=hash_file(a.model),
        size_mm=m.extents,
        bounds_mm=m.bounds,
        solid=m.is_volume,
        components=m.body_count,
        orientations=opts,
        concerns=flags,
        limits="Assumes mm. Sampled rays can miss local defects. Circular boundaries may be recesses. Check mating parts, orientation, layer paths and physical fit.",
    )
    if not opts[0]["fits"]:
        flags.append("No principal orientation fits the usable bed")
    if m.body_count > 1:
        flags.append("Multiple components. Check for detached details. If these move in place, keep them aligned and run printmax in-place before any repair.")
    if not m.is_volume or np.any(m.area_faces <= 1e-10):
        flags.append(
            "Open, degenerate or inconsistent mesh. Functional sections unassessed. Run printedit.py check."
        )
    else:
        report["round_features"] = bores(m)
        from design_review import access
        report["access"]=access(m)
        if report["access"]["inward_shells"] or report["access"]["blocked_in_five_directions"]:
            flags.append("Check internal voids and support removal at the listed access locations.")
        for name, sign, threshold in [("walls", -1, a.wall if a.wall is not None else 2*bounded(a.nozzle,.1,2)), ("gaps", 1, a.gap)]:
            result = sample(m, sign, bounded(threshold))
            report[name] = result
            if result["below_threshold"]:
                flags.append(f"Check {name} at reported coordinates against intended fit and preview.")
    current = next(i for i in opts if i["up"] == "+Z")
    if current["projected_overhang_mm2"] > 1:
        flags.append("Inspect downward faces and bridge spans. Compare rotations before adding supports.")
    if current["stability_risk"]:
        flags.append("Check stability, height and contact in supplied orientation.")
    return report


def oriented(m, r):
    part = m.copy().apply_transform(r["rotation"])
    return part.apply_translation(-part.bounds[0])


def layout(a, folder):
    require(1 <= a.copies and a.copies * len(a.models) <= 500, "Choose 1 to 500 total pieces")
    groups = a.groups or ["default"] * len(a.models)
    require(len(groups) == len(a.models), "Use one group per file")
    bed = usable(a)
    gap = bounded(a.spacing, 0.1, 500)
    jobs = []
    for index, (name, group) in enumerate(zip(a.models, groups)):
        m = load(name)
        check(m)
        choices = [r for r in directions(m, a) if r["fits"]]
        if m.body_count > 1:
            choices = [r for r in choices if r["up"] == "+Z"]
        require(choices, f"No permitted orientation fits {name}")
        if not a.show_face and not choices[0]["stability_risk"]:
            choices = [r for r in choices if not r["stability_risk"]]
        chosen = surface.select(choices, a.show_face)
        if a.benchmark_a1 or a.benchmark:
            from support import compare

            chosen = compare(m, [chosen] if a.show_face else choices, a)
        if a.surface:
            chosen["surface"] = surface.describe(m, chosen["up"], a.nozzle, a.first_layer)
        part = oriented(m, chosen)
        info = dict(source=index, source_sha256=hash_file(name), orientation=chosen)
        jobs.extend([(group, part, info)] * a.copies)

    # Try multiple deterministic shelf orders. Independent files are the units of packing.
    def pack(key):
        plates = []
        for group, part, info in sorted(jobs, key=lambda j: -key(*j[1].extents[:2])):
            possible = []
            for i, plate in enumerate(plates + [dict(group=group, rows=[], items=[])]):
                if plate["group"] != group:
                    continue
                for j, row in enumerate(
                    plate["rows"] + [dict(y=max((r["y"] + r["h"] + gap for r in plate["rows"]),default=0), x=0, h=0)]
                ):
                    for rot in (0, 1):
                        w, h = part.extents[:2][:: (-1 if rot else 1)]
                        xy=placement(a,bed,w,h,row["x"],row["y"],not row["h"])
                        if xy is None or (row["h"] and h > row["h"] + 1e-6):
                            continue
                        possible.append(
                            (
                                (
                                    i == len(plates),
                                    not row["h"],
                                    abs(row["h"] - h),
                                    bed[0] - xy[0] - w,
                                    i,
                                    j,
                                    rot,
                                ),
                                plate,
                                row,
                                xy,
                                w,
                                h,
                            )
                        )
            require(possible, "No placement within usable envelope")
            rank, plate, row, xy, w, h = min(possible, key=lambda z: z[0])
            row["x"],row["y"]=xy
            if rank[0]:
                plates.append(plate)
            if rank[1]:
                plate["rows"].append(row)
            plate["items"].append(
                (
                    part,
                    dict(
                        **info,
                        turn_90=bool(rank[-1]),
                        xy_mm=[row["x"] + a.margin, row["y"] + a.margin],
                        footprint_mm=[w, h],
                    ),
                )
            )
            row["x"] += w + gap
            row["h"] = max(row["h"], h)
        return plates

    plates = min([pack(f) for f in (lambda x, y: x * y, max, min)], key=len)
    output = []
    for i, plate in enumerate(plates):
        parts = []
        for original, item in plate["items"]:
            part = original.copy()
            if item["turn_90"]:
                part.apply_transform(tm.transformations.rotation_matrix(math.pi / 2, [0, 0, 1]))
            part.apply_translation(np.array([*item["xy_mm"], 0]) - part.bounds[0])
            parts.append(part)
        if getattr(a, "piece_ids", None):
            scene = tm.Scene()
            for m, (_, item) in zip(parts, plate["items"]):
                name = a.piece_ids[item["source"]]
                item["piece_id"] = name
                scene.add_geometry(m, node_name=name, geom_name=name)
            dest = folder / f"plate-{i + 1}.3mf"
            scene.export(str(dest))
            reopened = tm.load_scene(dest)
            require(len(reopened.geometry) == len(parts) and
                    np.allclose(reopened.bounds, scene.bounds, atol=1e-5), "3MF roundtrip changed plate")
            plate["assembly"] = dict(file=dest.name, sha256=hash_file(dest))
        output.append(
            dict(
                **({"assembly":plate["assembly"]} if "assembly" in plate else {}),
                group=plate["group"],
                file=save(folder, f"plate-{i + 1}", tm.util.concatenate(parts)),
                placements=[p[1] for p in plate["items"]],
            )
        )
    return dict(
        plates=output,
        notes="Geometry-only STLs for simultaneous printing. Keep each input rigid. Groups separate colours and materials. Recheck supports, brim, keep-outs, layer strength and finishes in the destination slicer. The column score is a proxy, not a material estimate.",
    )


def pieces(a, folder):
    """Show disconnected surfaces without welding nearby artwork or changing the part."""
    mesh = load(a.model)
    require(len(mesh.faces) <= 500000, "Select a smaller group for component preview")
    groups = tm.graph.connected_components(mesh.face_adjacency, nodes=np.arange(len(mesh.faces)))
    require(len(groups) <= 500, "Too many pieces. Check the source mesh or inspect one part.")
    lo, hi = mesh.bounds
    scale = 900 / max(mesh.extents[:2])
    height = mesh.extents[1] * scale + 60
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {height:.2f}">',
           '<rect width="100%" height="100%" fill="#f5f7fa"/>']
    rows, labels = [], []
    exact = len(mesh.faces) <= 30000
    for i, faces in enumerate(sorted(groups, key=len, reverse=True), 1):
        triangles = mesh.triangles[faces]
        lower, upper = triangles.min(axis=(0, 1)), triangles.max(axis=(0, 1))
        rows.append(dict(id=i, faces=len(faces), bounds_mm=[lower.tolist(), upper.tolist()]))
        colour = ("#126e82", "#d45327", "#725aba", "#a67400", "#248344")[(i - 1) % 5]
        x, y = 30 + (lower[0]-lo[0])*scale, 30 + (hi[1]-upper[1])*scale
        w, h = (upper-lower)[:2]*scale
        if exact:
            xy = (triangles[:, :, :2] - [lo[0], hi[1]]) * [scale, -scale] + 30
            paths = "".join("M" + " ".join(f"{u:.3f},{v:.3f}" for u,v in tri) + "Z"
                            for tri in xy[mesh.face_normals[faces, 2] > 0])
            svg.append(f'<path d="{paths}" fill="{colour}" fill-opacity=".68"/>')
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="{colour}" stroke-dasharray="4 3"/>')
        labels.append(f'<text x="{x}" y="{y-3}" font-family="sans-serif" font-size="14" fill="{colour}">{i}</text>')
    (folder / "pieces.svg").write_text("\n".join(svg + labels + ["</svg>"]))
    return dict(source_sha256=hash_file(a.model), count=len(rows), pieces=rows,
                view="upward faces and bounds" if exact else "bounds only",
                limits="XY projection of edge-connected surfaces. Cavities and inserts can be intentional. Check fit separately.")
