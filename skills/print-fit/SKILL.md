---
name: print-fit
description: Check print-in-place hinges, sliders and articulated models for fused gaps and blocked travel. Review mating parts, insertion clearance, magnet or nut pockets and press-fit samples.
---

# Verify mechanical intent

For rails, retainers and any handed part, [verify direction against the original mate](../print-fit/HANDEDNESS.md). Preserve the fixed frame, use rotations and translations only and check every feature against the final Studio slice with `--mate` and `--handed-spec`. Hold before requesting a go if you cannot prove the intended side.

For an existing project, use `printmax memory --hardware LABEL` to recover the owner's measured dimensions or `printmax memory --case NAME` for prior results. Verify a matching setup before reusing either.

Run `printmax test-plan "magnetic grip cap"` with the real case name and any extra `--feature` flags. Test insertion, play, release, grip and slow and quick pulls separately when relevant. For a load-bearing part include `--feature load` and record the load, duration and sag. Preserve [the owner's criteria and measurements](../print-send/LEARNING.md#keep-design-decisions-across-revisions). A clear path in a mesh alone cannot establish retention or safe working load.

When testing one feature, [cut a true-scale coupon from the real model](../print-edit/DESIGN_CHECKS.md#test-a-real-connector). Check support removal and retain the root and surrounding walls. Explain how a crop could change stiffness or retention.

Run the shared `printmax` CLI from the checkout or `python3 ../print-send/scripts/printmax.py` from this folder. Record dimensions in mm, including whether a clearance is per side or on diameter. Identify intentional contacts, texture exclusions and the exact mating revisions.

## Print in place

On a joint hold, [try corrections on private copies](../print-fit/PRINT_IN_PLACE.md#try-corrections-on-private-copies) with `printmax in-place --correct` for a trusted aligned Studio project and matching slice. Show the comparison and first blocked layer. Keep the hold if a trial fails or access is uncertain. Review a qualifying copy in Studio and repeat full preflight before requesting approval.


When parts must move straight off the bed, [check both the saved assembly and its sliced paths](PRINT_IN_PLACE.md). Preserve shell positions. Identify the moving shell, axis, pivot, intended range and minimum gap. Use `printmax in-place` and carry the same `--in-place-spec` into preflight. Show the tightest spot and the first failing layer. Stop on missing evidence, an unsupported roof or possible trapped material. Test one cooled print for free travel, play and retention.

## Insertion

Provide closed meshes in a common seated coordinate system. Use +Z as the withdrawal direction. In a joint spec beside the files, give the rotation pivot in world mm. Choose travel long enough to begin fully outside. The default orientations are 0 and 180 degrees. Use only intended angles.

```json
{"fixed":"socket.stl","moving":"plug.stl","pivot":[0,0,0],"angles":[0,180],
 "travel_mm":12,"steps":48,"min_gap_mm":0.15,
 "interfaces":[{"plug_z":[0,5.8],"socket_z":[0,5.95],"minimum_mm":5.5}]}
```

Run `printmax joint joint.json --out fit-review`. Inspect the seated GLBs. Report the smallest capped surface gap, positive overlap and failing angle and sample. The optional engagement interval uses supplied datums. An intentional seating stop can make the whole-part minimum zero. Isolate running surfaces for a clearance claim. A rigid interference result cannot predict press-fit force or snap deflection. Check the spaces between samples and the actual printed fit independently.

## Embedded hardware

Use `printmax pockets sliced.3mf --plate 1 --spec pockets.json` with an array of records like this one. Coordinates are on the final slicer bed. Floor is the top of the solid base and roof is the highest intended open Z. Probe centre and edges inside each pocket.

```json
[{"name":"cap","method":"enclosed","xy":[[120,95],[122,95]],"floor":1,"roof":3.2,"pause_layer":15}]
```

For `press-fit` or `snap-fit` omit the pause. For enclosed hardware inspect that the insert can seat fully before the pause, the next pass clears it, and the first cover paths come after it. Verify each pocket separately. Check polarity at every permitted orientation. Confirm the actual pause in Preview. Never issue a printer command.

Use `printmax fit` on the final toolpaths for section probes. Match coupon walls, ribs, layer direction, material and texture to production. Record cooled insertion, sideways play, slow and fast pull, release, wear and retention separately. Camera evidence cannot confirm these.

Use positive floor and roof heights matching sliced layer tops. A probe needs material at the floor. Open through-holes need a separate bore check. Specify the last open layer for each embedded pause. For cooled tests use separate `printmax review` checks for `play`, `slow-pull` and `fast-pull`.

Supply `hardware_mm` for the insert height to flag insufficient nominal depth. Add `--require-smooth` to pockets for an all-smooth project. This conservative check holds if fuzzy skin is enabled globally or by an object override, or override data is unavailable. For a mixed finish inspect painted zones and sliced walls manually.
