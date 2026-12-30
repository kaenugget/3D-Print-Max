---
name: print-recover
description: Diagnose a partially failed Bambu plate, identify which objects still have layers to print and prepare just the missing replacements. Use for skip-group questions and mixed batches.
---

# Recover a print

Use the shared `printmax` CLI from the checkout, or run `python3 ../print-send/scripts/printmax.py` from this folder. Work on copies. Never skip, pause, send or resume a job.

## Check the plate

Match the active job and plate to the Studio export. Read the current layer from Device. Run `printmax progress job.gcode.3mf --plate 1 --layer 40`. For a repeat check supply `--expect-sha256 HEX` from the first result. The hash covers the plate G-code. Compare the object names against Device again. A changed slice, missing markers or sequential print means the affected ranges are unverified.

Report the object name, instance, other parts in its group, tools and first and last depositing layers. The current layer may be incomplete. Past the last layer, skipping cannot undo damage or remove loose debris. Distinguish a finished toolpath from an owner-confirmed good piece. Never assume the on-screen skip button corresponds to a numeric marker.

## Replace missing pieces

Write an order file beside the source meshes. Use stable part keys for different hands, sizes or finishes. One upright mm STL or OBJ per part. Keep pending counts only for copies expected to finish separately.

```json
{"sets":5,"parts":{
  "clip_L":{"per_set":2,"good":2,"pending":1,"failed_ids":["job1:4"],"spool":"black","file":"left.stl"},
  "clip_R":{"per_set":2,"good":4,"spool":"green","file":"right.stl"}
}}
```

Run `printmax recover order.json --out replacements`. Quantities are a snapshot. Failures explain losses and never add to the deficit a second time. Supply optional per-part `sha256` to reject a changed mesh. Reconcile good and pending with the owner when the count is uncertain.

Use the named 3MF plates from the new folder for independent objects. Combined STLs are fallback geometry. Verify orientation, build area, clips, brims, colour assignment, support and object separation in Studio. These layouts assume simultaneous printing. Slice again. Check the new object list and use [print-production](../print-production/SKILL.md) to revise the schedule. Show the owner what changed.

To bind the order to its original plate, add a top-level `"slice":{"file":"job.3mf","plate":1,"sha256":"…"}` using the digest returned by progress. A stale plate blocks layout. Treat `group_part_count` as the number of named model parts affected together. Check the Device selection against those names and the sliced colours. A multi-part assembly may represent only one usable product.

See [print-inventory](../print-inventory/SKILL.md) for tracked rolls. Reconcile interrupted jobs before budgeting replacements.
