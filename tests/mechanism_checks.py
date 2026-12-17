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


def joints(report):
    root = Path(__file__).resolve().parents[1] / "examples/workshop"
    for name, file, shift, travel in [
        ("in-place-hinge", "pivot", (-22, -6.5, 0), 15),
        ("captive-slider", "carriage", (0, -11, 0), 8),
    ]:
        shells = tm.load(root / name / (file + ".stl")).split(only_watertight=False)
        assert len(shells) == 2 and all(
            q.is_volume and abs(q.bounds[0, 2]) < 1e-6 for q in shells
        )
        fixed, moving = [
            m.Manifold(
                m.Mesh(q.vertices.astype(np.float32), q.faces.astype(np.uint32))
            ).translate(shift)
            for q in sorted(shells, key=lambda q: q.bounds[0, 0])
        ]

        def pose(amount):
            if name == "in-place-hinge":
                return moving.rotate((0, 0, amount))
            return moving.translate((amount, 0, 0))

        samples = [overlap(fixed, pose(t)) for t in np.linspace(-travel, travel, 61)]
        stops = [
            overlap(fixed, pose(side * (45 if name == "in-place-hinge" else 10)))
            for side in (-1, 1)
        ]
        assert (
            max(samples) < 1e-6
            and min(stops) > 0.1
            and overlap(fixed, moving.translate((0, 0, 1.5))) > 0.1
        )
        report[name] = dict(
            poses=len(samples), max_overlap_mm3=max(samples), stop_overlap_mm3=stops
        )

    guide = solid("sliding-lock/guide")
    keeper = solid("sliding-lock/keeper").translate((0, 0, 20))
    # With the bolt axis along Z its 6 mm width is Y and 4 mm height is -X.
    bolt = solid("sliding-lock/bolt").rotate((0, -90, 0)).rotate((0, 0, 90))
    bolt = bolt.translate((11.5, 6.5, -6))
    assert all(
        overlap(s, bolt.translate((0, 0, t))) < 1e-6
        for t in range(-36, 1)
        for s in (guide, keeper)
    )
    assert overlap(guide, bolt.translate((0, 0, 1))) > 1
    assert bolt.bounding_box()[5] - 18 < 20
    report["sliding-lock"] = (
        "Clear through guide and keeper, withdrawal clears keeper, handle stops"
    )

    receiver = solid("button-release/receiver")
    spring = solid("button-release/spring").translate((-6, 2.4, 1.81))
    assert (
        overlap(receiver, spring) < 1e-6
        and overlap(receiver, spring.translate((-2, 0, 0))) > 1
    )
    report["button-release"] = (
        "Tooth clears window at rest and catches on reverse. Flex untested"
    )

    base = solid("ratchet/pivot").translate((-8, -7, 0))
    wheel = solid("ratchet/wheel").translate((-15, -15, 2.01))
    pawl = solid("ratchet/pawl").translate((12.8, -0.2, 2.01))
    assert max(overlap(base, q) for q in (wheel, pawl)) < 1e-6
    assert overlap(wheel, pawl) < 1e-6
    assert overlap(wheel.rotate((0, 0, 6)), pawl) > 0.1
    report["ratchet"] = (
        "Jig fits, one tooth engages rigid pawl. Deflection and release untested"
    )

    jig = solid("gears/centres").translate((-6, -6, 0))
    a = solid("gears/gear-18").translate((-15, -15, 2.01))
    b = solid("gears/gear-24").translate((-19.5, -19.5, 2.01))
    free = []
    for t in np.linspace(0, 20, 41):
        moving = a.rotate((0, 0, t))
        driven = b.rotate((0, 0, 7.5 - 0.75 * t)).translate((31.5, 0, 0))
        free.extend(
            [overlap(moving, driven), overlap(jig, moving), overlap(jig, driven)]
        )
    assert max(free) < 1e-6 and overlap(a, b.translate((31.5, 0, 0))) > 1
    report["gears"] = dict(poses=41, max_overlap_mm3=max(free))

    plate = solid("adjustable-hinge/sector").translate((-17, -17, 0))
    link = solid("adjustable-hinge/link").translate((-17, -17, 3))
    peg = solid("adjustable-hinge/index").translate((-3.5, -3.5, -2))
    assert max(overlap(peg, v) for v in (plate, link)) < 1e-6
    for angle in (0, 30, 60, 90):
        index = peg.translate((12, 0, 0)).rotate((0, 0, angle))
        assert (
            max(overlap(index, v) for v in (plate, link.rotate((0, 0, angle)))) < 1e-6
        )
    assert overlap(plate, peg.translate((12, 0, 0)).rotate((0, 0, 15))) > 1
    report["adjustable-hinge"] = (
        "Centre and four indexed positions clear, halfway position blocked"
    )

    seat = solid("gasket/seat").translate((-19, -19, 0))
    well = solid("gasket/well").translate((-19, -19, 4))
    annulus = (
        m.Manifold.cylinder(1.49, 14.3, 14.3, 96)
        - m.Manifold.cylinder(1.49, 11.7, 11.7, 96)
    ).translate((0, 0, 2.51))
    assert (
        overlap(seat, annulus) < 1e-6
        and overlap(seat, annulus.translate((0, 0, -0.1))) > 1
    )
    assert (
        overlap(seat, well) < 1e-6 and overlap(well, annulus.translate((0, 0, 0.1))) > 1
    )
    vessel = solid("leak-cup/cup").translate((-16, -16, 0))
    water = m.Manifold.cylinder(5, 13.9, 13.9, 96).translate((0, 0, 2.01))
    assert (
        overlap(vessel, water) < 1e-6
        and overlap(vessel, water.translate((0, 0, -0.1))) > 1
    )
    report["gasket"] = "Groove depth and cover position checked"
    report["leak-cup"] = "Base and 5 mm fill region checked"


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
            key.rotate((0, 0, 90 if turn else 0)).translate(
                (x, y + (0 if turn else 15), -h + 0.25)
            ),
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
        report["clip-" + size] = {
            "rigid_throat_overlap_mm3": mouth,
            "seated_overlap_mm3": free,
        }
    nut = solid("nut-trap/nut-trap")
    r = 5.5 / math.sqrt(3)
    hexbit = m.CrossSection(
        [
            [
                (r * math.cos(i * math.pi / 3), r * math.sin(i * math.pi / 3))
                for i in range(6)
            ]
        ]
    ).extrude(2.4)
    for x in [6, 18, 30]:
        for angle in (0, 30):
            block = overlap(nut, hexbit.rotate((0, 0, angle)).translate((x, 7, 2.61)))
            assert (block > 0.01) == (angle > 0)
        assert (
            overlap(nut, m.Manifold.cylinder(6, 1.5, 1.5, 64).translate((x, 7, -0.5)))
            < 1e-6
        )
    report["nut-trap"] = (
        "5.5 mm across flats / 2.4 mm height enters, 30° rotation blocked, 3 mm pin clears at all three seats"
    )
    joints(report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    check()
