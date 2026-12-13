"""Generate a keyed, connected STL for upright cylindrical fit trials, in mm."""

import argparse
import json
import math
import struct
from pathlib import Path

N = 128


def bounded(x, lo, hi):
    x = float(x)
    if not lo <= x <= hi:
        raise ValueError(f"Expected a finite value in [{lo}, {hi}] mm")
    return x


def build(diameter, depth, floor, wall, offsets):
    diameter = bounded(diameter, 1, 100)
    depth = bounded(depth, 0.1, 100)
    floor = bounded(floor, 0, 100)
    if 0 < floor < 0.1:
        raise ValueError("Use 0 for through holes or at least 0.1 mm for the base")
    wall = bounded(wall, 0.4, 30)
    sizes = [round(diameter + bounded(delta, -10, 10), 5) for delta in offsets]
    if (
        not 2 <= len(sizes) <= 12
        or min(sizes) < 1
        or max(sizes) > 100
        or any(round(b - a, 5) < 0.01 for a, b in zip(sizes, sizes[1:]))
    ):
        raise ValueError("Provide 2–12 increasing diameters in 1–100 mm with at least 0.01 mm between trials")
    r = max(sizes) / 2 + wall
    h = depth + floor
    tris = []
    layout = []

    def quad(a, b, c, d):
        tris.extend(((a, b, c), (a, c, d)))

    def pt(x, y, z):
        return tuple(round(v, 6) for v in (x, y, z))

    for k, size in enumerate(sizes):
        x0 = (2 * k + 1.5) * r
        layout.append(
            dict(diameter_mm=size, offset_mm=round(size - diameter, 5), x_mm=round(x0, 6), y_mm=round(r, 6))
        )
        ring = []
        for i in range(N):
            theta = i * 2 * math.pi / N
            c, s = math.cos(theta), math.sin(theta)
            x, y = (round(v / max(abs(c), abs(s)), 9) for v in (c, s))
            # Extend only the far left end into a pointer. Adjacent square
            # cells use identical edge samples and have no internal walls.
            ox = x0 + r * x
            if k == 0 and x == -1:
                ox -= r * 0.5 * (1 - abs(y))
            oy = r * (1 + y)
            ix, iy = x0 + c * size / 2, r + s * size / 2
            ring.append((pt(ox, oy, 0), pt(ox, oy, h), pt(ix, iy, floor), pt(ix, iy, h), x))
        for i, (o, t, b, u, x) in enumerate(ring):
            p, v, d, w, y = ring[(i + 1) % N]
            quad(t, v, w, u)
            quad(b, u, w, d)
            if not (x == y and ((x == -1 and k > 0) or (x == 1 and k < len(sizes) - 1))):
                quad(o, p, v, t)
            if floor:
                tris.extend(((pt(x0, r, 0), p, o), (pt(x0, r, floor), b, d)))
            else:
                quad(o, b, d, p)
    buf = bytearray(struct.pack("<80sI", b"Print Max fit strip | mm | smallest at pointed end", len(tris)))
    for a, b, c in tris:
        x, y, z = (v - u for u, v in zip(a, b))
        i, j, k = (v - u for u, v in zip(a, c))
        normal = (y * k - z * j, z * i - x * k, x * j - y * i)
        length = math.hypot(*normal)
        if length == 0:
            raise ValueError("Degenerate triangle")
        buf.extend(struct.pack("<12fH", *(n / length for n in normal), *a, *b, *c, 0))
    return buf, dict(
        from_pointed_end=layout,
        depth_mm=depth,
        floor_mm=floor,
        size_mm=[round(v, 6) for v in ((2 * len(sizes) + 0.5) * r, 2 * r, h)],
        segments=N,
        max_chord_loss_mm=round(max(sizes) * (1 - math.cos(math.pi / N)), 6),
        note="Nominal diameters across the full hole. Slice upright at 100% in mm. Check bed size, floor layers and paths. Confirm the selected fit again in the final wall, chamfer and flex geometry.",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--diameter", required=True, help="Measured hardware diameter")
    p.add_argument("--depth", required=True, help="Bore depth from the top")
    p.add_argument("--floor", default=0, help="Solid base below the bore, 0 for through (default)")
    p.add_argument("--wall", default=2, help="Minimum nominal outside wall (default 2 mm)")
    p.add_argument(
        "--offsets", default="-0.10,0,0.10,0.20", help="Diametral trials, e.g. --offsets=-0.10,0,0.10,0.20"
    )
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    try:
        if a.out.suffix.lower() != ".stl":
            raise ValueError("--out must name a new .stl")
        buf, m = build(a.diameter, a.depth, a.floor, a.wall, a.offsets.split(","))
        with a.out.open("xb") as f:
            f.write(buf)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    if a.json:
        print(json.dumps(m, indent=2))
    else:
        print(a.out, "×".join(f"{v:g}" for v in m["size_mm"]), "mm")
        print(
            "From the pointed end →", " / ".join(f"{v['diameter_mm']:g}" for v in m["from_pointed_end"]), "mm"
        )
        print(m["note"])


if __name__ == "__main__":
    main()
