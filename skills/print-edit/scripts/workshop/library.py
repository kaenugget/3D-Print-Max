"""Original cross-section trials, millimetres. No print profiles embedded."""

from detail_samples import BUILDERS as DETAILS
from mechanism_samples import BUILDERS as MECHANISMS, IN_PLACE
from core import box, add, check, cut, extrude, save, require


BUILDERS = {**DETAILS, **MECHANISMS}

def make(a, folder):
    parts = {}
    from filament_samples import NOTES, sample
    if a.kind in BUILDERS:
        parts, note = BUILDERS[a.kind]()
    elif a.kind in NOTES:
        parts[a.kind] = sample(a.kind)
        note = NOTES[a.kind]
    elif a.kind == "support":
        # One vertical web, a roof and a clear bed underneath the projected ledge.
        parts["ledge"] = add(box(0, 0, 0, 8, 18, 17), box(0, 0, 16, 26, 18, 3))
        note = "Keep the tall web on the bed. Support the 18 mm cantilever. Compare release effort, scars and sag."
    elif a.kind == "slide":
        # Extrusion is the insertion axis. Offset the trapezoid in its normal direction.
        section = [(-9, 0), (9, 0), (9, 3), (3, 3), (3, 4), (5, 7), (-5, 7), (-3, 4), (-3, 3), (-9, 3)]
        from shapely.geometry import Polygon

        rail = Polygon(section)
        parts["rail"] = extrude(rail, 26)
        for gap in (0.15, 0.25, 0.35):
            tool = extrude(rail.buffer(gap, join_style="mitre"), 18).apply_translation([0, 0, -1])
            jaw = cut(box(-9, 3 + gap, 0, 18, 7, 16), tool)
            parts[f"jaw-{round(gap * 100):02}"] = jaw
        note = "Print standing as supplied. Arrange separately. Slide each jaw along the rail from the end. Try 0.35 mm first, then 0.25 and 0.15. Check play and binding."
    else:
        # Flat J profile with a rounded return, intended for loose cable routing.
        from shapely.geometry import LineString

        for width in (4, 6, 8):
            spine = LineString([(0, 18), (0, 0), (width + 3, 0), (width + 3, 9)])
            parts[f"hook-{width}"] = extrude(spine.buffer(1.5, quad_segs=12), 8)
        note = "Print flat and arrange separately. The open J channels have 4, 6 and 8 mm nominal gaps. Check a loose cable or sample rod. No load rating."
    files = []
    for name, m in parts.items():
        check(m)
        count = 2 if a.kind in IN_PLACE else 1
        require(m.body_count == count, "Unexpected number of sample components")
        if count > 1:
            for shell in m.split(only_watertight=False):
                check(shell)
        m.apply_translation(-m.bounds[0])
        files.append(save(folder, name, m))
        require(files[-1]["shells"] == count, "Component count changed on reopen")
    return dict(files=files, instructions=note, physical_test="pending")
