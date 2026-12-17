# Two ways to lose a flower

[First model](before.3mf) · [Revised model](after.3mf) · [Intended colours](design.json) · [Measured results](measurements.json)

This example puts two deliberate mistakes on one 80 mm coaster. The files are unsliced 3MF models with five named parts. Both keep the top flat at 2.60 mm.

| Before | Check | After |
| :---: | :---: | :---: |
| ![The top flower blends into the white base](before.png) | ![Red marks the absent top flower. Orange marks the thin right flower.](check.png) | ![All three flowers use magenta](after.png) |

The images show toolpaths from Bambu Studio as measured by `printmax proof`. No physical coaster was printed for this example. The check uses the intended artwork as a reference. Without that reference, the blank area at the top could be deliberate.

## What changed

Each point sits inside a petal, away from the white centre. This example calls for at least 0.36 mm of continuous magenta above the white base.

| Flower | Bed X, Y in mm | First slice | Edit | Revised slice |
| --- | --- | --- | --- | --- |
| Left | 115, 125 | 0.48 mm | Kept as a control | 0.48 mm |
| Right | 142, 129 | 0.12 mm | Replaced 0.36 mm of backing with magenta | 0.48 mm |
| Top | 124, 152 | 0 mm | Assigned the existing inlay to filament 2 | 0.48 mm |

The three revised points meet the target. **The full scan still needs review.** It flags thin areas and colour mismatches around the outlines, mixed paths and segments it couldn't assess. The right flower went from 30,619 thin grid cells to 347. A grid cell is a sample of the nominal toolpath, so inspect the individual layers in Preview before drawing conclusions about those edges.

## Repeat the check

1. Open each 3MF separately as one object with five aligned parts. Place the centre at X 128, Y 128 mm and keep the artwork facing up in its original rotation. Auto-arrange can rotate the coaster and move the sample points.
2. Set project filament 1 to white `#FFFFFF` and 2 to magenta `#CE1375`. Use white for the base and magenta for the rim and blossoms, except for the **top blossom in the first model**, which uses white. Verify the assignments after importing. A1 and A2 in the design file are example slots.
3. Slice each model and export the sliced plates as `before.gcode.3mf` and `after.gcode.3mf` in the repository root. The original comparison used Bambu Studio 02.08.02.61, an A1 with a 0.4 mm nozzle, Generic PLA, 0.20 mm first layer, 0.12 mm subsequent layers and 35% cubic infill. The offline test had arc fitting and the prime tower off. Use your own machine and purge settings for any physical trial.
4. Run the following from the repository root with Python 3.11 or later. Replace `before.gcode.3mf` with `after.gcode.3mf` for the second check. Each `--artwork` group gives X, Y, top Z, project filament number and minimum thickness in millimetres.

```sh
python3 printmax plan "Three magenta blossoms on a white coaster" --slice before.gcode.3mf --artwork 115 125 2.60 2 0.36 --artwork 142 129 2.60 2 0.36 --artwork 124 152 2.60 2 0.36
```

The first check returned exit code 2 and the second returned 0. Those results cover three points. To compare the entire face at 0.1 mm spacing, use the same reference model for both slices. The [workshop](../INSTALL.md#first-run) uses uv and may download dependencies.

```sh
python3 printmax proof before.gcode.3mf --reference docs/blossoms/after.3mf --design docs/blossoms/design.json --out before-check
python3 printmax proof after.gcode.3mf --reference docs/blossoms/after.3mf --design docs/blossoms/design.json --out after-check
```

Both full scans returned 2. Compare `surface.png`, `checks.png` and `report.json` in each output folder. The [saved measurements](measurements.json) include file hashes, the probe readings and the full set of review flags from our local G-code exports. Different versions and profiles can change the paths.

## Pick a thickness for your spool

Try the [two-colour swatch](../../examples/workshop/verified-colour/colour.3mf) using the same spools and backing. After cooling, compare 0.24, 0.36 and 0.48 mm under the intended light. [Save the thinnest patch that works](../../skills/print-send/LEARNING.md) for that combination. The checker can count layers. Only the physical sample tells you how opaque they look.

[Check your own design](../../skills/print-send/PROOF.md) · [Back to 3D Print Max](../../README.md)
