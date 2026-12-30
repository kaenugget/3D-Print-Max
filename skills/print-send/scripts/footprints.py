"""Conservative first-layer screen for narrow rings and tall parts."""

import math


def stability_rules(height, narrow, bed_span):
    """Return every matching rule, using unrounded measurements."""
    if narrow <= 0.001:
        return ["Height ≥ 100 mm with no measurable base"] if height >= 100 else []
    rules = []
    if bed_span is not None and bed_span > 0.001 and height / bed_span >= 3:
        rules.append(f"Height ≥ 3× bed-axis span (Y {bed_span:.2f} mm)")
    if height >= 150 and height / narrow >= 2.5:
        rules.append(f"Height ≥ 150 mm and ≥ 2.5× narrow span ({narrow:.2f} mm)")
    if height / narrow >= 4:
        rules.append(f"Height ≥ 4× narrow span ({narrow:.2f} mm)")
    return rules


class Paths:
    def __init__(self):
        self.groups = []
        self.heights = {}
        self.current = None
        self.speed = None
        self.speeds = set()
        self.partial = False

    def move(self, feature, marker, prev, end, op, args, delta, known):
        if "F" in args:
            self.speed = args["F"] / 60
        if not any(k in args for k in "XY") and op not in ("G2", "G3"):
            return
        if delta <= 0 or feature not in ("Outer wall", "Brim"):
            self.current = None
            return
        if not known or None in (*prev, *end) or len(self.groups) > 3000:
            self.partial = True
            self.current = None
            return
        if feature == "Outer wall" and self.speed:
            self.speeds.add(round(self.speed, 3))
        key = (feature, marker)
        if self.current != key or self.groups[-1][1][-1] != prev:
            self.groups.append((key, [prev]))
            self.current = key
        points = self.groups[-1][1]
        if op in ("G2", "G3"):
            cx, cy = prev[0] + args.get("I", 0), prev[1] + args.get("J", 0)
            radius = math.dist(prev, (cx, cy))
            if not 0 < radius <= 1000 or abs(math.dist(end, (cx, cy)) - radius) > 0.02:
                self.partial = True
                self.current = None
                return
            start = math.atan2(prev[1] - cy, prev[0] - cx)
            sign = 1 if op == "G3" else -1
            sweep = sign * (
                (sign * (math.atan2(end[1] - cy, end[0] - cx) - start)) % math.tau
                or math.tau
            )
            n = math.ceil(abs(sweep) * math.sqrt(radius / 0.02))
            for i in range(1, n):
                t = start + sweep * i / n
                points.append((cx + radius * math.cos(t), cy + radius * math.sin(t)))
        points.append(end)

    def stability(self, machine):
        """Screen part paths only. A brim can never expand the measured model base."""
        a1 = machine.startswith("Bambu Lab A1 ")
        risks = []
        bases = {}
        brims = set()
        for (kind, marker), points in self.groups:
            if kind == "Outer wall":
                bases.setdefault(marker, []).extend(points)
            elif kind == "Brim":
                brims.add(marker)
        for marker, height in self.heights.items():
            if height <= 25:
                continue
            points = bases.get(marker, [])
            spans = []
            for angle in range(0, 180, 5) if points else ():
                c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
                # Avoid cos(90°) rounding the Y span up at an inclusive threshold.
                projection = [y for _, y in points] if angle == 90 else [x*c + y*s for x, y in points]
                spans.append(max(projection) - min(projection))
            narrow = min(spans, default=0)
            ratio = height / narrow if narrow > 0.001 else None
            y = spans[18] if spans else 0
            x = spans[0] if spans else 0
            rules = stability_rules(height, narrow, y if a1 else None)
            if not rules:
                continue
            rotated = stability_rules(height, narrow, x if a1 else None)
            risks.append(dict(object_id=marker, height_mm=round(height, 2),
                              x_mm=round(x, 2) if spans else None,
                              y_mm=round(y, 2) if spans else None,
                              narrow_mm=round(narrow, 2) if spans else None,
                              height_to_base=round(ratio, 2) if ratio else None,
                              rules=rules, turn_90_clears=not rotated,
                              brim_note="Brims do not count toward the base span.",
                              brim_paths=marker in brims, moving_bed_y=a1,
                              turn_90=bool(a1 and x > y*1.2)))
        return risks

    def report(self, machine=""):
        contours = []
        for (kind, marker), pts in self.groups:
            if len(pts) < 4 or math.dist(pts[0], pts[-1]) > 0.4:
                self.partial = True
                continue
            x, y = zip(*pts)
            center = ((min(x) + max(x)) / 2, (min(y) + max(y)) / 2)
            radii = [math.dist(center, p) for p in pts]
            contours.append((kind, marker, center, min(radii), max(radii), pts))
        rings = []
        for kind, key, c, lo, hi, pts in contours:
            if kind != "Outer wall" or lo < 2 or hi - lo > hi * 0.12:
                continue
            # Require approximately circular paths, including segment midpoints.
            if any(
                math.dist(c, ((x + u) / 2, (y + v) / 2)) < 0.88 * hi
                for (x, y), (u, v) in zip(pts, pts[1:])
            ):
                continue
            inner = [
                r
                for k, m, o, l, r, _ in contours
                if k == kind
                and m == key
                and math.dist(o, c) < 0.35
                and 0.1 < lo - r <= 3
                and r - l < 0.12 * r
            ]
            if not inner:
                continue
            paths = [
                (l, r)
                for k, m, o, l, r, p in contours
                if k == "Brim"
                and math.dist(o, c) < 0.35
                and 0.1 < l - hi <= 15
                and r - l < 0.12 * r
                and len(p) >= 9
                and all(
                    math.dist(c, ((x + u) / 2, (y + v) / 2)) > hi
                    for (x, y), (u, v) in zip(p, p[1:])
                )
            ]
            rings.append(
                dict(
                    marker=key,
                    center_mm=c,
                    wall_center_spacing_mm=round(lo - max(inner), 3),
                    outer_radius_mm=round(hi, 3),
                    outer_brim_paths=len(paths),
                    outer_extent_mm=round(
                        max((r - hi for l, r in paths), default=0), 3
                    ),
                )
            )
        for i, a in enumerate(rings):
            radius = a["outer_radius_mm"] + a["outer_extent_mm"]
            nearby = any(
                i != j
                and math.dist(a["center_mm"], b["center_mm"])
                <= radius + b["outer_radius_mm"] + b["outer_extent_mm"]
                for j, b in enumerate(rings)
            )
            a["separate_brim"] = (
                "observed"
                if a["outer_brim_paths"] and not nearby and not self.partial
                else "unverified"
            )
        return dict(
            stability=self.stability(machine),
            narrow_rings=rings,
            partial=self.partial,
            outer_feed_mm_s=sorted(self.speeds),
            limits="Ring check covers near-circular contours. Stability uses outer-wall spans per object ID. Shared or missing IDs may combine separate bases. Brim presence cannot prove contact. Centreline spacing excludes bead width. Inspect full brim separation, edits and adhesion in Preview and on the bed.",
        )
