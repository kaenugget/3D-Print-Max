# One missing flower, one thin flower

[First model](before.3mf) · [Revised model](after.3mf) · [Intended colours](design.json) · [Measured results](measurements.json)

The design calls for **three magenta flowers on a white coaster**. We put two mistakes in the first model. You can spot one by eye. To find the other, look at the layers under the surface.

| Top view | What to look for |
| --- | --- |
| ![Only two flowers are visible on the white coaster](before.png) | **1. What would print.** The top flower uses white filament, so it disappears against the white base. The other two look equally pink. |
| ![The map marks the top flower red and the right flower orange](check.png) | **2. What went wrong.** This is a map of problems. **Red** at the top means missing magenta. **Orange** on the right means too little magenta. **Green** marks samples that meet the target. The left flower has four layers of colour and the right has just one. |
| ![The revised slice shows three magenta flowers](after.png) | **3. What changed.** We switched the top flower to magenta and deepened the right inlay. All three flowers now have four layers of colour at the sample points. The coaster stays flat. |

These images come from Bambu Studio toolpaths measured by `printmax proof`. The check compares the slice with the intended artwork. Without that reference, the blank area at the top could be deliberate. We haven't printed this example.

## What changed

Both downloads are unsliced 80 mm coasters with five named parts and a flat top at 2.60 mm. Each sample point sits inside a petal, away from the white centre. This example calls for at least 0.36 mm of continuous magenta above the white base.

| Flower | Magenta before | Magenta after |
| --- | --- | --- |
| Left | 0.48 mm | 0.48 mm |
| Right | 0.12 mm | 0.48 mm |
| Top | 0 mm | 0.48 mm |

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
