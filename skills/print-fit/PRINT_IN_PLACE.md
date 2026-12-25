# Will the joint move after printing?

A hinge needs a gap that survives slicing. A captive slider adds a second challenge. Its roof has to bridge the rail, and supports under that roof can get stuck. Check both the shape and the paths before spending a plate on it.

> “This is a print-in-place slider. It should travel 8 mm each way and stay captive. Check the first layer, both sides and the roof. Show me the tightest spot and anything that could weld it shut.”

## What the assistant does

1. Keep the shells aligned as one assembly. Avoid welding, splitting onto separate plates, dropping a suspended part to the bed or arranging the shells independently. Recheck after scaling or changing orientation.
2. Confirm the moving part, axis, pivot, required travel, gap target and any stops. Read these from the design and known test results where possible. Ask about missing functional requirements. Don't borrow the example gap as a universal allowance.
3. Save the assembly on its own on plate 1. Export the same plate's final by-layer Bambu Studio slice. Use a new output folder for each run.
4. Show the failed location in Preview. Compare the layer below and above. Inspect seams, bridge direction, droop risk and how any temporary material would come out. Re-slice and recheck after every change.
5. Cool one representative print. Stop if fused. Record travel in both directions, play after cycling and whether the joint stays captive. A printer reporting completion can't answer those questions.

## Run it

The workshop uses Python 3.11 and uv. In a checkout, run the following with your own saved files. The first command creates a shell inventory in `inventory/report.json` and deliberately returns a hold until it knows how the joint should move.

```sh
python3 printmax in-place assembly.3mf --out inventory
python3 printmax in-place assembly.3mf --spec joint.json --slice plate.gcode.3mf --out joint-check
```

The inventory numbers shells by the minimum X, Y, Z of their bounding boxes, then the maximum coordinates. Verify the source, location and triangle count. Auto-arrangement can change shell numbers or reverse an axis. A rotation pivot is an offset in mm from the **whole assembly bounding-box centre** in the saved coordinate system. The right-hand rule sets positive rotation. A slide uses an axis direction, normalized by the checker. Both ranges include rest at zero.

If you're using the full preparation workflow, run `printmax prepare assembly.3mf --in-place-spec joint.json --final plate.gcode.3mf --out prepared`. Open the `joint` folder in the packet. For a mesh input, preparation preserves the supplied up axis and withholds automatic support trials. Verify the saved project again after arrangement.

For the [hinge example](examples/hinge.json), in its original orientation, shell 2 swings about Z. For the [slider example](examples/slider.json), shell 2 moves along X. For geometry-only testing from a checkout, try this first. Expect `in-place-slice-required` even if all sampled poses pass.

```sh
python3 printmax in-place examples/workshop/in-place-hinge/pivot.stl --spec skills/print-fit/examples/hinge.json --out swing
```

Copy and adapt a spec after checking your own inventory. For example, this test asks for at least 0.20 mm of surface separation and models 0.05 mm of extra spread per side at the bed. An unmeasured allowance is an assumption. Use a cooled test piece with the same printer, nozzle, layer schedule, filament, texture and orientation before relying on it. Omitting spread means zero added spread.

```json
{
  "bodies": 2,
  "min_gap_mm": 0.2,
  "first_layer_spread_mm": 0.05,
  "joints": [
    {"name": "saddle", "moving": 2, "axis": [1, 0, 0],
     "slide_mm": [-8, 8], "blocked_at": [-10, 10]}
  ]
}
```

For a pivot, replace `slide_mm` with `"swing_deg": [-15, 15], "pivot_from_center_mm": [0, 0, 0]` and set the correct axis and stops. Optional `blocked_at` values are out-of-range probes in the same units. Each must cause positive overlap with another shell. Confirm the reported shell is the intended stop. A blocked pose alone cannot prove retention.

Both example files also test lifting the moving part 1.5 mm from rest. Each optional `capture` probe must encounter the specific shell named by `against` at the given `offset_mm`. Choose a displacement that would penetrate the retaining lip. A probe that jumps beyond the lip can miss it entirely.

## Read the result

- **Exit 0** means the requested digital checks cleared. **Exit 2** with a report means hold. An invalid input or missing dependency leaves the check unassessed. Never use a partial result as approval.
- **Model** lists the closest resting pair and the worst sampled position per joint. Check whether a stop, shaft or neighbouring part is in the way. Add motions for every link that needs checking.
- **Paths** gives nominal gaps in mm. `closest` can span layers. `same_layer` checks side clearance. `stacked` looks for overlapping XY footprints at different levels. `first_layer.after_spread_mm` accounts for both faces. Missing minima mean no matching pair inside the search distance. Values are capped as reported.
- **First events** identify the first conflict of each type. A crossing path may be merged, ambiguous or from a different arrangement. An absent island can mean a fine feature disappeared. Verify those against the saved project.
- **detail.png**, when available, circles a close pair in a top projection. Read both layer numbers. Orange shows auxiliary paths. Overlap in projection can still have vertical clearance.
- **Support or brim near a joint** calls for a removal and movement review. The conservative screen flags paths within the larger of 0.5 mm and the target gap of any shell, including potentially removable outside material. Check scoped blockers, alternate orientations or a redesigned roof. A support warning can disappear while introducing a new joint obstruction.

For sending, add `--intent "print-in-place slider" --in-place-spec joint.json` to the normal [preflight](../print-send/PREFLIGHT.md). The assistant recomputes the result and ties it to the saved project, spec and exact sliced plate. Keep the independent geometry and function review, spool checks, bed check and owner go. After cooling, record the observed result with `printmax review JOB_ID --check travel=pass --check play=unknown --note "Measured 8 mm each way"`. Use the actual outcomes.

## Limits

The checker expects 2–64 separate closed positive solids. Save plain millimetre geometry without modifiers. A one-piece flexible web, synchronized gears, linked kinematics, contact forces and deformation need separate assessment. Each motion moves one shell while the others stay still. The step is at most 1° or 0.25 mm. A collision between samples can still be missed.

The slice check uses the saved 3MF in bed coordinates. It assigns whole extrusion segments to mid-layer sections with 0.025 mm of registration tolerance. It screens for missing islands and large perimeter omissions at roughly one bead width. Round-ended nominal widths, XY arc chords and flat layer intervals approximate the paths. The spread allowance only changes the first-layer risk estimate. Seams, sag, roughness, shrinkage and the real deposited shape need inspection. The checker cannot establish continuous clearance, full mesh identity, physical freedom of motion or print approval.

## Try corrections on private copies

For a held joint in a trusted Bambu Studio project, run one correction cycle before proposing a change. Keep the matching whole assembly on plate 1, its motion spec and its final slice. Set `BAMBU_STUDIO_BIN` to the installed Studio executable if it isn't in the standard macOS location.

```sh
python3 printmax in-place assembly.3mf --spec joint.json --slice plate.gcode.3mf --correct --out joint-trials
```

Alternatively add `--correct` to the private `prepare` command above. Open `compare.html` in the output directory (under `joint/` for preparation). Show the original and the best candidate, or explain why all failed. Orange is projected through the whole part to expose interior support. Projection overlap alone cannot establish contact. Inspect the indicated layers and the saved Studio preview.

- A held assembly with slice evidence gets separate trials for painted blockers, supports off, slower and thicker bridges, and two 90° rotations with supports off. A brim conflict adds a no-brim trial. Check the new footprint before accepting any loss of adhesion area.
- This version edits a single printable mesh containing separate closed shells. Painting requires one separate Studio mesh file without existing support paint. It marks whole downward-facing triangles overlapping the moving shell bounds plus 0.5 mm, which can extend beyond the joint. Rotations move the complete assembly together and transform the motion spec. Use the trial's own `joint.json` and recheck shell IDs. Inspect overrides, first-layer contact, seam placement and visible faces.
- The access check samples up to 12 support segment centres per layer for 500 support layers. It checks four horizontal directions against the model cross-section with 0.5 mm radial allowance. A blocked sample or incomplete coverage holds the joint. A clear approach cannot prove that supports will break free or fit through the exit. Check vertical access, surrounding supports, real tools and the complete extraction path separately.
- A recommendation requires a fresh slice with verified trial settings, matching key profile fields, no joint or foundation holds and no support layers. Original orientation takes priority, then shorter estimated time. No trial can clear the original hold. Exit 2 is expected even when a candidate qualifies for review. Inspect the project's copy in Studio, export it again, run full preflight with the matching spec and obtain fresh approval. Never send a trial file directly.
- When no trial qualifies, use the first failure and the suggested geometry change to plan a new copy. Preserve the moving surfaces, end stops and any fit constraints. Repeat the checks on the changed model.
