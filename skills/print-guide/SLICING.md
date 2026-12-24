# Choose a slicer trial

Pick the feature most likely to fail. Print a small representative section first. Keep the mating geometry, orientation, surrounding walls and material intact. If that changes stiffness, heat buildup or warping, use a full first article.

```sh
printmax settings
printmax settings --material tpu
printmax settings logo --material pla
printmax settings snap --material petg --model A1 --nozzle 0.4
printmax settings grip --material tpu --model A1 --nozzle 0.4
```

Use [printer and nozzle selection](PRINTERS.md) for other setups. Run `printmax printers` first.

Without a model the command returns a proposed experiment for a 0.4 mm nozzle. Adding a model and nozzle looks up compatible factory entries through local Bambu Studio inheritance. Missing or ambiguous profiles return `unresolved`. The process and material are looked up separately. Confirm the combination in Studio. For example, a fast process can still be limited by filament flow. No settings are applied. For owner-specific jobs follow [preflight](../print-send/PREFLIGHT.md) first. Read the actual spool label, first-layer and later targets, and plate selection. Keep owner preferences private.

## Which material first?

For an open A1, [Bambu lists PLA, PETG, TPU and PVA as ideal](https://cdn1.bambulab.com/documentation/quick-start-b5f1a684f77/A1%20Combo%20Quick%20Start_V0%28EN%29.pdf#page=30). Start with PLA for shape, decorative work and inexpensive iterations. Try PETG for tougher clips or holders. Choose TPU for flex or cushioning. PVA is a specialist soluble support. On this machine defer ABS, ASA, PC, PA, PET and fibre-reinforced blends. For other printers, verify the enclosure, nozzle, feeder, plate and material requirements with the maker. Consult the [Bambu filament guide](https://cdn1.bambulab.com/filament/filament-guide/250123/filament-guide-en.pdf) and exact spool instructions for drying.

### Example factory readings

These are reference values from local Bambu Studio 02.08.02.61 for an A1 with 0.4 mm nozzle and textured PEI. The installed [Bambu profiles](https://github.com/bambulab/BambuStudio/tree/master/resources/profiles/BBL) can change. Use the matching product. Flow is a ceiling in mm³/s, independent of the travel speed in mm/s.

| Material argument | Factory entry | First / later nozzle °C | Textured PEI °C | Max flow |
|---|---|---:|---:|---:|
| pla | Generic PLA | 220 / 220 | 65 | 12 |
| pla-basic | Bambu PLA Basic | 220 / 220 | 65 | 21 |
| pla-matte | Bambu PLA Matte | 220 / 220 | 65 | 22 |
| pla-silk | Bambu PLA Silk+ | 230 / 230 | 65 | 12 |
| petg | Generic PETG | 255 / 255 | 80 | 8 |
| petg-hf | Bambu PETG HF | 230 / 240 | 70 | 18 |
| tpu | Generic TPU | 240 / 240 | 45 | 3.2 |
| tpu-hf | Bambu TPU 95A HF | 230 / 230 | 45 | 12 |
| tpu-ams | Bambu TPU for AMS | 230 / 230 | 35 | 18 |

Check [PETG release precautions](https://help.prusa3d.com/article/petg_2059) against your specific plate. For [flexibles](https://help.prusa3d.com/article/flexible-materials_2057), keep the feed path simple. Use an external spool for ordinary soft TPU and TPU 95A HF. Check both feeder and exact product before considering a specialised AMS grade. Match flex by testing the final shape. Older creator presets are individual experiments.

## Which process first?

These are Print Max trial suggestions. Values below are examples with a 0.4 mm nozzle. Confirm the actual layers and extrusions in Preview. A matching preset name alone cannot verify the result.

| Goal names | Starting process | First thing to test |
|---|---|---|
| everyday, draft | 0.20 Standard or 0.24 Draft | Confirm size cheaply. Repeat functional tests at final resolution. |
| detail, threads | 0.12 Fine | Inspect thin strokes and short full-diameter thread pairs. |
| logo, flat-top | 0.16 Optimal | Compare opacity samples first. Try ironing on a separate tile. |
| bracket | 0.20 Strength | Compare the A1 profile’s six walls and 25% infill with Standard’s two walls and 15%. Inspect orientation and stress concentrations. |
| snap, magnet, joint | 0.16 Optimal | Compare three measured clearances. Check for fused paths and test after cooling. |
| grip, bumper | 0.20 Standard | Vary wall count or infill independently. Measure recovery and grip. |
| wide, bridge, supports | 0.20 Standard | Inspect brim contact, unsupported spans and support removal access. |
| texture, vase, batch | 0.20 Standard | Protect mating surfaces, verify spiral continuity or compare waste per usable part. |

[Perimeters and solid thickness](https://help.prusa3d.com/article/layers-and-perimeters_1748) matter when changing layer height. Inspect the actual top thickness, including adaptive layers. Top shell count alone cannot tell you how many layers use the artwork colour. Test light over dark with a [colour coupon](../print-edit/WORKSHOP.md) and [sliced coverage](../print-send/SHOP.md). [Ironing](https://help.prusa3d.com/article/ironing_177488) only acts on eligible flat regions. Try reorientation before adding [supports](https://help.prusa3d.com/article/support-material_1698).

## Ask an agent to help

> Check this clip against the measured mating part. Preserve the mounting holes and flex length. Propose three catch clearances. Show the sliced paths, time and grams for each, then wait for my choice.

> Compare this white logo on a black base with my prior opacity tests. Show me the thinnest artwork in Preview and make a swatch using the same colour order.

Keep one variable different between samples. Record the cooled result with [review](../print-send/LEARNING.md), including failures. Keep checks of physical performance separate from slicer estimates.

## Hide a visible seam

For a cylinder or sleeve with no hidden edge, compare an aligned seam with a contour scarf. Keep the spool, orientation, speed and layer height fixed. For a box, rotate the presentation face toward the front and try a rear seam or paint the seam into an inconspicuous corner. Keep joins away from text, sealing faces and sliding fits.

```sh
./printmax settings seam --material pla
./printmax prepare sleeve.stl --material pla --upright --seam aligned --out baseline
./printmax prepare sleeve.stl --material pla --upright --seam scarf --out scarf
```

Omit `--seam` to leave profile behaviour alone. Explicit `aligned` and `back` trials disable scarf. The `scarf` trial requests aligned placement with Studio's Contour option and overrides the filament scarf type. It leaves conditional placement and inner-wall options to Studio. See [Bambu Studio's setting definitions](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/PrintConfig.cpp).

For a supplied project, pass the same `--seam` with `--final` or at preflight to check the policy. A scarf trial requires rising outer-wall paths. The scanner looks for three successive positive extrusion moves with increasing absolute Z in an Outer wall feature. Other rising paths can look similar. A positive result anywhere on the plate cannot prove placement on a particular part. Inspect the join in Preview. Compare the cooled samples under side light for a raised ridge, pit or wider glossy patch. Check dimensions again before using it on mating parts.
