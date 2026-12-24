"""Bounded top-down map of the selected Studio plate from depositing moves."""

import math
import re
import struct
import zlib


def chunk(tag, payload):
    return (
        struct.pack(">I", len(payload))
        + tag
        + payload
        + struct.pack(">I", zlib.crc32(tag + payload))
    )


class Plate:
    size = 720

    def __init__(self, area, colours):
        self.known = False
        if area:
            try:
                coords = [tuple(map(float, s.split("x"))) for s in area.split(",")]
                xs, ys = zip(*coords)
                if (
                    len(coords) >= 3
                    and all(map(math.isfinite, (*xs, *ys)))
                    and 0 < max(xs) - min(xs) <= 5000
                    and 0 < max(ys) - min(ys) <= 5000
                ):
                    self.known = True
                    self.x, self.y = min(xs), min(ys)
                    self.span = max(max(xs) - self.x, max(ys) - self.y)
            except ValueError:
                pass
        if not self.known:
            self.x, self.y, self.span = 0, 0, 320
        self.scale = (self.size - 1) / self.span
        self.grid = bytearray(self.size * self.size)
        self.missing = self.drawn = self.steps = 0
        self.colours = colours
        self.unknown = set()

    def layer(self, z):
        pass

    def move(self, feature, tool, chords, width, z):
        if not chords or not 0 <= tool < 253 or self.steps > 30000000:
            self.missing += 1
            return
        if tool >= len(self.colours) or not re.fullmatch(
            r"#[0-9A-Fa-f]{6}", self.colours[tool]
        ):
            self.unknown.add(tool)
        n = self.size
        for (x, y), (u, v) in chords:
            x, y, u, v = (
                round((p - offset) * self.scale)
                for p, offset in ((x, self.x), (y, self.y), (u, self.x), (v, self.y))
            )
            if min(x, y, u, v) < 0 or max(x, y, u, v) >= n:
                self.missing += 1
                continue
            count = max(1, abs(u - x), abs(v - y))
            self.steps += count + 1
            if self.steps > 30000000:
                self.missing += 1
                return
            self.drawn += 1
            for i in range(count + 1):
                col = x + ((u - x) * i + count // 2) // count
                row = y + ((v - y) * i + count // 2) // count
                self.grid[(n - row - 1) * n + col] = tool + 1

    def png(self):
        n = self.size
        palette = bytearray.fromhex("DFE5EA")
        for i in range(253):
            c = (
                self.colours[i]
                if i < len(self.colours) and i not in self.unknown
                else ""
            )
            palette.extend(
                bytes.fromhex(
                    c[1:] if re.fullmatch(r"#[0-9A-Fa-f]{6}", c) else "737988"
                )
            )
        rows = b"".join(b"\0" + self.grid[i : i + n] for i in range(0, n * n, n))
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 3, 0, 0, 0))
            + chunk(b"PLTE", bytes(palette))
            + chunk(b"IDAT", zlib.compress(rows))
            + chunk(b"IEND", b"")
        )

    def focus(self):
        active = [i for i, pixel in enumerate(self.grid) if pixel]
        if not active:
            return None
        n = self.size
        left, right = min(i % n for i in active), max(i % n for i in active)
        top, bottom = active[0] // n, active[-1] // n
        extent = max(right - left + 1, bottom - top + 1)
        zoom = min(6, max(1, n * 0.88 / extent))
        return {
            "zoom": round(zoom, 3),
            "cx": (left + right + 1) / (2 * n),
            "cy": (top + bottom + 1) / (2 * n),
        }

    def evidence(self):
        return {
            "focus": self.focus(),
            "drawn_segments": self.drawn,
            "omitted": self.missing,
            "square_view_mm": self.span,
            "known_bounds": self.known,
            "unknown_colour_tools": sorted(self.unknown),
            "limits": "Top-down path centres in deposition order. Excludes purge and tower. Check Studio for widths, hidden layers and clearances.",
        }
