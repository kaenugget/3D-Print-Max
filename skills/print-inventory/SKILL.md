---
name: print-inventory
description: Track physical filament rolls across AMS slots and external feeds, estimate runout before sending, reconcile startup waste and partial prints, and report monthly material usage and cost, and track printer hours and filter replacements.
---

# Will this roll finish?

For [mixed plates across chats](../print-send/SHOP.md#one-plate-assembled-from-several-chats), check `printmax shop runs PRINTER` first. Only the sending chat logs the final sliced plate, with one verified --run and repeated --source labels at activation. Other chats reuse the same job ID. Count time, filament and waste once per physical run. Never resend based on a missing record alone.


For runtime or maintenance questions use [print hours](../print-send/SHOP.md#print-hours-and-filter-changes). Run `printmax shop hours PRINTER`. Distinguish elapsed estimates, unknown jobs and reported hours. Ask when the filter was fitted before starting its counter. Never reset on a reminder alone.

Use the same local Print Max home as print-send. Run `printmax inventory status` first. From this folder substitute `python3 ../print-send/scripts/printmax.py` for printmax. Never infer a balance from a slot, roll colour or nominal capacity of a used spool.

## Start once per physical roll

Use a different ID for every refill. Ask for net grams and price per kilogram in one currency. For a partial roll subtract the actual empty spool weight including reusable hardware. Do not assume a universal tare.

```sh
printmax shop spool black-01 --material PLA --colour '#000000' --grams 1000 --per-kg 19
printmax inventory load nugget A1 black-01 --reserve 20 --startup 0
printmax inventory weigh black-01 --gross 532 --tare 190
```

Weigh only when the readings are available. Tare is saved per roll. Use one name per physical printer and the slot labels from --map. Printer names ignore case and repeated or surrounding whitespace. If multiple stored spellings match, hold the send. Check registration, slots and job history with the owner before resolving duplicates. Never bypass the hold with a new alias. Slot labels ignore surrounding spaces and case. If the ledger reports a duplicate assignment, invalid quantity or missing allowance, keep a backup and verify the physical rolls before restoring a known good record. Never reset stock to bypass a hold. Repeat load after moving a roll. It clears its previous slot. Moving a roll keeps its reserve and startup allowance. Override either explicitly when changing setups. Loading enables checks on that printer, including external feeds. Register every depositing roll. Confirm the live slots before sending. Other printers remain untracked.

## Before and after a job

Pass --inventory-flow on, off, auto (default) or none at preflight to match the expected calibration choice. Preview checks the actual selected option. Show the final Studio preflight and preview. Report each slot, confidence, current net, sliced grams, extra allowance, expected remainder and margin after reserve. Hold shortages and unknowns. Backup candidates match labels and weight only. Verify presets, material compatibility and actual backup selection in Studio. Never assume automatic rollover.

The 20 g reserve is a configurable planning buffer. It is never consumed. Startup is an additional owner estimate in grams for the first depositing tool, default zero. Do not add purge, tower, brim or supports already included in the slice. Preview records labelled extrusion and positive startup E in mm as diagnostic evidence only. Retractions, conditional routines and printer-side flow tests mean those lengths cannot establish actual waste. No RFID or printer feed is read.

Use print-send finish once per tracked job. Finished and ok deduct estimates. Failed and stopped block reuse until reconciled. If known, supply `finish JOB_ID failed --through-layer 12` for the last fully completed layer. It estimates each roll using the fraction of its positive XY extrusion completed, including a full startup allowance. Without progress, consumption remains unknown. Use `inventory detail JOB_ID` to inspect the saved estimate and full planned path evidence. Never log a tracked job again via shop log. For a measured before-minus-after difference including all waste use `printmax inventory measure JOB_ID black-01 23.4` once per roll immediately after finish, before weighing or another job. This replaces the charge. For a new scale baseline use weigh instead. After three completed single-roll measurements the same roll, printer, nozzle, material, colour and flow option use the larger of startup and the last ten samples' nonnegative median excess. It estimates total discrepancy, not the cause. Review after changing presets.

For manual extrusion or untracked prints use `printmax inventory manual unique-event-id black-01 2.5`. Reweigh after uncertain use or a mid-print roll swap. Report `printmax inventory usage --month 2026-12` with unknowns, estimated grams, cost and interrupted usage separate. Failed-print consumption may include salvageable parts. Do not report unknown waste as zero. Weigh corrections change stock only.
