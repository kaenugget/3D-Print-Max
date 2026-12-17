"""Draw assembly sections from the actual STL files, in the tested poses."""

from math import cos, radians, sin
from pathlib import Path

import trimesh

LIBRARY = Path(__file__).resolve().parents[1] / "examples/workshop"
INK, TEAL, GOLD = "#23405a", "#127c7a", "#ea9d37"


def section(mesh, z, x, y, scale, colour, angle=0):
    lines = mesh.section(plane_origin=(0, 0, z), plane_normal=(0, 0, 1))
    c, s = cos(radians(angle)), sin(radians(angle))
    paths = []
    for loop in lines.discrete:
        points = [
            f"{x + scale * (a * c - b * s):.2f},{y - scale * (a * s + b * c):.2f}"
            for a, b, _ in loop
        ]
        paths.append("M" + " ".join(points) + "Z")
    return f'<path d="{"".join(paths)}" fill-rule="evenodd" fill="{colour}"/>'


def placed(file, x, y):
    return trimesh.load(LIBRARY / (file + ".stl")).apply_translation([x, y, 0])


def sheet():
    yield """<svg xmlns="http://www.w3.org/2000/svg" width="800" height="548" viewBox="0 0 800 548" role="img" aria-labelledby="title desc">
<title id="title">Four sections through the supplied test parts</title>
<desc id="desc">The pivot sits inside the open collar. The orange button projects through a side window. An 18 tooth gear meshes with a 24 tooth gear. A thin pawl rests between teeth on a ratchet.</desc>
<rect width="800" height="548" rx="16" fill="#f5f7fa"/>
<path d="M400 16V532M20 224H780" fill="none" stroke="#ccd6dd"/>
<g text-anchor="middle" font-family="system-ui,sans-serif" font-size="23" font-weight="600" fill="#152e45">
<text x="200" y="42">Captive hinge</text><text x="600" y="42">Push-button release</text>
<text x="200" y="265">Spur gears</text><text x="600" y="265">Ratchet</text>
</g>"""
    pin, leaf = sorted(
        placed("in-place-hinge/pivot", -22, -6.5).split(), key=lambda m: m.bounds[0, 0]
    )
    yield section(pin, 5, 200, 122, 7.6, INK)
    yield section(leaf, 5, 200, 122, 7.6, GOLD, 12)
    yield section(placed("button-release/receiver", 0, 0), 2.5, 486, 183, 8.15, TEAL)
    yield section(placed("button-release/spring", -6, 2.4), 1, 486, 183, 8.15, GOLD)
    for name, r, x, shade, angle in [
        ("gear-18", 15, 112, TEAL, 0),
        ("gear-24", 19.5, 275.8, GOLD, 7.5),
    ]:
        yield section(placed("gears/" + name, -r, -r), 2, x, 389, 5.2, shade, angle)
    yield section(placed("gears/centres", -6, -6), 4, 112, 389, 5.2, INK)
    yield section(placed("ratchet/wheel", -15, -15), 2, 580, 429, 4.5, TEAL)
    yield section(placed("ratchet/pawl", 12.8, -0.2), 2, 580, 429, 4.5, GOLD)
    yield section(placed("ratchet/pivot", -8, -7), 4, 580, 429, 4.5, INK)
    yield """<g text-anchor="middle" font-family="system-ui,sans-serif" font-size="19" fill="#314659">
<text x="200" y="202">Swing the orange leaf.</text>
<text x="600" y="202">Press the tooth down, then slide left.</text>
<text x="200" y="526">Four turns on the left, three on the right.</text>
<text x="600" y="526">The orange arm catches a tooth.</text>
</g></svg>"""


if __name__ == "__main__":
    print("\n".join(sheet()))
