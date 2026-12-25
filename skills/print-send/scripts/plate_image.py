"""Bounded top-down map of the selected Studio plate from depositing moves."""

import math
import re
import struct
import zlib
import zipfile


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


def thumbnail(path, plate):
    """Optional Studio rendering. Never substitute another plate or project."""
    if not zipfile.is_zipfile(path):
        return None
    name = f"Metadata/plate_{plate}.png"
    try:
        with zipfile.ZipFile(path) as archive:
            entries = [f for f in archive.infolist() if f.filename == name]
            if len(entries) != 1 or entries[0].file_size > 4 * 1024 * 1024:
                return None
            data = archive.read(entries[0])
    except (zipfile.BadZipFile, RuntimeError, OSError, zlib.error):
        return None
    if (len(data) >= 45 and data.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR")
            and all(0 < n <= 4096 for n in struct.unpack(">II", data[16:24]))
            and data.endswith(chunk(b"IEND", b""))):
        return data
    return None


class Views(Plate):
    """Collect a single feature-coloured section during the normal plate pass."""

    def __init__(self, area, colours, selected):
        super().__init__(area, colours)
        self.selected = selected
        self.number = 0
        self.height = None
        self.paths = bytearray()
        self.starts = []
        self.section = Plate(area, ["#1757AA", "#D95B09", "#8541AD"])

    def layer(self, z):
        self.number += 1
        if self.paths is not None:
            if self.number > 10000 or not math.isfinite(z):
                self.paths = None
            else:
                self.starts.append((len(self.paths), z))
        if self.number == self.selected:
            self.height = z

    def move(self, feature, tool, chords, width, z):
        super().move(feature, tool, chords, width, z)
        label = (feature or "").lower()
        colour = 1 if "support" in label else 2 if "brim" in label else 0
        if self.number == self.selected:
            self.section.move(feature, colour, chords, width, z)
        # Bounded preview only. Keep full precision for the independent checks.
        if self.paths is not None:
            if not self.number or self.missing or len(self.paths) + 9 * len(chords) > 18000000:
                self.paths = None
                return
            for start, end in chords:
                coords = [round(v * 20) for v in (*start, *end)]
                if min(coords) < -32768 or max(coords) > 32767:
                    self.paths = None
                    return
                self.paths.extend(struct.pack("<hhhhB", *coords, colour))

    def playback(self, count):
        if self.paths and self.number == count:
            return self.starts, self.paths
