# Choose a surface finish

## Before slicing

For a polished or commercial-looking part, first identify the face people see, how it is held and which areas must keep their dimensions. Check the mesh with `printmax surface MODEL.stl`. The read-only report lists feasible principal orientations, bed contact, projected overhangs and the proposed finish. The local command also accepts OBJ and 3MF geometry. Keep an existing 3MF intact and apply any chosen settings in a copy in Studio.

Every `printmax prepare` run includes a cosmetic review. On a mesh it runs before the trial slice, even without `--finish`. On an existing 3MF it looks at overall geometry, which can combine several plates, modifiers or negative parts. Confirm the specific object and plate in Studio. If geometry cannot be assessed, inspect it manually.

Read `cosmetic_review` in the packet. The `detail` section samples up to 2,000 near-vertical faces in each direction. It marks solid widths and empty spaces narrower than the selected nozzle diameter with source XYZ pairs. Actual line widths can differ. Bevels can trigger it and narrow details can escape the rays. It cannot identify text, prove continuity or measure colour depth. For a logo, also verify the intended spool and [inspect the sliced artwork](../print-send/PROOF.md). Open a suggested kit with `printmax library NAME`.

For STL or OBJ, pass [the printer and nozzle](PRINTERS.md) and use a new output folder for each trial.

```sh
printmax prepare cover.stl --model P1S --nozzle 0.6 --material pla --finish auto --show-face=+Z --out cover-trial
printmax prepare cover.stl --model P1S --nozzle 0.6 --material pla --finish smooth --show-face=+Z --out cover-control
```

`--show-face` chooses which outward direction of the source model points up. Use +X, -X, +Y, -Y, +Z or -Z with the equals sign. Omit it for the normal layout ranking. Verify strength across layer lines, underside finish, stability and orientation in Preview. A forced face can increase support use.

| Mode | What the trial changes |
|---|---|
| auto | Contour scarf on curved PLA and PETG walls, otherwise aligned. Topmost ironing on a broad, flat PLA top above one layer. Fuzzy skin stays off. |
| smooth | Same seam rules with ironing and texture off. Use as a control. |
| iron | Request topmost ironing on a broad highest plane. Confirm the actual material with a small trial first. |
| textured | Exterior fuzzy skin with 0.20 mm thickness, 0.80 mm spacing and the first layer excluded. Starts with aligned seams and no ironing. |

Other setups retain their factory wall speeds. On the A1 0.4 mm reference, all four request 60 mm/s outer walls for PLA and PETG or 30 mm/s for TPU. These are starting trials. Acceleration, cooling and flow limits affect actual speed. Omit the finish option for a review without these finish adjustments. Use `--seam back` for a hidden rear join or `--seam aligned` to avoid a scarf. Keep scarf and texture trials separate.

The classifier uses projected area and wall directions. A broad top covers at least 45% of its bounding rectangle and 100 mm². Curved walls occupy at least ten substantial direction bins out of 24 and over 20% of total surface area. Small fillets, multiple bodies, lettering and interrupted faces can fool these estimates. Confirm the actual cosmetic area before choosing a finish.

### Details to place by hand

- For a corner or a hidden underside, use Seam Painting in Studio. Mark the hidden edge, keep the visible region clear and inspect the seam markers after slicing.
- On domes or shallow slopes, try Variable Layer Height in Studio. Inspect the fine regions and transitions in Preview. Check `layer_steps` in the final slice for the range of Z increments after the first layer. Varying increments alone cannot identify the method that produced them.
- Keep texture off threads, snap hooks, bearing seats, seals, text and inlays. Use a local modifier or separate part in Studio. The textured trial acts across eligible exterior walls. Do not approve it from the settings alone.

### Verify the result

`prepare` checks the saved project, its first slice and a fresh Studio re-slice. It holds requested ironing without labelled extrusion and scarf without rising outer-wall paths. For fuzzy skin it checks settings only. Inspect texture coverage and the actual seam location visually.

Carry `--finish-report FOLDER/review.json` into `printmax preflight`. This compares finish intent with the final project, overrides and plate. It does not prove the same geometry, spool, part selection or visual quality. Keep the normal artwork and routing checks. A changed finish needs fresh review.

## After printing

Identify the actual polymer, texture and use. Ask whether the part flexes, slides or touches other surfaces. Keep an untreated control. Print a small witness with the same orientation, layer height, material and texture. Include one edge and a mating feature. Photograph it under grazing light before each change.

| Goal | Trial | Stop or revise when |
|---|---|---|
| Smooth a visible seam | Dry-fit, mark high spots and mask adjacent edges. Start with the least aggressive abrasive that cuts the defect. Use a flat backing on planes, light pressure and progressively finer grades. | The surface softens, edges round or the joint changes size. |
| Paint a display piece | Remove dust and residue with a compatible cleaner. Test plastic-compatible primer, paint and optional clear coat on the witness. Use thin coats and the maker's cure schedule. | The finish beads, lifts, stays tacky or obscures detail. |
| Bond a split model | Test a joint with the same bond area, material and orientation. Dry-fit keys and clamps first. Follow the adhesive maker's surface, gap and curing instructions. | A seam twists, adhesive reaches moving parts or the coupon breaks under normal intended handling. |
| Keep texture or flex | Compare an as-printed face with a small finished section. Keep mating lands, bend roots and contact faces masked. Test a representative bend after full cure. | The film cracks, rubs off or stops movement. |
| Preserve a logo or thread | Check the deposited colour depth or thread fit before finishing. Exclude raised strokes, press fits, bosses and threads from sanding or coatings unless the drawing allows it. | An edge exposes the backing or a mate binds. |

Choose tooling, dust capture, ventilation and protective equipment using the equipment instructions and the actual product safety data sheets. Avoid dispersing fine dust in a living space. Check compatibility before wet work or chemical treatment. Do not infer food safety, pressure integrity or structural ratings from a smooth finish. Consult [NIOSH printing guidance](https://www.cdc.gov/niosh/docs/2024-103/) and [Prusa’s overview of model postprocessing](https://blog.prusa3d.com/perfect-your-3d-prints-with-our-new-prusa-academy-postprocessing-course_115707/).

After curing, repeat the original dimensional, motion or appearance test. Record the finish system and failure observations with `printmax trial` when the actual slice is available. Keep stock calibration separate from finishing observations.

## Remember a finish

A pretty render and a printer status of Finished tell you very little about the cooled surface. Ask the owner to inspect a small trial. Record a pass only for what they verified. Only add `--remember` if they want to reuse the setting for this roll.

For example, suppose the owner has already [set up a dry spool](ONBOARDING.md), compared the ramps and chosen the finer result. Use their real observation, spool name and final Studio slice.

```sh
printmax filament record berry-01 contour pass --orientation=+Z --slice ramp.gcode --remember --note "Finer steps on the shoulder after cooling"
printmax prepare dome.stl --material pla --spool berry-01 --show-face=+Z --out dome-trial
```

The second command reviews the shape first. It automatically applies a remembered choice to the **new offline trial** only when relevant. Keep the model's real print orientation. Never turn a load-bearing part just to match a record.

| Passed test | What the next trial can use |
| --- | --- |
| `contour` | On slopes, reuse a measured height listed by a compatible process after the first layer. |
| `linework` | On narrow details, reuse Classic or Arachne. Compare gaps and solids in Preview. |
| `seam` | On curved walls, reuse an aligned, back or contour scarf choice. Scarf trials require rising outer-wall paths. |
| `support` or `support-channel` | Where supports are called for, reuse normal or tree auto, the factory top gap or a tested 0.20, 0.24 or 0.28 mm gap and one to three top interface layers. Supported style and XY spacing choices also carry over. Recheck the actual gap and access. |

Use a single-spool calibration slice with constant model steps after the first layer. The checker separates model layers from intermediate support-only heights. Check that no local overrides affect the test. The printer, nozzle and plate must match the selected factory reference. It checks the named roll's recorded setup, preset, product, colour, printer, slot and orientation. Always confirm the roll actually loaded. A different height can invalidate the other choices. Explicit wall, seam, finish and support options take precedence over conflicting choices.

Check `finish_memory` in `review.json` for selected settings, source slice hashes and skipped choices. The trial checks the saved project and both Studio slices. Transfer only the chosen settings to your actual profile, then verify the final slice. Temperatures, speeds, flow and executable code from the test are never copied. The source model, existing 3MF projects, installed presets and send approvals stay untouched.

Omit `--spool` for a control. Recording another result for the same type of test without `--remember` retires the previous choice. A failed or mixed result or a subsequent native calibration also invalidates related choices. Check the passport again after maintenance or a setup change.
