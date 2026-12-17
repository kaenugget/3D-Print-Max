"""Rigid checks on saved STLs. No force, strength or continuous clearance claim."""

import json
import math
from pathlib import Path

import manifold3d as m
import numpy as np
import trimesh as tm


def solid(name):
    p = (Path(__file__).resolve().parents[1] / "examples/workshop") / (name + ".stl")
    q = tm.load(p)
    assert q.is_volume and q.body_count == 1 and q.area_faces.min() > 1e-7, name
    v = m.Manifold(m.Mesh(q.vertices.astype(np.float32), q.faces.astype(np.uint32)))
    assert v.status() == m.Error.NoError and v.volume() > 0 and v.genus() >= 0
    return v


def overlap(a, b):
    o = a ^ b
    assert o.status() == m.Error.NoError
    return o.volume()


def check():
    report = {}

    for name, insert, x, y, h, cx, cy in [
        ("turn-button", "key", 16, 12, 3, 9, 3),
        ("keyhole", "peg", 10, 9, 2, 4.5, 4.5),
    ]:
        plate = solid(name + "/plate")
        key = solid(name + "/" + insert).translate((-cx, -cy, 0))
        turn = name == "turn-button"
        samples = []
        for z in np.linspace(3.5, -h - 0.25, 61):
            samples.append(overlap(plate, key.translate((x, y, z))))
        for i in range(91):
            samples.append(
                overlap(
                    plate,
                    key.rotate((0, 0, i if turn else 0)).translate(
                        (x, y + (0 if turn else i / 6), -h - 0.25)
                    ),
                )
            )
        blocked = overlap(
            plate,
            key.rotate((0, 0, 90 if turn else 0)).translate((x, y + (0 if turn else 15), -h + 0.25)),
        )
        assert max(samples) < 1e-6 and blocked > 1
        report[name] = {
            "tested_poses": len(samples),
            "max_overlap_mm3": max(samples),
            "withdrawal_at_end_overlap_mm3": blocked,
        }
    rod = solid("cable-clip/rod")
    for size in ("55", "60"):
        clip = solid("cable-clip/clip-" + size)
        free = overlap(clip, rod.translate((1.9, 7, -5)))
        mouth = overlap(clip, rod.translate((1.9, 13.7, -5)))
        assert free < 1e-6
        if size == "55":
            assert mouth > 0.01
        else:
            assert mouth < 1e-5
        report["clip-" + size] = {"rigid_throat_overlap_mm3": mouth, "seated_overlap_mm3": free}
    nut = solid("nut-trap/nut-trap")
    r = 5.5 / math.sqrt(3)
    hexbit = m.CrossSection(
        [[(r * math.cos(i * math.pi / 3), r * math.sin(i * math.pi / 3)) for i in range(6)]]
    ).extrude(2.4)
    for x in [6, 18, 30]:
        for angle in (0, 30):
            block = overlap(nut, hexbit.rotate((0, 0, angle)).translate((x, 7, 2.61)))
            assert (block > 0.01) == (angle > 0)
        assert overlap(nut, m.Manifold.cylinder(6, 1.5, 1.5, 64).translate((x, 7, -0.5))) < 1e-6
    report["nut-trap"] = (
        "5.5 mm across flats / 2.4 mm height enters, 30° rotation blocked, 3 mm pin clears at all three seats"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    check()
