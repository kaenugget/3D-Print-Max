"""Nominal bead clearance on a single aligned plate. All lengths in mm."""

import itertools
import math
from collections import deque

import cv2
import numpy as np
import shapely as sh
import slices
from core import require


def section(body, z):
    # Even/odd rings preserve both holes and disconnected islands in this plane.
    outline = sh.Polygon()
    for ring in body.slice(z).to_polygons():
        p = sh.Polygon(ring)
        require(p.is_valid, "Ambiguous assembly section")
        outline = outline.symmetric_difference(p)
    return outline


class Band:
    """One shell or auxiliary extrusion class on one depositing layer."""

    def __init__(self, key, layer, bottom, top, lines, radii):
        self.key, self.layer = key, layer
        self.bottom, self.top = bottom, top
        self.lines, self.radii = lines, radii
        self.tree = sh.STRtree(lines)


def closest(a, b, cap):
    dz = max(a.bottom - b.top, b.bottom - a.top, 0)
    if dz > cap:
        return None
    radius = a.radii.max() + cap
    best = None
    for start in range(0, len(b.lines), 64):
        batch = slice(start, start + 64)
        j, i = a.tree.query(b.lines[batch], predicate="dwithin", distance=radius + b.radii[batch])
        if not len(j):
            continue
        j += start
        xy = sh.distance(a.lines[i], b.lines[j]) - a.radii[i] - b.radii[j]
        k = xy.argmin()
        if best is None or xy[k] < best[0]:
            best = xy[k], a.lines[i[k]], b.lines[j[k]]
    if best is None:
        return None
    xy, p, q = best
    d = math.hypot(max(0, xy), dz)
    if d > cap:
        return None
    at = sh.get_coordinates(sh.shortest_line(p, q)).mean(axis=0)
    return {
        "pair": [a.key, b.key],
        "layers": [a.layer, b.layer],
        "z_mm": [a.top, b.top],
        "xy_mm": at.tolist(),
        "gap_mm": d,
        "signed_xy_mm": xy,
        "z_gap_mm": dz,
    }


class Paths:
    def __init__(self, bodies, gap, spread, folder):
        self.bodies, self.gap, self.spread, self.folder = bodies, gap, spread, folder
        self.recent = deque()
        self.pending = []
        self.holds = set()
        self.where = {}
        self.access = dict(layers=0, samples=0, blocked=0, first_blocked=None,
                           scope="Sampled horizontal 1 mm tool approach only. Removal unverified.")
        self.layer_no = self.model_layers = self.count = 0
        self.z = self.model_top = self.extra_top = 0
        self.seen = set()
        self.best = {}
        self.focus = None
        self.max_outline_residual = 0.0

    def fail(self, reason, **context):
        self.holds.add(reason)
        self.where.setdefault(reason, dict(layer=self.layer_no, z=self.z, **context))

    def layer(self, z):
        self.flush()
        self.layer_no += 1
        if not math.isfinite(z) or z <= self.z:
            self.fail("in-place-layer-order")
        self.z = z if math.isfinite(z) else 0

    def move(self, feature, tool, chords, width, z):
        if not feature or not chords or not width or z != self.z:
            self.fail("in-place-path-unknown")
            return
        kind = feature.lower()
        label = (
            "support"
            if "support" in kind
            else "brim"
            if "brim" in kind
            else "skirt"
            if kind == "skirt"
            else "part"
        )
        self.count += len(chords)
        require(
            self.count <= 2000000 and len(self.pending) + len(chords) <= 50000,
            "Path budget exceeded. Check a smaller representative assembly",
        )
        self.pending.extend((c, width / 2, label) for c in chords)

    def flush(self):
        if not self.pending:
            return
        segments, widths, kinds = zip(*self.pending)
        self.pending.clear()
        lines = sh.linestrings(np.asarray(segments))
        widths = np.asarray(widths)
        kinds = np.asarray(kinds)
        groups = []
        mask = kinds == "part"
        if mask.any():
            self.model_layers += 1
            sample_z = (self.z + self.model_top) / 2
            owners = np.zeros(len(lines), dtype=int)
            for key, body in self.bodies.items():
                shape = section(body, sample_z)
                if shape.is_empty:
                    continue
                # Only attribution uses this tolerance. It never enlarges a measured gap.
                near = shape.buffer(0.025)
                sh.prepare(near)
                inside = sh.covers(near, lines) & mask
                owners += inside
                if not inside.any() or any(
                    not sh.intersects(p, lines[inside]).any() for p in sh.get_parts(shape)
                ):
                    self.fail("in-place-missing-island", shell=key)
                if inside.any():
                    # Catch a missing wall even when another stroke still hits this island.
                    # Sample each ring at sub-bead spacing, including the interior of bores.
                    boundary = sh.segmentize(shape.boundary, min(0.25, widths[inside].max()))
                    probes = sh.get_coordinates(boundary)
                    require(len(probes) <= 200000, "Section boundary budget exceeded")
                    group = Band(
                        key, self.layer_no, self.model_top, self.z, lines[inside], widths[inside]
                    )
                    points = sh.points(probes)
                    nearest = group.tree.nearest(points)
                    distances = sh.distance(points, group.lines[nearest])
                    residual = distances - widths[inside][nearest]
                    # Rounded corners and first-layer compensation can both recess
                    # the perimeter. Screen for a missing wall at one bead scale.
                    self.max_outline_residual = max(self.max_outline_residual, residual.max())
                    missing = residual - 2 * group.radii[nearest]
                    if missing.max() > 0:
                        self.fail(
                            "in-place-outline-unverified",
                            shell=key,
                            xy_mm=probes[missing.argmax()].tolist(),
                        )
                    self.seen.add(key)
                    groups.append(group)
            invalid = mask & (owners != 1)
            if invalid.any():
                line = lines[invalid][0]
                self.fail("in-place-unassigned-path", segment_mm=sh.get_coordinates(line).tolist())
            self.model_top = self.z

        for kind in sorted(set(kinds) - {"part"}):
            idx = kinds == kind
            groups.append(
                Band(kind, self.layer_no, self.extra_top, self.z, lines[idx], widths[idx])
            )
        support = lines[kinds == "support"]
        if len(support):
            self.access["layers"] += 1
            # Sample segment centres across each support layer. A straight approach
            # cannot establish a pull-out path, especially for curved mechanisms.
            if self.access["layers"] <= 500:
                z = (self.z + self.extra_top) / 2
                solid = sh.union_all([section(m, z) for m in self.bodies.values()])
                radius = 0.5
                obstacle = solid.buffer(radius)
                for line in support[::math.ceil(len(support) / 12)]:
                    pt = line.interpolate(0.5, normalized=True)
                    self.access["samples"] += 1
                    if all(obstacle.intersects(sh.LineString([(pt.x, pt.y),
                           (pt.x+dx, pt.y+dy)])) for dx, dy in
                           [(200001,0),(-200001,0),(0,200001),(0,-200001)]):
                        self.access["blocked"] += 1
                        if not self.access["first_blocked"]:
                            self.access["first_blocked"] = dict(layer=self.layer_no, z=z,
                                                                xy_mm=[pt.x,pt.y])
            else:
                self.access["truncated"] = True
        if not mask.all():
            self.extra_top = self.z
        # Keep model and support schedules independent. Never shorten a support
        # slab just because an intervening layer printed only model material.
        for a, b in itertools.chain(
            itertools.combinations(groups, 2), itertools.product(self.recent, groups)
        ):
            if a.key != b.key:
                self.compare(a, b, groups)
        self.recent.extend(groups)
        while self.recent and self.recent[0].top < self.model_top - self.gap - 1:
            self.recent.popleft()

    def compare(self, a, b, groups):
        extra = next((g.key for g in (a, b) if isinstance(g.key, str)), None)
        if extra and all(isinstance(g.key, str) for g in (a, b)):
            return
        if extra:
            limit = max(0.5, self.gap)
            hit = closest(a, b, limit)
            if hit:
                self.fail("in-place-" + extra + "-near-joint", witness=hit)
                self.mark(3, hit, a, b, groups)
            return
        extra_spread = self.spread * ((a.bottom == 0) + (b.bottom == 0))
        hit = closest(a, b, self.gap + max(1, extra_spread))
        if not hit:
            return
        first = a.bottom == b.bottom == 0
        effective = hit["gap_mm"]
        if extra_spread or first:
            effective = math.hypot(max(0, hit["signed_xy_mm"] - extra_spread), hit["z_gap_mm"])
            hit["after_spread_mm"] = effective
        keys = ["closest"]
        if first:
            keys.append("first_layer")
        if hit["signed_xy_mm"] <= 0:
            keys.append("stacked")
        if a.layer == b.layer:
            keys.append("same_layer")
        record = False
        for k in keys:
            if k not in self.best or self.best[k]["gap_mm"] > hit["gap_mm"]:
                self.best[k] = hit
                record |= k == "closest"
        if effective < self.gap:
            reason = (
                "fused-path"
                if hit["gap_mm"] <= 0
                else "first-layer"
                if hit["gap_mm"] >= self.gap
                else "small-gap"
            )
            self.fail("in-place-" + reason, witness=hit)
        if record or effective < self.gap:
            self.mark(2 if effective < self.gap else 1, hit, a, b, groups)

    def mark(self, priority, hit, a, b, groups):
        rank = (priority, -hit["gap_mm"])
        if self.focus and self.focus[0] >= rank:
            return
        self.focus = rank, hit, [a, b] + [g for g in groups if g not in (a, b)]

    def draw(self):
        if not self.focus:
            return None
        _, hit, groups = self.focus
        canvas = np.full((650, 820, 3), 250, np.uint8)
        origin = np.asarray(hit["xy_mm"])
        for group in reversed(groups):
            ink = (
                (38, 100, 222)
                if isinstance(group.key, str)
                else (168, 91, 45)
                if group.key == hit["pair"][0]
                else (114, 136, 0)
            )
            xy = sh.get_coordinates(group.lines).reshape(-1, 2, 2)
            pixels = np.rint((xy - origin) * [32, -32] + [410, 310]).astype(np.int32)
            for points, radius in zip(pixels, group.radii):
                cv2.line(canvas, *points, ink, max(1, round(64 * radius)), cv2.LINE_AA)
        cv2.circle(canvas, (410, 310), 28, (18, 23, 29), 2, cv2.LINE_AA)
        cv2.rectangle(canvas, (0, 590), (819, 649), (255, 255, 255), -1)
        msg = "   /   ".join(
            f"{k} at L{l} (Z {z:g})" for k, l, z in zip(hit["pair"], hit["layers"], hit["z_mm"])
        )
        cv2.putText(
            canvas, msg, (12, 613), cv2.FONT_HERSHEY_SIMPLEX, 0.56, (20, 34, 40), 1, cv2.LINE_AA
        )
        cv2.putText(
            canvas,
            "Top projection, 32 px/mm. Orange = auxiliary material. Check layers in Studio.",
            (12, 637),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.53,
            (20, 34, 40),
            1,
            cv2.LINE_AA,
        )
        (self.folder / "detail.png").write_bytes(cv2.imencode(".png", canvas)[1].tobytes())
        return {"image": "detail.png", "witness": hit}


def audit(path, bodies, gap, spread, folder):
    p = Paths(bodies, gap, spread, folder)
    data = slices.inspect(path, drawing=p, foundations=True)
    p.flush()
    if p.seen != set(bodies) or not p.model_layers:
        p.holds.add("in-place-missing-shell")
    if abs(max(m.bounding_box()[5] for m in bodies.values()) - p.model_top) > 0.025:
        p.holds.add("in-place-height-mismatch")
    if (
        data["errors"]
        or data["rising_outer_wall_layers"]
        or data["settings"].get("print_sequence") != ["by layer"]
    ):
        p.holds.add("in-place-path-unknown")
    if data["settings"].get("fuzzy_skin") != ["none"] or any(
        row[2] == "fuzzy_skin" and row[3] != "none" for row in data["overrides"] or []
    ):
        p.holds.add("in-place-texture-unverified")
    if p.access["blocked"] or p.access.get("truncated"):
        p.holds.add("in-place-support-access")
        p.where["in-place-support-access"] = p.access["first_blocked"] or dict(layer=None)
    p.holds.update(data["foundations"]["holds"])
    return {
        "gcode_sha256": data["sha256"],
        "model_layers": p.model_layers,
        "segments": p.count,
        "distance_cap_mm": gap + 1,
        "max_outline_residual_mm": p.max_outline_residual,
        "minima": p.best,
        "first_events": p.where,
        "support_access": p.access,
        "stability": data["footprint"]["stability"],
        "support_holds": data["foundations"]["holds"],
        "errors": data["errors"],
        "detail": p.draw(),
        "holds": sorted(p.holds),
    }
