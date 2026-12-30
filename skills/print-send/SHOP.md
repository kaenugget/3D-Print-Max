# Local shop records

Run `printmax` or `python3 scripts/printmax.py` from this skill. The shop uses the owner's existing print log directory, normally `~/.3d-print-max`. Use `PRINTMAX_HOME` for isolated work. The examples below use fictional IDs. Keep real records in one currency.

## Before a run

```sh
printmax shop status
printmax shop printer desk --model "Bambu Lab A1" --bed 256 256 256 --nozzle .4 --interval 100 --since 12 --hourly 1.25
printmax shop spool spool03 --material PLA --colour '#000000' --grams 430 --per-kg 22
printmax estimate studio.gcode.3mf --plate 1
printmax shop quote studio.gcode.3mf --plate 1 --spools spool03 --runs 4 --size 160 130 18 --extra-cost 3.50
```

Check the existing list before registering a machine or spool. Use the **actual** printing hours since maintenance and a service interval from the owner or machine instructions. The example interval is arbitrary. Net grams exclude the empty spool. Use the same colour representation as the slicer when known.

Supply spool IDs in the exact order of the per-filament weight entries, including repeated IDs if applicable. Confirm colour and material in the slicer. Use the occupied XYZ envelope of the whole plate including support, brim and tower. A quote compares stock, dimensions, model identifier, nozzle and hours to service. It includes material, hourly machine cost and any one-time extra charge. Allow separately for setup, labour, retries, taxes and finishing. Unknown or mismatched profiles require review. Re-slice for each machine. Check its actual availability, machine-specific keep-outs and loading separately.

## After a run

```sh
printmax shop log unique-job-id --printer desk --hours 1.25 --result mixed --used spool03=17.8
printmax shop weigh spool03 --grams 410
printmax shop service desk --note "Completed scheduled service per machine instructions"
```

Only log actual consumption once under a stable job ID. Include failed runs. Repeat `--used` for different spools. Quoting, sending and camera checks have no stock effect. Reconcile with `weigh` after recording actual use. Only record completed maintenance. This resets that machine's printing-hour counter. These records do not modify calibration advice or control an actual machine.

## Other slicers

```sh
printmax estimate part.gcode
printmax estimate cura.gcode --diameter 1.75 --density 1.24
```

Read-only adapters accept recognised text G-code with extrusion commands. Bambu Studio imports also use the existing plate checker. [PrusaSlicer](https://github.com/prusa3d/PrusaSlicer/blob/version_2.9.2/src/libslic3r/GCode.cpp) and [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer/blob/main/src/libslic3r/GCode.cpp) require per-filament gram fields and a supported time estimate. [Cura](https://github.com/Ultimaker/CuraEngine/blob/main/src/gcode/GCodeExport.cpp) needs time and filament use in metres or cubic millimetres. Supply the spool's density in g/cm³ and diameter in mm for metres. Volumetric data only needs density. Use one shared density and diameter only for matching materials. Missing, binary or ambiguous input needs another export. Estimates come from metadata. No external G-code validation, profile translation, monitoring or device control is implied.

## Check surface artwork

```sh
printmax coverage studio.gcode.3mf --plate 1 --top 1.76 --filament 2 --xy 108 128 --xy 128 128 --xy 148 128 --min-mm .24
```

Replace the example coordinates with actual bed XY and the top layer Z at those locations. Project filament numbers start at 1. The checker walks down contiguous deposited layers using the nominal bead widths in annotated Bambu Studio toolpaths. An unknown layer below the verified depth can still leave the target met. Missing, ambiguous or mixed material at the surface needs review. Recheck placement after every slice. Compare centres and narrow strokes. Pigment opacity, actual bead spread, flush contamination and regions between samples still require inspection.


## Planning a batch

The `allocation` in `shop quote` distributes identical plates across matching machines. It checks model, nozzle, occupied span, spool evidence and service capacity. It assumes simultaneous starts, equal plate duration and enough independently accessible filament. Handling time, individual spool availability and reprints need separate review. Approve one first article before deciding the batch size. No queue or printer is changed.

## Print hours and filter changes

Use the actual printer name. Ask when the filter was fitted and how much use it already has. Start a meter between jobs only when the owner wants it. The example assumes a new set.

```sh
printmax shop hours desk
printmax shop hours desk --meter mintion --interval 700 --since 0
printmax finish JOB_ID stopped --hours 1.5
printmax shop hours desk --job JOB_ID --hours 1.25
printmax shop hours desk --meter mintion --reset
```

These are separate actions. Use finish only for a confirmed outcome. Prefer actual Device printing hours in decimal hours. If omitted, the tracker estimates elapsed time from active confirmation to finish, including pauses and reporting delays. Correct it later with the job ID. Failed and stopped jobs count. Slicer predictions, active jobs and unsent reservations never increase the total. Older closed jobs without times appear as unknown until corrected. A separate shop log counts manually entered runs once. Never log a tracked run again. Unrecorded prints and fan-only operation are invisible.

A new meter excludes already closed runs. Include prior filter use in --since. Reset only the named meter after the actual change. Correcting an earlier job updates the printer total without charging a new filter. General shop service is separate. Preflight compares one plate estimate with the reminder. Report due, due_during_plate or unknown before sending. No background alerts or device control.

[Mintion V1 guidance](https://www.mintion.net/blogs/news/3d-printer-filtration-system-v1-guideline) suggests changing all cores together around three months at eight printing hours daily, depending on material and usage. The example rounds down to 700 hours for planning. Replace earlier if needed. The meter cannot measure filtration effectiveness or air quality.

## One plate assembled from several chats

Use one shared PRINTMAX_HOME on the machine that handles the print. Pick one chat to handle the final plate. Other chats can supply models and look up the result. Never send or close a job separately for each source. A chat, an STL, a preflight and a slice are not physical runs.

1. Before sending or logging, run `printmax shop runs desk`. Compare the actual printer, active/reserved jobs and Device history. If another chat already sent the plate, reuse its job ID. Do not resend. A missing match alone cannot establish that the printer is idle.
2. Slice the combined layout once and check the final plate. Enter each actual item and count in preview with repeated --item NAME=COUNT. Use one reservation, one send and one watch. Use short project labels without chat transcripts, private paths or links.
3. After verifying the physical start, record the Device run ID or a consistent full start timestamp. For example, `printmax active JOB_ID --observed-job "Mixed plate" --device-state printing --run RUN_ID --source drawer --source coaster`. Keep the exact same run identifier across chats. Source labels require --run. Never invent a token. If unavailable, keep a single owner and share the local job ID. Cross-ID deduplication is unverified.
4. Other chats can use `printmax shop runs desk --run RUN_ID` to find the job, labels, state and planned counts. Record finish once, including partial failures. Hours, startup, purge and material belong to the plate. Track accepted pieces separately after inspection. Never enter the same print via shop log or inventory manual. For an outside print only, shop log accepts the same --run and --source flags.
5. A true rerun gets a new ID even if the model and slice are identical. If a duplicate is flagged after a reservation, verify Device before resolving the reservation. Never mark a sent print as unsent.

Matching uses printer and run ID with case and whitespace normalized. Different machines with separate histories, missing IDs, aliases beyond those normalizations and different timestamp representations cannot be reconciled automatically. Keep the canonical record on the sending machine.
