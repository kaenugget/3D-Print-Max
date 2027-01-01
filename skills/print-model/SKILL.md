---
name: print-model
description: Build or revise printable models from measurements or references, compare same-camera silhouettes, protect unrelated parts and organise a current project with prior iterations.
---

# Model and compare

For rails, retainers and any handed part, [verify direction against the original mate](../print-fit/HANDEDNESS.md). Preserve the fixed frame, use rotations and translations only and check every feature against the final Studio slice with `--mate` and `--handed-spec`. Hold before requesting a go if you cannot prove the intended side.

For print-bound models [check for inaccessible supports and compare six orientations](../print-edit/DESIGN_CHECKS.md#compare-six-ways-to-place-one-part). Preserve the owner's intended artwork separately from the design you generate. Use it for [whole-face review](../print-send/PROOF.md) after slicing.

Carry `--generated --intent "GOAL"` and the relevant probes into [preflight](../print-send/PREFLIGHT.md#review-the-saved-design). Reopen the saved copy, compare protected geometry and inspect the actual sliced layers before claiming readiness. Keep missing evidence explicit.

Before presenting a model as ready to try, [check your own work](../print-guide/PLANNING.md#check-the-agents-work). Explain the biggest risk in ordinary language. Reopen the saved model and compare the critical feature with the brief. Keep unknown fit, opacity and printed strength explicit.

Run `printmax` from the checkout or `python3 ../print-send/scripts/printmax.py` from this folder. Begin with the real use, one measured dimension, important views, critical interfaces and surfaces that must stay unchanged. Keep unknown dimensions explicit.

For a measured outline use `printmax trace --help`. Use `printmax assemble --help` for supported parametric hardware and joints. Use editable CAD for dimension-driven components and Blender for shaped surfaces when available. Block out front and side proportions first. Compare three recognisable landmarks before investing in texture or minor details. Keep editable source and export one common-coordinate model in mm for inspection.

## Review a saved version

```sh
printmax revision new.3mf --previous old.3mf --reference front.jpg --source build.py --out review-02
```

For the first version omit `--previous`. Each output folder is new. Treat the selected review folder as the current delivery and keep previous work in its original location. The command preserves the current file, optional previous file under iterations, optional source and hashes. It never executes the source. Keep dependencies with the original. The reference appears in the private front comparison. Exclude that image when sharing without redistribution rights.

Read the part IDs in report.json. Repeat with `--allow PART` per intended edit in a new folder to flag changes outside that list. A single STL is one mesh. Compare only matching coordinate systems and consistent part IDs. Triangle checks include positions and winding. Inspect appearance, paint and assignments independently.

Inspect front, right, top and assembled views. These are approximate flat-shaded projections of the saved poses. For separate print layouts supply a seated assembly too. Compare the reference manually with matching perspective. Identify both improvements and regressions. Keep the last preferred revision when a protected change or visible regression remains. Hand mechanical checks to [print-fit](../print-fit/SKILL.md) and slicing to [print-edit](../print-edit/SKILL.md).

For Studio 3MF files the report compares the saved filament palette and types when available. A changed palette needs review even for an allowed geometry edit. Generic meshes have no Studio palette evidence. Check the tool assigned to each part and painted region in the actual slice.
