---
name: print-production
description: Compare sliced layouts, complete-set costs, usable spool stock, repeat counts and deadlines for single-printer batches or reprints. Use when deciding how many sets fit or whether a new layout saves material.
---

# Plan a batch

For [mixed plates across chats](../print-send/SHOP.md#one-plate-assembled-from-several-chats), check `printmax shop runs PRINTER` first. Only the sending chat logs the final sliced plate, with one verified --run and repeated --source labels at activation. Other chats reuse the same job ID. Count time, filament and waste once per physical run. Never resend based on a missing record alone.


Run `printmax production batch.json` from the checkout or `python3 ../print-send/scripts/printmax.py production batch.json` from this folder. Read the owner's spool weights with `printmax shop status` where available. Use remaining net grams after any earlier consumption. Keep a reserve for uncertainty.

Treat this schedule as a budget. Before a repeated send, [stage the order](../print-send/LEARNING.md#repeat-a-reviewed-plate) using `--batch-size`, one cooled `--pilot`, a centre and edge review on a representative plate and `--sample` for exact repeats. Price the run using that layout. Subtract any confirmed usable test pieces from remaining demand. Hold an unreviewed layout or changed setup.

Use actual Bambu Studio plate exports relative to the JSON. Supply one row per distinct plate, with spool IDs in sliced filament order including zero entries. Each option must cover exactly the same parts. Within one option each part comes from one plate. Declare only usable yields. For sequential versus simultaneous production, slice both arrangements and independently review gantry clearance and skip grouping.

```json
{"sets":10,"hours":6,"change_minutes":5,"setup_minutes":10,"hourly":1.5,
 "setup_cost":2,"spent":3,"per_set":{"case":1,"clip":2},"good":{"clip":4},
 "spools":{"dark":{"grams":420,"reserve":20,"per_kg":18,"material":"PLA"}},
 "options":{
   "combined":[{"file":"mixed.3mf","plate":1,"spools":["dark"],"output":{"case":2,"clip":4}}],
   "split":[{"file":"cases.3mf","spools":["dark"],"output":{"case":4}},
            {"file":"clips.3mf","spools":["dark"],"output":{"clip":8}}]}}
```

Hours are the remaining window on one available printer. Setup and changes consume wall time. Hourly cost applies to printing time. Use one currency. Put prior scrap and other incurred costs in `spent`, once. Add a spool's optional `colour` as a matching slicer hex value. Recheck physical availability and map unknown spools manually.

Report requested versus achievable complete sets, shortages, whole repeats, leftover pieces and cost per usable set. The achievable count stops at the requested target. Show the fastest and least expensive feasible options separately. Slicer mass includes any waste in its total. Avoid guessing unreported purge or support mass. No inventory or printer state changes. Reconcile failures with [print-recover](../print-recover/SKILL.md) before planning again.

Optional top-level `"pending":{"clip":1}` counts pieces awaiting inspection. The main schedule only credits confirmed good pieces. Compare `if_pending_succeeds` before committing to a replacement run. Review `unverified_spool_fields` before using any estimate. Spool names alone cannot confirm material or colour. The per-tool feature breakdown counts labelled positive moving extrusion in mm after layer markers. It excludes stationary loads and startup. Use the sliced total grams for pricing.

See [print-inventory](../print-inventory/SKILL.md) for tracked rolls. Use top-level "inventory": true with physical roll IDs as keys in spools to replace quoted stock from the ledger. Batch plans conservatively include declared startup per used roll per run. Recheck learned overhead at preview.
