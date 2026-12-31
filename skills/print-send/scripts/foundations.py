"""Streaming local backing checks for planar Studio layers. No printer or third-party modules."""

import base64
import math
import struct
import zlib
from collections import Counter, deque

from plate_image import chunk

import removal

VERSION = "foundation-v3"
BRIDGE_REVIEW_MM = 10.0  # Review policy, never a material or printer capability.
ORIGIN = 1024  # pixels of margin for negative X
EXCLUDED = {"brim", "skirt", "skirt/brim"}
SURFACES = {"outer wall", "inner wall", "overhang wall", "bottom surface"}


def bead(rows, a, b, radius, scale):
    """Scan-convert a round-ended extrusion to horizontal bit runs at pixel centres."""
    x, y = a[0] * scale + ORIGIN, a[1] * scale
    u, v = b[0] * scale + ORIGIN, b[1] * scale
    if y > v:
        x, y, u, v = u, v, x, y
    r = radius * scale
    dx, dy = u - x, v - y
    if dy:
        length = math.hypot(dx, dy)
        slope = dx / dy
        offset = r * length / dy
        tilt = r * dx / length
    for j in range(math.ceil(y - r), math.floor(v + r) + 1):
        if not dy:
            w = math.sqrt(max(0, r * r - (j - y) ** 2))
            left, right = min(x, u) - w, max(x, u) + w
        else:
            mid = x + slope * (j - y)
            if j < y + tilt:
                left = x - math.sqrt(max(0, r * r - (j - y) ** 2))
            elif j > v + tilt:
                left = u - math.sqrt(max(0, r * r - (j - v) ** 2))
            else:
                left = mid - offset
            if j < y - tilt:
                right = x + math.sqrt(max(0, r * r - (j - y) ** 2))
            elif j > v - tilt:
                right = u + math.sqrt(max(0, r * r - (j - v) ** 2))
            else:
                right = mid + offset
        first, last = math.ceil(left), math.floor(right)
        if last >= first:
            rows[j] = rows.get(j, 0) | (((1 << (last - first + 1)) - 1) << first)


def components(model, prior, backing):
    """Flood whole 4-connected runs. Only components without model overlap need a support test."""
    pending = model.copy()
    for j in model:
        while pending[j]:
            stack = [(j, pending[j] & -pending[j])]
            x0 = y0 = math.inf
            x1 = y1 = -math.inf
            grounded = covered = total = 0
            while stack:
                y, bits = stack.pop()
                bits &= pending[y]
                while bits:
                    # Extend a seed to the full horizontal run, including left of the seed.
                    row = pending[y]
                    seed = bits & -bits
                    left = 1 << ((seed - 1) & ~row).bit_length()
                    run = (row ^ (row + left)) & row
                    pending[y] ^= run
                    bits &= ~run
                    x0 = min(x0, left.bit_length() - 1)
                    x1 = max(x1, run.bit_length() - 1)
                    y0 = min(y0, y)
                    y1 = max(y1, y)
                    grounded += (prior.get(y, 0) & run).bit_count()
                    covered += (backing.get(y, 0) & run).bit_count()
                    total += run.bit_count()
                    for k in (y - 1, y + 1):
                        touching = pending.get(k, 0) & run
                        if touching:
                            stack.append((k, touching))
            if not grounded:
                yield (x0, y0, x1, y1), covered / total


def thumbnail(model, prior, backing, scale, xy):
    """Local XY evidence, fixed pixel pitch. Preserve the underlying layer separately."""
    n = 192
    x = round(xy[0] * scale) + ORIGIN - n // 2
    y = round(xy[1] * scale) + n // 2
    raw = bytearray()
    for j in range(y, y - n, -1):
        raw.append(0)
        a, b, c = (rows.get(j, 0) >> x for rows in (model, prior, backing))
        for _ in range(n):
            raw.append((a & 1) + 2 * (b & 1) + 4 * (c & 1))
            a >>= 1
            b >>= 1
            c >>= 1
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 3, 0, 0, 0))
        + chunk(
            b"PLTE",
            bytes.fromhex("F6F8FA EF8038 ADBACA 394E68 90DACA 007567 90DACA 007567"),
        )
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
    return base64.b64encode(png).decode()


class Audit:
    def __init__(self):
        self.number = self.checked = self.model_layers = self.n_support = self.steps = 0
        self.access = removal.Screen()
        self.stroke = 0
        self.z = self.last_z = self.previous_z = None
        self.prior = {}
        self.recent = deque()
        self.model_history = deque()
        self.counts = Counter()
        self.examples = {}
        self.reasons = set()
        self.longest = 0
        self.scale = 10
        self.nozzle = 0.4
        self.model = {}
        self.support = {}
        self.paths = []

    def unknown(self, reason):
        self.reasons.add(reason)

    def travel(self):
        self.stroke += 1

    def layer(self, number, config):
        if self.number:
            self.process(config)
        else:
            try:
                nozzle = float(config["nozzle_diameter"][0])
                if not 0.1 <= nozzle <= 2:
                    raise ValueError
                self.scale = max(10, math.ceil(3 / nozzle))
                self.nozzle = nozzle
            except (ValueError, IndexError, KeyError):
                self.unknown("unknown-nozzle")
        self.number = number
        self.z = None
        self.model = {}
        self.support = {}
        self.paths = []

    def height(self, z):
        if (
            not self.number
            or self.z is not None
            or not math.isfinite(z)
            or z <= 0
            or (self.last_z is not None and z <= self.last_z)
        ):
            self.unknown("nonplanar-or-missing-layer")
            return
        self.z = self.last_z = z

    def move(self, feature, chords, width, object_id, tool=0):
        feature = feature.lower()
        if feature in EXCLUDED:
            return
        if self.z is None or not chords or not feature or not width:
            self.unknown("incomplete-deposition")
            return
        # Arachne can emit subpixel gap fill. Do not widen it into a false anchor.
        if width * self.scale < 1.5 and feature != "gap infill":
            self.unknown("below-grid-resolution")
        support = feature.startswith("support")
        rows = self.support if support else self.model
        critical = feature in SURFACES or "bridge" in feature or feature == "gap infill"
        if not critical:
            self.travel()
        for a, b in chords:
            if min(*a, *b) < -24 or max(*a, *b) > 1000:
                self.unknown("out-of-range-path")
                return
            self.steps += 1 + math.ceil(math.dist(a, b) * self.scale)
            if self.steps > 150_000_000 or len(self.paths) >= 500_000:
                self.unknown("path-budget")
                return
            bead(rows, a, b, width / 2, self.scale)
            if critical:
                self.paths.append((feature, a, b, width, object_id, self.stroke))

        role = "interface" if support and "interface" in feature else "support" if support else "model"
        self.access.move(role, tool, chords)

    def record(self, kind, xy, *, masks=None, **details):
        self.counts[kind] += 1
        entries = self.examples.setdefault(kind, [])
        if len(entries) >= 4:
            return
        if masks is None:
            masks = self.model, self.prior, self.backing
        entries.append(
            dict(
                layer=self.number,
                z_mm=self.z,
                xy_mm=[round(i, 3) for i in xy],
                prior_model_z_mm=self.previous_z,
                **details,
                view_png=thumbnail(*masks, self.scale, xy),
            )
        )

    def process(self, config):
        if self.z is None:
            self.unknown("missing-z")
            return
        self.access.layer(self.number, self.z, self.model, self.scale, ORIGIN, self.nozzle)
        self.checked += 1
        if self.support and self.number == 1 and self.z > self.nozzle + 0.001:
            self.unknown("support-above-bed")
        if self.support and self.number > 1:
            self.check_support_base(config)
        if self.model:
            self.model_layers += 1
            floor = self.previous_z or 0
            if not floor:
                try:
                    first = float(
                        config.get(
                            "initial_layer_print_height", [min(self.z, self.nozzle)]
                        )[0]
                    )
                    if not math.isfinite(first) or first <= 0:
                        raise ValueError
                    floor = max(0, self.z - first)
                    if self.number > 1 and "initial_layer_print_height" not in config:
                        self.unknown("first-height-unknown")
                    if floor < 0.001:
                        floor = 0
                except (IndexError, ValueError):
                    self.unknown("first-height-unknown")
            if self.z - floor > self.nozzle + 0.001:
                self.unknown("unverified-model-layer-height")
            if floor:
                self.backing = {}
                gap = 0
                if self.recent:
                    try:
                        gap = float(config["support_top_z_distance"][0])
                        if not 0 <= gap <= 0.5:
                            raise ValueError
                    except (KeyError, ValueError, IndexError):
                        self.unknown("unverified-support-gap")
                        gap = 0
                for z, rows in self.recent:
                    if -0.001 <= floor - z <= gap + 0.001:
                        for y, bits in rows.items():
                            self.backing[y] = self.backing.get(y, 0) | bits
                if any(bits & ~self.prior.get(y, 0) for y, bits in self.model.items()):
                    for (l, b, r, t), ratio in components(
                        self.model, self.prior, self.backing
                    ):
                        xy = (
                            ((l + r) / 2 - ORIGIN) / self.scale,
                            (b + t) / 2 / self.scale,
                        )
                        kind = (
                            "floating-island"
                            if not ratio
                            else "partial-support"
                            if ratio < 0.15
                            else "on-support"
                        )
                        self.record(
                            kind,
                            xy,
                            area_backed_pct=round(100 * ratio, 2),
                            size_mm=[
                                round((r - l + 1) / self.scale, 2),
                                round((t - b + 1) / self.scale, 2),
                            ],
                        )
                self.spans()
            self.prior, self.previous_z = self.model, self.z
        if self.support:
            self.n_support += 1
            self.recent.append((self.z, self.support))
        if self.model:
            self.model_history.append((self.z, self.model))
        while (
            self.model_history
            and self.z - self.model_history[0][0] > self.nozzle + 0.51
        ):
            self.model_history.popleft()
        if len(self.model_history) > 32:
            self.unknown("model-layer-budget")
            self.model_history.popleft()
        while self.recent and self.z - self.recent[0][0] > 1.51:
            self.recent.popleft()
        if len(self.recent) > 128:
            self.unknown("support-layer-budget")
            self.recent.popleft()

    def check_support_base(self, config):
        # A support fragment high in the air cannot establish a foundation by itself.
        prior = {}
        for z, rows in self.recent:
            if self.z - z <= self.nozzle + 0.001:
                for y, bits in rows.items():
                    prior[y] = prior.get(y, 0) | bits
        try:
            gap = float(config.get("support_bottom_z_distance", ["0"])[0])
            if not 0 <= gap <= 0.5:
                raise ValueError
        except (IndexError, ValueError):
            self.unknown("unknown-support-base")
            gap = 0
        for z, rows in self.model_history:
            if self.z - z <= self.nozzle + gap + 0.001:
                for y, bits in rows.items():
                    prior[y] = prior.get(y, 0) | bits
        for (l, b, r, t), _ in components(self.support, prior, {}):
            xy = (((l + r) / 2 - ORIGIN) / self.scale, (b + t) / 2 / self.scale)
            self.record("floating-support", xy, masks=(self.support, prior, {}))

    def spans(self):
        # Inspect runs along extrusion order, not bounding boxes. Split at any travel.
        scale = self.scale
        footing = self.prior.copy()
        for y, bits in self.backing.items():
            footing[y] = footing.get(y, 0) | bits
        cache = {}

        def expanded(radius, y):
            # Circular search for nominal overlap with the previous bead footprint.
            key = (radius, y)
            if key not in cache:
                bits = 0
                for j in range(-radius, radius + 1):
                    row = footing.get(y + j, 0)
                    d = math.isqrt(radius * radius - j * j)
                    for _ in range(d):
                        row |= (row >> 1) | (row << 1)
                    bits |= row
                cache[key] = bits
            return cache[key]

        def check(right):
            if not length:
                return
            bridge = "bridge" in feature
            if length < (max(0.2, width * 0.6) if bridge else max(0.6, width * 2)):
                return
            straight = math.dist(start, end) + max(0.25, length * 0.04) >= length
            if not left or not right:
                kind = "unanchored-bridge" if bridge else "unsupported-overhang"
            elif not straight:
                kind = "curved-span"
            elif length > BRIDGE_REVIEW_MM:
                kind = "long-bridge"
            else:
                kind = "anchored-span"
            self.longest = max(self.longest, length)
            # A chord midpoint can be in empty space or far outside a closed loop.
            xy = tuple((x + y) / 2 for x, y in zip(start, end)) if straight else start
            self.record(
                kind,
                xy,
                feature=feature,
                object_id=obj,
                segment_mm=[[round(v, 3) for v in pt] for pt in (start, end)] if straight else None,
                span_mm=round(length, 3),
                start_anchor=left,
                end_anchor=right,
                straight=straight,
            )

        length = 0
        left = False
        last = None
        for f, a, b, w, oid, stroke in self.paths:
            if last != (f, a, oid, stroke):
                check(False)
                length = 0
                left = False
            feature, width, obj = f, w, oid
            last = (f, b, oid, stroke)
            dx, dy = b[0] - a[0], b[1] - a[1]
            distance = math.hypot(dx, dy)
            n = max(1, math.ceil(distance * scale))
            radius = int(w * scale / 2 + 0.001)
            marginal = 0
            for i in range(n + 1):
                x, y = a[0] + dx * i / n, a[1] + dy * i / n
                col, row = round(x * scale) + ORIGIN, round(y * scale)
                centre = (footing.get(row, 0) >> col) & 1
                overlap = centre or (expanded(radius, row) >> col) & 1
                if not centre and overlap and feature in ("overhang wall", "outer wall"):
                    marginal += 1
                    if marginal == max(3, math.ceil(w * scale * 2)):
                        self.record("edge-contact", (x, y), feature=feature, object_id=obj)
                else:
                    marginal = 0
                if overlap:
                    if length:
                        check(True)
                        length = 0
                    left = True
                else:
                    if not length:
                        start = x, y
                    end = x, y
                    if i:
                        length += distance / n
        check(False)

    def finish(self, config, digest, errors):
        if self.number:
            self.process(config)
        if not self.model_layers or self.number != self.checked or errors:
            self.unknown("incomplete-plate")
        holds = sorted(set(self.counts) - {"on-support", "anchored-span", "edge-contact"})
        access = self.access.report(config, self.scale, ORIGIN) if self.n_support else {}
        if access.get("partial"):
            self.unknown("removal-budget")
        if access.get("conflicts"):
            holds.append("support-tool-mismatch")
        if self.reasons:
            holds.append("support-unassessed")
        return {
            "schema": VERSION,
            "gcode_sha256": digest,
            "layers_checked": self.checked,
            "model_layers": self.model_layers,
            "support_layers": self.n_support,
            "removal": access,
            "grid_mm": round(1 / self.scale, 5),
            "finish_review": bool(self.counts["anchored-span"] or self.counts["edge-contact"]),
            "bridge_review_mm": BRIDGE_REVIEW_MM,
            "longest_span_mm": round(self.longest, 3),
            "counts": dict(self.counts),
            "holds": holds,
            "unassessed": sorted(self.reasons),
            "examples": self.examples,
            "status": "hold" if holds else "checked",
        }
