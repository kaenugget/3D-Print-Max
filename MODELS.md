# Find a part to learn from

Start with what you want the part to do. Each of these **39 kits** gives you and your assistant a model to inspect, a small experiment to try and something to look for after printing.

The other three folders in [the workshop](examples/workshop/) show [workflows](WORKFLOWS.md) and are separate from the kit count. See [grouped placement](examples/workshop/packed/report.json), [support comparison](examples/workshop/support-comparison/report.json) and [outline tracing](examples/workshop/trace/traced.stl).

[Start here](#where-should-i-start) · [Lettering](#will-the-letters-survive-slicing) · [Layer lines](#which-lines-can-you-see) · [Easy support removal](#support-release-experiment)

[Clips and moving parts](#clips-and-moving-parts) · [Print in place](#print-in-place) · [Gears and locks](#choose-a-mechanism) · [Leaks](#where-is-the-water-getting-out) · [Holes and fasteners](#holes-and-fasteners) · [Colour and finish](#colour-and-finish) · [Filament and supports](#filament-and-supports)

## Where should I start?

Pick the smallest test that could change your decision. Keep the same spool, orientation and nozzle. Check Preview before using filament. Change one thing between attempts and compare the cooled parts.

| What you see | Start here |
| --- | --- |
| A new roll with no known settings | Check the spool profile and condition. Try the [first layer](examples/workshop/first-layer/first-layer.stl). Use the slicer's flow dynamics and flow rate routines if needed, then inspect a [flat tile](examples/workshop/flow-tile/flow-tile.stl). [Calibration guide](skills/print-guide/ONBOARDING.md) |
| A lid binds only near the bed | Measure the [open frame](examples/workshop/dimensions/dimensions.stl) at the bottom and halfway up. Outside dimensions are 30 × 20 mm and the opening is 24 × 14 mm. If only the base spreads, investigate the first layer before resizing the lid. |
| A letter disappears or a narrow gap fills in | Try the [line test](#will-the-letters-survive-slicing) before changing colour depth. |
| A letter stays intact but looks pale | Check the assigned spool, then [compare layers of colour](examples/workshop/verified-colour/colour.3mf) over the actual backing. |
| Supports are hard to remove | Start with the [open ledge](examples/workshop/support/ledge.stl). If you can release them but can't get them out, use the [three-sided recess](examples/workshop/support-channel/support-channel.stl) to test access. |

With the current source, try `python3 printmax plan "hide layer lines and make supports easier to remove"`. Each suggestion names a kit. Run `python3 printmax library contour` to see its files, instructions and example slices.

## Will the letters survive slicing?

[Download the line test](examples/workshop/linework/linework.stl) and slice it flat at 100%. With the clipped corner at bottom left, the lower row has raised L shapes and the upper row has matching grooves. They get wider from left to right. Both rows have 0.60 mm of relief.

![Nominal toolpaths in the raised row. Classic leaves four empty spaces. Arachne prints paths in all nine positions.](examples/workshop/linework/slice-paths.svg)

*Actual paths at Z 1.60 mm, Bambu Studio on a Bambu Lab A1 with a 0.4 mm nozzle and Generic PLA. Empty boxes mean no path on this layer. Labels give the width in the model.*

Classic missed the raised strokes from 0.20 through 0.35 mm at all sampled points. Arachne reached those points, but it widened some strokes. A wider line can close up the middle of an “e”. [How variable line widths work](https://help.prusa3d.com/article/arachne-perimeter-generator_352769).

1. Inspect the lines **and the gaps** at each layer in Preview. Compare Classic and Arachne before redrawing the lettering.
2. After cooling, note the narrowest continuous raised stroke and the narrowest groove that stays open. Keep them as two separate measurements.
3. Try the next wider passing sizes in a small section of your actual design. Check the counters in “a”, “e” or “8”. If nothing passes, enlarge the details or test a smaller nozzle.

The [slice record](examples/workshop/detail-slices.json) checks five points per shape on each of three layers. A sampled pass doesn't establish legibility, accuracy or opacity. Test the colour separately.

## Which lines can you see?

| What you see | What to compare |
| --- | --- |
| Steps across a slope or dome | Use the [ramps and curved top](examples/workshop/contour/contour.stl). Compare 0.20 and 0.12 mm layers if supported. Keep the first layer unchanged. Try [variable layers](https://help.prusa3d.com/article/variable-layer-height-function_1750) just where the steps show. |
| A vertical ridge on a round wall | On the [round sleeve](examples/workshop/seam/seam.stl), move the seam out of sight first. Compare aligned and scarf seams in the same location. Check for a groove as well as a bump. |
| Parallel ridges across a flat top | Check flow on the [plain tile](examples/workshop/flow-tile/flow-tile.stl) before testing [ironing](examples/workshop/ironing/ironing.stl). |
| Even bands on a grip | Compare [plain and textured walls](examples/workshop/texture/texture.stl) under the same light. Mask lettering, threads and sliding surfaces. |

Judge from the intended viewing distance. On the reference PLA ramp, the finer slice took an estimated 20 min 36 s against 16 min 8 s. Keep the faster setting if you can't see a useful difference.

## Clips and moving parts

| What you want | What to try |
| --- | --- |
| A lid that clicks shut | Try the [snap latch](examples/workshop/snap) with each of the three catches. Does the arm spring back after several uses? |
| A cover that slides on | Slide each [dovetail piece](examples/workshop/slide) along the rail from the end. Start at 0.35 mm, then try 0.25 and 0.15 mm. Look for wobble and sticking. |
| A door that swings | Assemble the [pin hinge](examples/workshop/hinge). Check that the pin goes through both sides and the hinge turns. The sample pin can slide out. Plan how yours will stay in. |
| A cover with a quarter-turn catch | Pass the [crossbar through the plate](examples/workshop/turn-button), clear the back and turn it 90°. Check sweep space. It can rotate back freely. |
| A panel that slides over a screw head | Move the [headed peg through the keyhole](examples/workshop/keyhole). Check entry and retention by hand. This sample has no load rating. |
| A cable that clicks into place | Try the [6 mm test rod](examples/workshop/cable-clip) in the wider clip first. Compare the 6.0 and 5.5 mm mouths for release and stress marks. |
| A cable that lifts out easily | Try a loose cable in the 4, 6 and 8 mm [J hooks](examples/workshop/hooks). The hooks have no load rating. |
| A part that bends and returns | Change the number of outer walls on the [flex strip](examples/workshop/flex/flex.stl) and compare how each strip springs back. |

The [saved model tests](tests/mechanism_checks.py) check the keyhole and quarter-turn parts at 152 positions each. They also check the test rod and a 5.5 mm hex nut against the modelled openings. Printed dimensions, flex and holding force still need a physical test.

### Try the latch with your assistant

> I want this lid to click shut and open every day. Find a similar part in the library. Show me what bends, what holds it shut and what we should test before printing the whole lid.

Open the [arm](examples/workshop/snap/arm.stl) and the three catches in your slicer. Arrange them separately, flat and in order. The catches leave [0.15 mm](examples/workshop/snap/catch-1.stl), [0.25 mm](examples/workshop/snap/catch-2.stl) and [0.35 mm](examples/workshop/snap/catch-3.stl) of space. These are trial dimensions.

After cooling, hold the fixed end of the arm and try the free end in each catch. Look for cracks, white stress marks or a bend that stays after release. When adapting the latch, repeat the test with the actual arm length, attachment wall and print direction. [See the kit dimensions](examples/workshop/snap/report.json).

![Sections through four assembled kits showing how the hinge, release button, gears and ratchet engage](examples/workshop/mechanisms.svg)

*Sections through the [actual model files](scripts/mechanism_sections.py). Colours distinguish the pieces. Only the captive hinge and slider print already assembled.*

### Print in place

**Keep both moving pieces in one STL.** Leave them flat as supplied. In Preview, look for an empty line between the parts on the first layer. Check every layer around the moving surfaces for bridges, brims or supports that join them. Let the print cool and stop if it resists.

- [Captive hinge](examples/workshop/in-place-hinge/pivot.stl) · The split collar wraps around a pin with flared ends. Look through the C-shaped gap. Try turning the leaf 15° each way. If the base fused, compare first-layer spread on the [frame](examples/workshop/dimensions/dimensions.stl).
- [Captive slider](examples/workshop/captive-slider/carriage.stl) · Try sliding the carriage 8 mm each way. Check for sag beneath the roof. The designed space above the rail is 0.60 mm. For a separate slider you can sand or replace, use the [dovetail set](examples/workshop/slide) instead.

[Test the saved assembly and sliced layers](skills/print-fit/PRINT_IN_PLACE.md) with the [hinge](skills/print-fit/examples/hinge.json) or [slider](skills/print-fit/examples/slider.json) motion example. Confirm shell IDs and directions after arrangement.

### Choose a mechanism

These kits come in separate files. Arrange them individually and print at 100%. Each folder has a `report.json` with dimensions and assembly instructions. Ask your assistant to get them with `printmax library gears` or use another kit name.

| What you want | What to try |
| --- | --- |
| Press to release a latch | Slide the [spring fork](examples/workshop/button-release) into its open tray until the tooth reaches the window. Push the tooth in to release. Check that you can reach it and that it springs back. |
| Lock a lid with a sliding bolt | Stand the [guide and keeper](examples/workshop/sliding-lock) with their holes upright for printing. Lay them down 4 mm apart for assembly. The fully inserted bolt needs 18 mm of travel to clear the keeper. Allow room for your fingers. |
| Hold a stand at different angles | Stack the [indexed arms](examples/workshop/adjustable-hinge). Fit the centre pin and choose a second hole at 0°, 30°, 60° or 90°. Pull the outer pin before turning. Check play at the tip. |
| Click forward and catch in reverse | Place the [ratchet wheel and spring pawl](examples/workshop/ratchet) on the three pins. Turn gently by hand to feel the ramp and stop. Check for stress marks. |
| Turn one shaft slower than another | Put the [18 and 24 tooth gears](examples/workshop/gears) on the jig. Start with a tooth facing a valley. Four turns of the small wheel should give three turns in the opposite direction. Feel for binding and play. |

The gear pair uses 1.5 mm module, a 20° pressure angle and 31.5 mm between centres. The [generator](skills/print-edit/scripts/workshop/mechanism_samples.py) approximates involute flanks and thins each tooth by 0.22 mm at pitch for this experiment. [Gear dimension reference](https://khkgears.net/new/gear_knowledge/gear_technical_reference/calculation_gear_dimensions.html).

### Where is the water getting out?

Start with the wall, then test the joint. Use room-temperature water over a catch tray on dry tissue away from electronics.

1. Fill the [open vessel](examples/workshop/leak-cup/cup.stl) to 5 mm. Look for damp spots at the base and seam after 5 and 30 minutes. Dry it, change one setting and compare.
2. For a lid joint, use the [flat seat and open well](examples/workshop/gasket). Check both mating faces. Put a soft O-ring with a 24 mm inside diameter and 2 mm cross-section in the groove. Centre the well and hold the flat faces together. Add a few drops inside. Repeat without the ring on fresh tissue.
3. Measure the cooled groove. The trial is 2.70 mm wide and 1.50 mm deep, based on [Trelleborg's axial O-ring table](https://www.trelleborg.com/seals/-/media/tss-media-repository/tss_website/pdf-and-other-literature/catalogs/o_ring_gb_en.pdf#page=60). A 2 mm section in a 1.50 mm space would compress by 25% if the faces fully meet. Check actual contact, tilt and surface texture.

These are unpressurised learning exercises. A dry tissue check gives no waterproof rating. Keep the mechanisms hand-operated and unloaded. Printed fit, flex life, sealing and holding force remain untested.

### What we checked on the nine new kits

The [saved STL checks](tests/mechanism_checks.py) sample 61 positions on each captive joint and 41 gear positions across one tooth pitch. They check the release window, bolt travel, indexed pins, pawl placement, groove depth and fill space. They do not simulate flexing or continuous motion.

[20 Bambu Studio slices](examples/workshop/mechanism-slices.json) cover all files in these nine kits. The in-place samples also have material and gap checks at selected points. Repeat locally with `python3 -B scripts/mechanism_trials.py > my-slices.json` on macOS with Bambu Studio installed. Use a new output file. Inspect your own paths and test the cooled parts.

## Holes and fasteners

| What you want | What to try |
| --- | --- |
| A magnet or pin that stays put | Measure the hardware. Compare [four pocket sizes](examples/workshop/fit) around 6 mm or [generate your own sizes](skills/print-guide/PLANNING.md#test-a-vertical-round-seat). |
| A printed screw and nut | Try the [same screw in each nut](examples/workshop/thread) for three turns. Feel for binding and play. These are custom printed threads. |
| A metal insert in plastic | Compare the [insert pocket](examples/workshop/insert) diameter, depth and surrounding wall with the insert maker's drawing. |
| A nut that stays still as you tighten a screw | Measure the nut across its flats. Try the [hex seats](examples/workshop/nut-trap/nut-trap.stl) from the widest end. They measure 5.6, 5.8 and 6.0 mm from the clipped end. Check depth, rotation and access. |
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

The [38 additional reference slices](examples/workshop/detail-slices.json) cover five calibration kits in Generic PLA, PETG and TPU plus eight individual mechanism files in Generic PLA. Each was sliced alone. Use `python3 -B scripts/detail_trials.py --plot paths.svg > slices.json` with new output names to repeat the experiment. No physical results are assumed.

## Rebuild from source

```sh
./printmax sample linework --out lettering
./printmax sample support-channel --out access
./printmax sample turn-button --out catch
./printmax sample support --out ledge
./printmax sample slide --out dovetail
./printmax sample hooks --out hooks
./printmax calibrate snap --clearances .15,.25,.35 --out catches
./printmax calibrate fit --diameter 6 --depth 2 --floor 1 --out pockets
```

Use new output folders. See the [workshop](skills/print-edit/WORKSHOP.md) for adjustments.

## Support release experiment

First turn the part in Preview. Can you put the broad roof on the bed without spoiling the visible face or the fit? If it still needs supports, choose the [open ledge](examples/workshop/support/ledge.stl) for release or the [recess](examples/workshop/support-channel/support-channel.stl) for access.

Keep the roof up for the support test. Inspect the last interface layer beneath it. Increase the gap one step if the cooled support sticks or scars the part. If the underside droops, try a smaller gap or another orientation. A support inside a pocket needs a way out even after it detaches. [Support settings explained](https://help.prusa3d.com/article/support-material_1698).

**Reference setup** · A1, 0.4 mm nozzle, 0.20 mm Standard, textured PEI. Bambu Studio CLI produced [nine slices](examples/workshop/support/trials.json). The last interface paths were at Z 15.80, 15.76 and 15.72 mm under the ledge at Z 16 mm. For the recess they were at Z 11.80, 11.76 and 11.72 mm under the roof at Z 12 mm. That matches the requested 0.20, 0.24 and 0.28 mm gaps. The relationship may differ on other models or with adaptive layers.

These starting points use the same material for the part and its supports.

| Filament | What to try first |
|---|---|
| Generic PLA | Slim tree, 0.20 mm gap. A user reports easy removal on other PLA prints. |
| Generic PETG | Slim tree, 0.20 mm gap. Try the next gap if the underside sticks. |
| Generic TPU | First try an orientation that needs no supports. Strong tree with a 0.24 mm gap is experimental. |

Use 35° threshold, two top interface layers, 0.35 mm XY spacing and build-plate-only supports for this ledge. Check that all necessary supports can reach the bed. Change one variable at a time. A larger gap can trade surface quality for easier removal.

`./printmax supports pla` shows the actual settings and slice estimates. Reproduce with `python3 -B scripts/support_trials.py` on macOS with Bambu Studio installed. The tool slices in temporary folders and discards G-code. Physical trials of this ledge are pending. [Share a measured outcome](https://github.com/kaenugget/3D-Print-Max/issues/new?template=print-trial.yml).
