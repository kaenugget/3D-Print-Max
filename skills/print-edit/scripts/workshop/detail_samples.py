"""Small print-quality tests and flat-printing mechanism references, in mm."""

import math

from core import add, box, cut, cylinder, extrude

WIDTHS = (0.20, 0.25, 0.30, 0.35, 0.40, 0.50, 0.60, 0.80, 1.00)
FLATS = (5.6, 5.8, 6.0)


def linework():
    # Looking down on the plate, the cut corner marks the first raised L.
    plate = extrude([(0, 3), (3, 0), (56, 0), (56, 28), (0, 28)], 1.2)
    strokes, grooves = [], []
    for i, w in enumerate(WIDTHS):
        x = 4 + i * 6
        elbow = extrude([(0, 0), (3, 0), (3, w), (w, w), (w, 10), (0, 10)], 0.8)
        strokes.append(elbow.copy().apply_translation([x - w / 2, 2, 1.0]))
        grooves.append(elbow.apply_translation([x - w / 2, 16, 0.6]))
    widths = ", ".join(f"{w:.2f}" for w in WIDTHS)
    return {"linework": cut(add(plate, *strokes), *grooves)}, (
        f"Cut corner at lower left. From left to right, both rows are {widths} mm wide. "
        "Bottom row raised 0.60 mm, top row engraved 0.60 mm. Slice flat at 100% scale. "
        "Compare Classic and Arachne with all other settings fixed. Check each leg and corner "
        "in Preview and after cooling. Record the smallest intact raised L and the smallest "
        "open groove separately. Test the actual lettering one size wider. Check colour depth separately."
    )


def contour():
    # Extrude XZ profiles across the bed. Three inclines and a round crown.
    def band(points, y):
        return extrude(points, 7).apply_transform(
            [[1, 0, 0, 0], [0, 0, -1, y + 7], [0, 1, 0, 0], [0, 0, 0, 1]]
        )

    parts = [box(0, 0, 0, 32, 35, 1.2)]
    for i, run in enumerate((30, 15, 6)):
        parts.append(band([(1, 1), (31, 1), (31, 7.2), (31 - run, 1.2)], 1 + i * 8.5))
    arc = [
        (16 + 15 * math.cos(i * math.pi / 96), 1.2 + 6 * math.sin(i * math.pi / 96)) for i in range(97)
    ]
    parts.append(band([(1, 1), (31, 1), *arc], 26.5))
    return {"contour": add(*parts)}, (
        "Each ramp rises 6 mm over 30, 15 or 6 mm. The fourth strip has a rounded crown. "
        "Hold orientation, first layer, lighting and filament fixed. Compare two supported layer heights "
        "or try finer layers only around the crown. Check the steps under side light and compare time. "
        "Use the coarsest result that looks good at the intended distance."
    )


def seam():
    return {"seam": cut(cylinder(0, 0, 0, 24, 18), cylinder(0, 0, -1, 20, 20))}, (
        "Print upright. Compare an aligned seam with a contour scarf on the same side of this round sleeve. "
        "Check the seam markers and outside paths in Preview. Feel the cooled join, inspect for gaps under "
        "side light and check both diameters before using it on a fit. A vertical join differs from horizontal steps."
    )


def channel():
    # No floor or fourth wall. Reach the interface from the open end.
    body = add(
        box(0, 0, 0, 2.4, 20, 14),
        box(26.4, 0, 0, 2.4, 20, 14),
        box(0, 17.6, 0, 28.8, 2.4, 14),
        box(0, 0, 12, 28.8, 20, 2.4),
    )
    return {"support-channel": body}, (
        "Keep the 24 mm wide, 12 mm high opening on the bed. First check whether turning the part roof-down "
        "avoids supports. To test removal, slice roof-up with same-material supports. Confirm interface paths "
        "under the roof and an exit through the front or open bottom. Change only the top Z gap between trials. "
        "After cooling compare release effort, trapped pieces, scars and sag. Check the real part has the same access."
    )


def dimensions():
    outline = [(0, 3), (3, 0), (30, 0), (30, 20), (0, 20)]
    frame = cut(extrude(outline, 10), box(3, 3, -1, 24, 14, 12))
    return {"dimensions": frame}, (
        "Cut corner at front left. Leave at 100% scale. After cooling measure the 30 × 20 mm outside and "
        "24 × 14 mm opening at mid-height away from the seam. Compare the outside near the bed and measure "
        "the 10 mm height. A wide base alone suggests first-layer spread. Check flow and repeat before changing "
        "compensation. One frame cannot establish machine calibration."
    )


def keyhole():
    plate = cut(
        box(0, 0, 0, 20, 32, 3),
        cylinder(10, 9, -1, 10, 5),
        box(7.5, 9, -1, 5, 15, 5),
        cylinder(10, 24, -1, 5, 5),
    )
    peg = add(cylinder(0, 0, 0, 9, 2), cylinder(0, 0, 1.8, 4, 12.2))
    return {"plate": plate, "peg": peg}, (
        "Print separately, peg head down. Pass the 9 mm head through the 10 mm opening. Slide the 4 mm stem "
        "along the 5 mm slot. Check head clearance and reverse the motion to remove it. This loose hand sample "
        "has no anchoring or load rating."
    )


def turn_button():
    plate = cut(box(0, 0, 0, 32, 24, 3), box(6.5, 8.5, -1, 19, 7, 5))
    key = add(box(-9, -3, 0, 18, 6, 3), cylinder(0, 0, 2.8, 5, 14.2))
    return {"plate": plate, "key": key}, (
        "Print separately, crossbar flat. Slide the 18 × 6 mm bar through the 19 × 7 mm slot, clear the far "
        "face and turn the 5 mm stem a quarter turn by hand. Check that it catches, then turn back to release. "
        "Leave room behind the plate for the sweep. No detent, clamping force or load rating."
    )


def nut_trap():
    plate = extrude([(0, 3), (3, 0), (36, 0), (36, 14), (0, 14)], 5)
    for x, flats in zip((6, 18, 30), FLATS):
        r = flats / math.sqrt(3)
        hexagon = [
            (x + r * math.cos(i * math.pi / 3), 7 + r * math.sin(i * math.pi / 3)) for i in range(6)
        ]
        plate = cut(
            plate, extrude(hexagon, 3).apply_translation([0, 0, 2.4]), cylinder(x, 7, -1, 3.5, 7)
        )
    return {"nut-trap": plate}, (
        "Print pockets up. From the clipped end, hex seats measure 5.6, 5.8 and 6.0 mm across flats, "
        "2.6 mm deep with a 3.5 mm through-hole. Measure your own nut and screw first. Try the widest seat "
        "first. Check finger seating, resistance to spinning and screw access. The nut can fall out when inverted."
    )


def cable_clip():
    # A flat U spring, flared entrance and a round test plug.
    parts = {}
    for throat in (5.5, 6.0):
        d = (6.6 - throat) / 2
        half = [
            (0, 0),
            (4.9, 0),
            (4.9, 19),
            (3.8, 19),
            (3.3 - d, 17),
            (3.3 - d, 16.4),
            (3.3, 15.4),
            (3.3, 3),
            (2.3, 2),
            (0, 2),
        ]
        parts[f"clip-{int(throat * 10)}"] = extrude(
            half + [(-x, y) for x, y in reversed(half[1:-1])], 6
        )
    parts["rod"] = cylinder(0, 0, 0, 6, 16)
    return parts, (
        "Print clips flat and rod standing, arranged separately. Both channels are 6.6 mm inside. "
        "Test the 6 mm rod sideways through the 6.0 mm mouth (clip-60), then 5.5 mm (clip-55). "
        "Check release, stress marks and permanent spread after cycling. Try a loose, unpowered cable "
        "only if the jacket stays unmarked. No load or strain-relief rating."
    )


BUILDERS = {
    "linework": linework,
    "contour": contour,
    "seam": seam,
    "support-channel": channel,
    "dimensions": dimensions,
    "keyhole": keyhole,
    "turn-button": turn_button,
    "nut-trap": nut_trap,
    "cable-clip": cable_clip,
}
