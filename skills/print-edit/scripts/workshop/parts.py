"""Practical coupons and solid edits."""

import math, sys
from pathlib import Path
import numpy as np
import trimesh as tm
from core import add, box, bounded, check, cut, cylinder, extrude, export_set, hash_file, load, require
from decimal import Decimal, ROUND_CEILING


def thread(d, p, h):
    # A continuous right-handed helical profile with flattened crest and root.
    N = 96
    rows = math.ceil(h / p * 24)
    vertices = []
    faces = []
    for j in range(rows + 1):
        z = h * j / rows
        for i in range(N):
            u = i / N
            r = d / 2 - 0.50 * p * min(1, max(0, (abs((z / p - u) % 1 - 0.5) - 0.08) / 0.34))
            vertices.append([r * math.cos(math.tau * u), r * math.sin(math.tau * u), z])
            if j:
                a = (j - 1) * N + i
                b = (j - 1) * N + (i + 1) % N
                faces.extend([(a, b, b + N), (a, b + N, a + N)])
    for i in range(1, N - 1):
        k = rows * N
        faces.extend([(0, i + 1, i), (k, k + i, k + i + 1)])
    m = tm.Trimesh(vertices, faces)
    check(m)
    return m


def calibrate(a, folder):
    parts = {}
    extra = {}
    require(a.kind == "colour" or not a.verify_a1, "--verify-a1 is for colour swatches")
    trials = []
    if a.kind == "fit":
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "print-guide/scripts"))
        import gauge

        data, info = gauge.build(a.diameter, a.depth, a.floor, a.wall, a.offsets.split(","))
        out = folder / "fit.stl"
        out.write_bytes(data)
        check(load(out))
        return dict(**info, file=out.name, sha256=hash_file(out))
    if a.kind == "colour":
        step = Decimal(str(bounded(a.layer, 0.02, 0.8)))
        start = Decimal(str(bounded(a.target, 0.02, 5)))
        n = int((start / step).to_integral_value(rounding=ROUND_CEILING))
        base = Decimal(str(bounded(a.first, 0.02, 0.8))) + step * max(1, math.ceil(Decimal("1.0") / step))
        # Continuous base plus flush backing steps. The first layer is entirely backing.
        top = base + (n + 2) * step
        for i in range(3):
            depth = (n + i) * step
            trials.append(
                dict(x_range_mm=[20 * i, 20 * (i + 1)], colour_layers=n + i, colour_depth_mm=float(depth))
            )
        # Merge with a single x-z profile to eliminate coincident interior faces.
        m = extrude(
            [
                (0, 0),
                (60, 0),
                (60, float(base)),
                (40, float(base)),
                (40, float(base + step)),
                (20, float(base + step)),
                (20, float(base + step * 2)),
                (0, float(base + step * 2)),
            ],
            20,
        )
        m.apply_transform(tm.transformations.rotation_matrix(math.pi / 2, [1, 0, 0])).apply_translation(
            [0, 20, 0]
        )
        # Clip one corner through both volumes to mark the shallow end.
        marker = extrude([(-1, -1), (5, -1), (-1, 5)], float(top) + 2).apply_translation([0, 0, -1])
        parts["backing"] = cut(m, marker)
        # The complementary profile shares the same interface.
        u = extrude(
            [
                (0, float(base + step * 2)),
                (20, float(base + step * 2)),
                (20, float(base + step)),
                (40, float(base + step)),
                (40, float(base)),
                (60, float(base)),
                (60, float(top)),
                (0, float(top)),
            ],
            20,
        )
        u.apply_transform(tm.transformations.rotation_matrix(math.pi / 2, [1, 0, 0])).apply_translation(
            [0, 20, 0]
        )
        parts["artwork"] = cut(u, marker)
        require(
            abs(sum(v.volume for v in parts.values()) - (1200 - 8) * float(top)) < 0.01,
            "Swatch interface error",
        )
        import swatch

        swatch.write(folder, parts)
        extra["project"] = dict(file="colour.3mf", sha256=hash_file(folder / "colour.3mf"))
        if a.verify_a1 or a.verify:
            from support import verify_swatch

            extra["reference_slice"] = verify_swatch(folder, a, trials, float(top))
        instruction = f"Open colour.3mf with two filaments or import both STLs together as parts of ONE object, preserving XYZ. Assign backing and artwork. First layer {a.first} mm, then {step} mm throughout. Use solid backing and disable adaptive heights. Step through Filament preview at each centre. Clipped corner is thinnest. Check the cooled colours over solid backing."
    elif a.kind == "thread":
        d = bounded(a.diameter, 4, 50)
        p = bounded(a.pitch, 0.6, min(5, d / 3))
        h = 4 * p
        gaps = [bounded(float(x), 0.02, p * 0.45) for x in a.clearances.split(",")]
        require(
            len(set(gaps)) == len(gaps) and 1 <= len(gaps) <= 8,
            "Use distinct radial clearances smaller than 0.45 pitch",
        )
        screw = thread(d, p, h)
        parts["screw"] = add(box(-d * 0.7, -d * 0.7, -2.9, d * 1.4, d * 1.4, 3), screw).apply_translation(
            [0, 0, 2.9]
        )
        for i, g in enumerate(gaps):
            cutter = thread(d + 2 * g, p, 5 * p).apply_translation([0, 0, -p])
            size = d + 2 * g + 5
            name = f"nut-{i + 1}"
            parts[name] = cut(box(-size / 2, -size / 2, 0, size, size, 3 * p), cutter)
            trials.append(dict(part=name, radial_clearance_mm=g))
        instruction = "Arrange separately, axes upright. Keep nuts in order. Check for binding over three turns after cooling. Custom right-hand profile for printed pairs only. No standard fastener or load rating."
    else:
        t = bounded(a.thickness, 0.6, 5)
        length = bounded(a.length, 10, 100)
        h = bounded(a.width, 1, 30)
        # Arm lies in XY. Its hook passes under the receiver tooth by bending into the relief.
        gaps = [bounded(float(x), 0.02, 0.95) for x in a.clearances.split(",")]
        require(len(set(gaps)) == len(gaps) and 1 <= len(gaps) <= 8, "Use 1–8 distinct clearances")
        parts["arm"] = extrude(
            [
                (-5, -3),
                (0, -3),
                (0, 0),
                (length, 0),
                (length, t),
                (length - 2, t + 1),
                (length - 4, t + 1),
                (length - 4, t),
                (0, t),
                (0, t + 3),
                (-5, t + 3),
            ],
            h,
        )
        for i, g in enumerate(gaps):
            y = t + g
            name = f"catch-{i + 1}"
            parts[name] = extrude(
                [
                    (0, -4),
                    (11, -4),
                    (11, y + 4),
                    (0, y + 4),
                    (0, y + 1),
                    (1, y),
                    (2, y),
                    (2, y + 2),
                    (9, y + 2),
                    (9, -2),
                    (0, -2),
                ],
                h,
            )
            trials.append(dict(part=name, clearance_mm=g, nominal_arm_deflection_mm=round(1 - g, 5)))
        instruction = "Print flat, keeping catches in order. Hold the root and align the free end with each catch opening. Check engagement, release and permanent set after repeated cycles. Repeat with the actual root and mating wall."
    return dict(files=export_set(folder, parts), trials=trials, instructions=instruction, **extra)


def hinge(a, folder):
    d = bounded(a.diameter, 1, 20)
    gap = bounded(a.clearance, 0.05, 1.5)
    wall = bounded(a.wall, 0.8, 8)
    r = (d + gap) / 2 + wall
    span = bounded(a.length, 12, 120)
    k = (span - 2 * gap) / 3
    parts = {}
    for name, knuckles in [("outer", [0, 2]), ("inner", [1])]:
        leaf = box(r + 0.5, -wall / 2, 0, 16, wall, span)
        blocks = [leaf]
        for j in knuckles:
            z = j * (gap + k)
            blocks.extend([cylinder(0, 0, z, r * 2, k), box(0, -wall / 2, z, r + 1, wall, k)])
        member = cut(add(*blocks), cylinder(0, 0, -1, d + gap, span + 2))
        if name == "inner":
            member.apply_transform(tm.transformations.rotation_matrix(math.pi, [0, 0, 1]))
        parts[name] = member
    parts["pin"] = cylinder(0, 0, -1, d, span + 2)
    return dict(
        files=export_set(folder, parts),
        instructions="Saved in open assembly coordinates. Separate the three parts before slicing. Check support under upper knuckles and clear the bores. The loose pin has no end retention.",
        diametral_gap_mm=gap,
        axial_gap_mm=gap,
    )


def assemble(a, folder):
    if a.kind == "hinge":
        return hinge(a, folder)
    require(a.model and a.at, "Specify the model and one or more --at X Y coordinates")
    m = load(a.model)
    check(m)
    require(m.body_count == 1, "Select one connected solid")
    lo, hi = m.bounds[:, 2]
    wall = bounded(a.wall, 0.2, 20)
    d = bounded(a.diameter, 0.5, 100)
    depth = bounded(a.depth, 0.2, 500) if a.kind != "screw" else 0
    require(np.isfinite(a.at).all(), "Invalid centre")
    bits = []
    envelopes = []
    if a.kind == "split":
        z = bounded(a.z if a.z is not None else (lo + hi) / 2, lo + depth + wall, hi - depth - wall)
        gap = bounded(a.clearance, 0.02, 2)
        require(depth > gap, "Socket depth is too short")
        bore = d + gap
        start = z - depth
        h = 2 * depth
    else:
        require(depth + wall < hi - lo or a.kind == "screw", "Seat is deeper than the part")
        bore = d
        start = lo - 1 if a.kind == "screw" else hi - depth
        h = hi - start + 1
    for x, y in a.at:
        bits.append(cylinder(x, y, start, bore, h))
        if a.kind == "split":
            envelopes.append(cylinder(x, y, start - wall, bore + 2 * wall, h + 2 * wall))
        else:
            bottom = lo if a.kind == "screw" else start - wall
            envelopes.append(cylinder(x, y, bottom, bore + 2 * wall, hi - bottom))
    for i, v in enumerate(envelopes):
        require(
            all(math.dist(pt, a.at[i]) >= bore + 2 * wall for pt in a.at[:i]), "Overlapping wall envelopes"
        )
        require(
            cut(v, m).volume < 1e-5,
            "Insufficient surrounding material at a seat. Choose a flat, solid region.",
        )
    drilled = cut(m, *bits)
    require(a.kind == "split" or drilled.body_count == 1, "Feature separated the original")
    if a.kind == "split":
        # Subtract two half-spaces with a common datum.
        x, y, _ = m.bounds[0] - 1
        sx, sy, _ = m.extents + 2
        parts = {
            "lower": cut(drilled, box(x, y, z, sx, sy, hi - z + 1)),
            "upper": cut(drilled, box(x, y, lo - 1, sx, sy, z - lo + 1)),
            "dowel": cylinder(0, 0, 0, d, 2 * depth - gap),
        }
        require(all(v.body_count == 1 for v in parts.values()), "Split generated loose sections")
        note = f"Split at Z {z:g}. Print {len(bits)} dowel(s) separately. Dry-fit both seams, confirm alignment and depth before bonding."
    else:
        parts = {"edited": drilled}
        note = (
            "Through clearance hole only. Verify screw head, nut and tool access."
            if a.kind == "screw"
            else "Straight top-entry pilot only. Use the insert maker's specified bore, depth and boss profile. Trial before installation."
        )
    return dict(
        files=export_set(folder, parts),
        source_sha256=hash_file(a.model),
        centres_mm=a.at,
        bore_mm=bore,
        instructions=note,
    )
