"""Small, single-solid filament trials. No machine code or slicer overrides."""

import math
from core import add, box, cylinder, extrude

NOTES = {
    "first-layer": "0.20 mm square. Use a 0.20 mm first layer. Check Preview for one layer. Inspect lines and lift.",
    "flow-tile": "Compare flat tops under raking light with ironing off. Use the slicer flow-ratio routine for a calibrated sweep.",
    "stringing": "Two posts 30 mm apart centre to centre. Inspect threads. Check dryness before changing retraction.",
    "bridge": "Unsupported clear spans increase from 5 to 20 mm in 5 mm steps. Disable supports and inspect the undersides.",
    "overhang": "From the shortest to tallest slab the slopes are 30, 45, 55 and 65 degrees from vertical. Disable supports.",
    "texture": "Compare an untreated wall against exterior fuzzy skin at the same seam position. Check touch and added width.",
    "ironing": "Compare ironing off and on over the stepped top and rim. Hold flow ratio constant.",
    "flex": "Bend the strip gently over the same radius after cooling. Compare recovery, varying only wall count or infill.",
    "swatch": "Steps are 0.20, 0.40, 0.60, 0.80 and 1.00 mm thick. Use 0.20 mm first and normal layers. Compare over white and black.",
    "corner": "Inspect outside corners and seam under side light. Use the slicer pressure advance routine for numeric calibration.",
}


def sample(kind):
    if kind == "first-layer":
        return box(0, 0, 0, 32, 32, .2)
    if kind == "flow-tile":
        return box(0, 0, 0, 28, 28, 2)
    if kind == "stringing":
        return add(box(0, 0, 0, 40, 10, 1), *(cylinder(x, 5, .8, 5, 22.2) for x in (5, 35)))
    if kind == "bridge":
        return add(box(0, 0, 10, 65, 10, 1.6), *(box(x, 0, 0, 3, 10, 10.4) for x in (0, 8, 21, 39, 62)))
    if kind == "overhang":
        shapes = [box(0, 0, 0, 35, 40, 1)]
        for i, angle in enumerate((30, 45, 55, 65)):
            h = 7 + i * 2
            run = h * math.tan(math.radians(angle))
            slab = extrude([(0, 0), (5, 0), (5, 3), (5+run, 3+h), (0, 3+h)], 7)
            slab.apply_transform([[1,0,0,0],[0,0,-1,9+i*10],[0,1,0,0],[0,0,0,1]])
            shapes.append(slab)
        return add(*shapes)
    if kind == "texture":
        return add(box(0, 0, 0, 34, 10, 1), box(0, 4, .8, 34, 2, 17.2))
    if kind == "ironing":
        return add(box(0, 0, 0, 32, 24, 2), box(3, 3, 1.8, 26, 18, 1.2))
    if kind == "flex":
        return box(0, 0, 0, 65, 12, 4)
    if kind == "swatch":
        return add(*(box(i*10, 0, 0, 50-i*10, 20, .2*(i+1)) for i in range(5)))
    if kind == "corner":
        return add(box(0, 0, 0, 25, 2, 12), box(0, 0, 0, 2, 25, 12))
    raise ValueError("Unknown filament trial")
