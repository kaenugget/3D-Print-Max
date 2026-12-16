"""Make a small, intentionally flawed parser fixture. Never send this file to a printer."""

import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
out.mkdir()
lines = [
    "; Synthetic measurement exercise only. Never print.",
    "; total layer number: 3",
    "; model printing time: 2m; total estimated time: 4m",
    "; total filament weight [g] : 1,2",
    "; filament_type = PLA;PLA",
    "; filament_colour = #FFFFFF;#E90091",
    "; LINE_WIDTH: 0.38",
    "M83",
    "M109 S190",
]
regions = []
for i, (left, right) in enumerate(((2, 16), (21, 35), (40, 54))):
    regions.append(
        dict(
            role=f"stroke {i + 1}",
            slot="A2",
            colour="#E90091",
            min_mm=0.36,
            tool=1,
            polygon=[[left - 0.1, 1.9], [right + 0.1, 1.9], [right + 0.1, 11.7], [left - 0.1, 11.7]],
        )
    )
for layer, z in enumerate((0.2, 0.32, 0.48)):
    lines.extend(["; CHANGE_LAYER", f"; Z_HEIGHT: {z}", "; FEATURE: Top surface"])
    for i, (left, right) in enumerate(((2, 16), (21, 35), (40, 54))):
        lines.append("T1" if i == 0 or (i == 1 and layer > 0) else "T0")
        for row in range(33):
            y = 2 + row * 0.3
            lines.extend([f"G0 X{left} Y{y:.1f}", f"G1 X{right} Y{y:.1f} E1"])
(out / "sample.gcode.txt").write_text("\n".join(lines) + "\n")
(out / "design.json").write_text(json.dumps(dict(regions=regions), indent=2))
