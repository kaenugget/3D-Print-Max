"""Original dimensioned FDM experiments. All dimensions in millimetres."""

from math import acos, cos, pi, radians, sin, tan

import numpy as np
import trimesh as tm

from core import add, box, cut, cylinder, extrude


def spindle(offset, extension):
    """45 degree flares with an offset bore following both surfaces."""
    end = 4 + offset
    waist = 2.5 + offset
    return (
        tm.creation.revolve(
            [
                [0, -extension],
                [end, -extension],
                [end, 0],
                [waist, 1.5],
                [waist, 8.5],
                [end, 10],
                [end, 10 + extension],
                [0, 10 + extension],
            ],
            sections=96,
        )
        if extension
        else tm.creation.revolve(
            [[0, 0], [end, 0], [waist, 1.5], [waist, 8.5], [end, 10], [0, 10]],
            sections=96,
        )
    )


def hinge():
    pin = add(spindle(0, 0), box(-22, -1.2, 0, 21, 2.4, 10))
    mouth = extrude([(0, 0), (-10, 10), (-10, -10)], 12).apply_translation([0, 0, -1])
    leaf = cut(
        add(cylinder(0, 0, 0, 13, 10), box(5, -2, 0, 17, 4, 10)),
        spindle(0.65, 1),
        mouth,
    )
    return {"pivot": tm.util.concatenate([pin, leaf])}, (
        "Keep both shells together as supplied, flat, supports off. Check the C-shaped gap from layer one "
        "through both flares (0.65 mm radial at the waist). After cooling, gently swing the long leaf 15° "
        "each way. Stop if fused. Check first-layer spread and the seam before increasing the gap."
    )


def along_x(points, start, length):
    # Extrude a YZ section along X without reflecting the winding.
    return extrude(points, length).apply_transform(
        np.array([[0, 0, 1, start], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1]])
    )


def slider():
    rail = add(
        along_x([(-2.5, 0), (2.5, 0), (7.5, 5), (-7.5, 5)], 1, 34),
        box(0, -11, 0, 3, 22, 7),
        box(33, -11, 0, 3, 22, 7),
    )
    saddle = along_x(
        [
            (-11, 0),
            (-3.2, 0),
            (-8.2, 5),
            (-8.2, 5.6),
            (8.2, 5.6),
            (8.2, 5),
            (3.2, 0),
            (11, 0),
            (11, 8),
            (-11, 8),
        ],
        12,
        12,
    )
    return {"carriage": tm.util.concatenate([rail, saddle])}, (
        "Keep the two shells aligned and flat. Disable supports inside the track. Inspect both 0.70 mm "
        "horizontal gaps and the 0.60 mm space under the bridge. Cool completely and try 8 mm travel "
        "either way. Stop at resistance. Look for a sagging roof or flared first layer."
    )


def button():
    tongue = extrude(
        [
            (0, 0),
            (37, 0),
            (37, 3),
            (6, 3),
            (6, 9),
            (36, 9),
            (36, 10.6),
            (32, 12.6),
            (30, 12.6),
            (30, 10.6),
            (6, 10.6),
            (6, 11),
            (0, 11),
        ],
        4,
    )
    # Open top for observing the flexure and accessing the tooth.
    catch = add(
        box(0, 0, 0, 34, 15.8, 1.8),
        box(0, 0, 1.5, 34, 2, 4.6),
        box(0, 13.4, 1.5, 23.6, 2.4, 4.6),
        box(30.5, 13.4, 1.5, 3.5, 2.4, 4.6),
    )
    return {"spring": tongue, "receiver": catch}, (
        "Print separately, flat. Slide the fork along the open tray with the ramp facing the window. "
        "The tooth should spring out when the handle reaches the tray. Press the tooth inward through "
        "the side window and slide back. Keep the fork flat. Check whitening and return after five cycles. "
        "This open teaching model does not prevent lifting."
    )


def lock():
    # 6 x 4 bolt, 0.35 on each side. Stand the keepers on end.
    def guide(n):
        return cut(box(0, 0, 0, 11, 9, n), box(2.15, 2.15, -1, 6.7, 4.7, n + 2))

    bolt = extrude(
        [(0, 0), (6, 0), (6, 3), (42, 3), (42, 9), (6, 9), (6, 12), (0, 12)], 4
    )
    return {"bolt": bolt, "guide": guide(16), "keeper": guide(8)}, (
        "Print separately with the holes vertical. Lay both tunnels on matching faces, narrow one last. "
        "Leave 4 mm between them. Slide the flat 6 × 4 mm shaft through both, then withdraw 18 mm "
        "from the fully inserted position to release the keeper. Check corner drag and tab access."
    )


def polar(r, a):
    return r * cos(a), r * sin(a)


def ratchet():
    points = [
        polar(r, radians(30 * i + a))
        for i in range(12)
        for a, r in [(0, 12), (4, 12), (24, 15), (28, 15), (29, 12)]
    ]
    wheel = cut(extrude(points, 4), cylinder(0, 0, -1, 5.6, 6))
    stand = add(
        box(-8, -7, 0, 32, 14, 2),
        cylinder(0, 0, 1, 5, 7),
        box(16, -7, 0, 8, 40, 2),
        *(cylinder(20, y, 1, 3, 7) for y in (25, 30)),
    )
    # The two pegs locate the grip. The tangential pawl can bend away from the wheel.
    finger = extrude(
        [
            (12.8, 0.35),
            (16.5, -0.2),
            (18, 0),
            (18, 25),
            (16.5, 25),
            (16.5, 3.6),
            (12.8, 1.2),
        ],
        4,
    )
    pawl = cut(
        add(finger, box(16, 22, 0, 8, 11, 4)),
        *(cylinder(20, y, -1, 3.5, 6) for y in (25, 30)),
    )
    return {"wheel": wheel, "pivot": stand, "pawl": pawl}, (
        "Print the three parts separately, flat. Place the wheel over the pin. Lower the grip "
        "onto both smaller pins with the tip in a valley. Turn gently by "
        "hand to compare the long ramp with the steep return. Lift the pawl to reset. No load or safety lock."
    )


def gear(n):
    """Standard pitch circles. Thin each tooth 0.22 mm at pitch for this trial."""
    pitch = n * 1.5 / 2
    pressure = radians(20)
    base = pitch * cos(pressure)
    root = pitch - 1.25 * 1.5

    def angle(r):
        alpha = acos(min(1, base / r))
        return (
            pi / (2 * n)
            - 0.11 / pitch
            + tan(pressure)
            - pressure
            - (tan(alpha) - alpha)
        )

    flank = [(r, angle(r)) for r in [root, *np.linspace(base, pitch + 1.5, 13)]]
    outline = []
    for i in range(n):
        centre = 2 * pi * i / n
        outline.extend(polar(r, centre - a) for r, a in flank)
        outline.append(polar(pitch + 1.5, centre))
        outline.extend(polar(r, centre + a) for r, a in reversed(flank))
        outline.append(polar(root, centre + pi / n))
    return cut(extrude(outline, 4), cylinder(0, 0, -1, 5.6, 6))


def gears():
    jig = add(box(0, 0, 0, 43.5, 12, 2), *(cylinder(x, 6, 1, 5, 7) for x in (6, 37.5)))
    return {"gear-18": gear(18), "gear-24": gear(24), "centres": jig}, (
        "Print three pieces separately, flat. Place the 18 and 24 tooth wheels on the two posts "
        "31.5 mm apart. Start with a tooth facing a valley. Four hand turns of the smaller wheel "
        "should give three reverse turns of the larger one. Check binding and backlash. No powered use."
    )


def adjustable():
    def arm(angles):
        base = add(cylinder(0, 0, 0, 34, 3), box(10, -4, 0, 25, 8, 3))
        return cut(
            base,
            cylinder(0, 0, -1, 4.6, 5),
            *(cylinder(*polar(12, radians(a)), -1, 4.6, 5) for a in angles),
        )

    def pin():
        return add(cylinder(0, 0, 0, 7, 2), cylinder(0, 0, 1, 4, 9))

    return {
        "sector": arm([0, 30, 60, 90]),
        "link": arm([0]),
        "pivot": pin(),
        "index": pin(),
    }, (
        "Print four separate pieces. Stack links and insert a centre pin. Insert the second pin through "
        "the matching outer holes at 0°, 30°, 60° or 90°. Remove it before turning. Check play at the "
        "tip with both pins in. Loose pins, no load rating."
    )


def gasket():
    # Recess in a flat base, separate annular test well. The open well lets
    # the owner observe leakage and the central water level without a clamp.
    groove = cut(cylinder(0, 0, 2.5, 28.7, 3), cylinder(0, 0, 2, 23.3, 4))
    return {
        "seat": cut(cylinder(0, 0, 0, 38, 4), groove),
        "well": cut(cylinder(0, 0, 0, 38, 10), cylinder(0, 0, -1, 19, 12)),
    }, (
        "Print flat and separate, groove up. Measure your soft 24 mm ID × 2 mm section O-ring and "
        "the cooled groove (2.70 wide × 1.50 deep). Seat the ring without twist. Centre the well, hold "
        "the flat faces together and add a few drops inside on a tray. Look for wet tissue outside. "
        "Try without the ring as a control. Unpressurised only. No waterproof rating."
    )


def cup():
    return {"cup": cut(cylinder(0, 0, 0, 32, 18), cylinder(0, 0, 2, 28, 18))}, (
        "Print open end up. On dry tissue in a tray away from electronics, add 5 mm of room-temperature "
        "water. Check the seam and bottom after 5 and 30 minutes. Empty, dry and repeat with one setting "
        "changed. No pressure, drinking water or waterproof rating."
    )


IN_PLACE = {"in-place-hinge", "captive-slider"}
BUILDERS = {
    "in-place-hinge": hinge,
    "captive-slider": slider,
    "button-release": button,
    "sliding-lock": lock,
    "ratchet": ratchet,
    "gears": gears,
    "adjustable-hinge": adjustable,
    "gasket": gasket,
    "leak-cup": cup,
}
