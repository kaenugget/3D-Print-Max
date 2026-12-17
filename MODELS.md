# Find a part to learn from

Start with what you want the part to do. Each of these **21 kits** gives you and your assistant a model to inspect, a small experiment to try and something to look for after printing.

[Clips and moving parts](#clips-and-moving-parts) · [Holes and fasteners](#holes-and-fasteners) · [Colour and finish](#colour-and-finish) · [Filament and supports](#filament-and-supports)

## Clips and moving parts

| What you want | What to try |
| --- | --- |
| A lid that clicks shut | Try the [snap latch](examples/workshop/snap) with each of the three catches. Does the arm spring back after several uses? |
| A cover that slides on | Slide each [dovetail piece](examples/workshop/slide) along the rail from the end. Start at 0.35 mm, then try 0.25 and 0.15 mm. Look for wobble and sticking. |
| A door that swings | Assemble the [pin hinge](examples/workshop/hinge). Check that the pin goes through both sides and the hinge turns. The sample pin can slide out. Plan how yours will stay in. |
| A cable that lifts out easily | Try a loose cable in the 4, 6 and 8 mm [J hooks](examples/workshop/hooks). The hooks have no load rating. |
| A part that bends and returns | Change the number of outer walls on the [flex strip](examples/workshop/flex/flex.stl) and compare how each strip springs back. |

### Try the latch with your assistant

> I want this lid to click shut and open every day. Find a similar part in the library. Show me what bends, what holds it shut and what we should test before printing the whole lid.

Open the [arm](examples/workshop/snap/arm.stl) and the three catches in your slicer. Arrange them separately, flat and in order. The catches leave [0.15 mm](examples/workshop/snap/catch-1.stl), [0.25 mm](examples/workshop/snap/catch-2.stl) and [0.35 mm](examples/workshop/snap/catch-3.stl) of space. These are trial dimensions.

After cooling, hold the fixed end of the arm and try the free end in each catch. Look for cracks, white stress marks or a bend that stays after release. When adapting the latch, repeat the test with the actual arm length, attachment wall and print direction. [See the kit dimensions](examples/workshop/snap/report.json).

## Holes and fasteners

| What you want | What to try |
| --- | --- |
| A magnet or pin that stays put | Measure the hardware. Compare [four pocket sizes](examples/workshop/fit) around 6 mm or [generate your own sizes](skills/print-guide/PLANNING.md#test-a-vertical-round-seat). |
| A printed screw and nut | Try the [same screw in each nut](examples/workshop/thread) for three turns. Feel for binding and play. These are custom printed threads. |
| A metal insert in plastic | Compare the [insert pocket](examples/workshop/insert) diameter, depth and surrounding wall with the insert maker's drawing. |
| A screw through a wall | Use the [screw clearance sample](examples/workshop/screw) to check room for the head, nut and screwdriver as well as the shaft. |
| Two halves that line up | Print both halves of the [dowel joint](examples/workshop/split) and two dowels. Try the joint without glue and check whether both edges line up. |

## Colour and finish

| What you want | What to try |
| --- | --- |
| A logo that hides the colour underneath | Use the [two-colour swatch](examples/workshop/verified-colour) to compare 0.24, 0.36 and 0.48 mm of artwork with your actual filament colours and backing. |
| Light passing through a part | Compare the 0.2 to 1.0 mm sections of the [translucency swatch](examples/workshop/swatch/swatch.stl) in the intended light. |
| A smooth top | Look for gaps and ridges in the [flat tile](examples/workshop/flow-tile/flow-tile.stl) before trying ironing. |
| A polished top with a clean edge | Compare the flat surface and the raised rim of the [stepped tile](examples/workshop/ironing/ironing.stl) with ironing on and off. |
| More grip | Feel the difference between smooth and fuzzy walls on the [texture panel](examples/workshop/texture/texture.stl). Keep texture away from sliding surfaces. |
| A less visible seam | Inspect the [corner wall](examples/workshop/corner/corner.stl) at the bend and along the line where each layer starts and ends. |

## Filament and supports

| What you want | What to try |
| --- | --- |
| A first layer that holds | Try a [0.20 mm first layer](examples/workshop/first-layer/first-layer.stl) and inspect how the lines meet. |
| Fewer wisps between parts | Check for moisture, then compare strands between the [travel posts](examples/workshop/stringing/stringing.stl). |
| A gap the printer can span | Inspect the underside of the [bridge ladder](examples/workshop/bridge/bridge.stl) at 5, 10, 15 and 20 mm without supports. |
| A slope that prints cleanly | Compare the faces of the [slope ladder](examples/workshop/overhang/overhang.stl) at 30°, 45°, 55° and 65° from vertical. |
| Supports that peel off | Vary the [gap](#support-release-experiment) below the [support ledge](examples/workshop/support). Compare removal effort, scarring and the underside. |

## Open the kits locally

From a checkout or unzipped release, run `python3 printmax library` to list all kits. For one kit, `python3 printmax library snap` verifies the files and shows their paths and test instructions. Use `py -3` in place of `python3` on Windows.

![Blender render of the ledge and slide above the hooks and snap catches](examples/workshop/samples.png)

*Top row, support ledge and sliding joint. Bottom row, hooks and snap latch. The colours in this render help distinguish separate pieces.*

All dimensions are in millimetres. Arrange mechanical parts separately before slicing because some files share assembly coordinates. Keep the two-colour swatch aligned as one object with two parts. Slice with your actual printer, plate and spools. Physical fit and strength depend on the finished part.

[Filament onboarding](skills/print-guide/ONBOARDING.md) prepares the relevant subset. [Thirty offline reference slices](examples/workshop/filament-slices.json) cover the ten filament samples on an A1 with a 0.4 mm nozzle and Generic PLA, PETG and TPU. They verify slicing only. Run `python3 -B scripts/filament_trials.py` on a Mac with Bambu Studio installed to repeat the checks.

## Rebuild from source

```sh
./printmax sample support --out ledge
./printmax sample slide --out dovetail
./printmax sample hooks --out hooks
./printmax calibrate snap --clearances .15,.25,.35 --out catches
./printmax calibrate fit --diameter 6 --depth 2 --floor 1 --out pockets
```

Use new output folders. See the [workshop](skills/print-edit/WORKSHOP.md) for adjustments.

## Support release experiment

A1, 0.4 mm nozzle, 0.20 mm Standard, textured PEI. Bambu Studio CLI produced [nine slices](examples/workshop/support/trials.json). The last interface paths were at 15.80, 15.76 and 15.72 mm below the 16 mm-high underside. That matches the requested 0.20, 0.24 and 0.28 mm gaps. The relationship may differ on other models or with adaptive layers.

These starting points use the same material for the part and its supports.

| Filament | What to try first |
|---|---|
| Generic PLA | Slim tree, 0.20 mm gap. A user reports easy removal on other PLA prints. |
| Generic PETG | Slim tree, 0.20 mm gap. Try the next gap if the underside sticks. |
| Generic TPU | First try an orientation that needs no supports. Strong tree with a 0.24 mm gap is experimental. |

Use 35° threshold, two top interface layers, 0.35 mm XY spacing and build-plate-only supports for this ledge. Check that all necessary supports can reach the bed. Change one variable at a time. A larger gap can trade surface quality for easier removal. See [support guidance](https://help.prusa3d.com/article/support-material_1698).

`./printmax supports pla` shows the actual settings and slice estimates. Reproduce with `python3 -B scripts/support_trials.py` on macOS with Bambu Studio installed. The tool slices in temporary folders and discards G-code. Physical trials of this ledge are pending. [Share a measured outcome](https://github.com/kaenugget/3D-Print-Max/issues/new?template=print-trial.yml).
