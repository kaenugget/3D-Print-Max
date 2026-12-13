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
