# Slicing and job receipts

Use `printmax` from the repository or `python3 <print-send>/scripts/printmax.py`. The scripts use Python 3.11+ on macOS. Whole-face proofs also use the uv workshop dependencies. The CLI reads files and records observations locally. It cannot send, change a project, grant consent, read Studio's live status or check a physical bed. The operator or agent verifies those in Studio.

## Reading the receipt

Report `studio_estimate` first for the actual GUI plate. Keep CLI estimates and the discrepancy list alongside it. A missing or invalid Studio value stays unverified. Estimates do not measure runtime or consumption. Follow the [physical review workflow](LEARNING.md) to recall observations before the next run.

For a local cross-check record the Studio PID and Unix time at slice start. Use `printmax discover --pid PID --since START --job JOB_ID`. The search under `bamboo_model` selects by modification time within the process directories. Any numeric suffix can occur, including `.PID.11.gcode`. A tie, changing file, parse errors or mismatched job digest leaves the result unresolved. `--root` accepts another Studio temp directory. A short stability check cannot prove that a writer has finished. Always verify in Studio and preserve the explicit GUI export for preflight.

## When parts move straight off the plate

For a captive hinge, slider or articulated toy, add `--intent "print-in-place hinge"` (adapt to the job) and `--in-place-spec joint.json`. [Identify the moving shells, then check the final assembly and slice](../print-fit/PRINT_IN_PLACE.md). The receipt keeps the measured gaps, sampled travel and first problem locations. A recognized print-in-place job retains this requirement on unresolved retries. A changed spec invalidates the existing approval. For a separate support check, include the same intent to suppress automatic support trials. Manual alternatives still need the complete checks.

## Before slicing

Run once per intended slot. Substitute the actual printer name, model, nozzle, material, slot and colour. The slot is a physical AMS position. The tool index in a slice is a separate, zero-based number.

```sh
printmax presets --printer Desk --model A1 --nozzle 0.4 --slot A1 --material PLA --colour black
printmax audit working-copy.3mf
```

Use the actual colour code for other shades. Only pure black and pure white have built-in name aliases. Preset names alone provide hints. Match by explicit local preference, successful slot history with the same resolved preset fingerprint, or an unambiguous compatible colour. Older unstructured log entries provide counts only. An explicit selection can be checked with `--confirm "Exact preset name"`. Duplicate identities, missing parents and conflicts with a saved owner rule require resolution. Check both temperature values, compatibility, script results and any other settings. Review prior calibration alongside current printlog advice. A spool, nozzle, plate or condition change can require recalibration.

When the project disagrees, explain the mismatch and use the approved editing workflow on a new copy. Check the result again. The send skill never changes a temperature. For a custom warning, show the difference between installed and project settings and the factory templates. Script equality covers normalized line endings, six machine sections, two sections per filament and detected extras. The comparison cannot establish that all conditional expansions, macros or inserted commands are safe. Stop for unmatched or missing sections, per-layer custom events, or an unacknowledged warning.

Files are local to `PRINTMAX_HOME`, then `PRINTPROOF_HOME`, then `~/.3d-print-max`. An optional `preferences.json` is an array of owner rules. Each rule uses `model` (e.g. Bambu Lab A1), `material`, `colour`, `preset` and numeric `temperature`. Optional `first`, `printer`, `machine` (full setting ID with nozzle) and `slot` narrow the match. Keep these private. Studio data comes from `PRINTMAX_STUDIO` or ~/Library/Application Support/BambuStudio. Factory profiles come from the active system/BBL folder, with bundled profiles as a fallback. `PRINTMAX_FACTORY` selects an explicit BBL directory.

## Before presenting a send summary

Every preflight checks [local support and bridge paths](SUPPORTS.md) in the selected Studio export. Show the support section of the HTML review, including unresolved or unavailable evidence, even if the owner has already seen a top view. Follow each affected opening through its first layers in Preview. On a hold, show the problem and investigate before asking for approval. A support lock checks settings separately. It cannot clear a path failure.

Preserve any existing project. In Studio, export the exact plate being considered to a fresh sliced 3MF. Prefer a sliced archive so object overrides can be compared. Use the corresponding project copy and the same plate number. Never pass a CLI slice off as GUI evidence.

```sh
printmax preflight --project working-copy.3mf --gui studio.gcode.3mf --plate 1 \
  --printer Desk --model A1 --nozzle 0.4 --job Grip --map 0:A1:PLA:black
```

Repeat `--map` for every depositing tool. For an explicitly confirmed preset, append its exact name as a fifth field and quote the whole mapping. A fresh isolated CLI slice is the default. Supply `--cli plate_1.gcode` to reuse a known same-project slice. Use `printmax compare --cli cli.gcode.3mf --gui studio.gcode.3mf --plate 1` for a standalone check. Raw G-code input always means a single plate. Keep the project, export, settings, Preview and slot mapping in sync. A filename or matching metrics cannot prove that the exports came from the same model.

Any layer count or schedule difference, tracked settings, observed targets or available object override differences trigger review. Duration differences above both 60 seconds and 5%, and weight differences above both 0.05 g and 3%, also trigger review. These are product heuristics. Missing overrides on a raw export remain unassessed. Inspect them in Studio. A hold cannot be reserved. Resolve differences and rerun preflight.

`printmax inspect plate_1.gcode` returns commanded targets at positive XY extrusion on the first and subsequent layers for each depositing tool. It handles Bambu feature comments, M82/M83, G92, T selections and M104/M109 for a single hotend. It excludes custom warmup and purge features. Heater readings, firmware behavior and arbitrary G-code dialects are outside scope. Exit 0 means the requested checks passed, 2 requests review, and 1 indicates an unavailable result or refused operation.

## Check top artwork against the intended spool

Start with the requested design. Identify each region and the physical spool the owner intended before reading the automatic colour match. A baby-pink swatch may be closer to white even when the owner wants the magenta spool. If only “pink” is known, ask once whether magenta is acceptable. Never substitute white or promise a pastel result with solid magenta.

For coloured artwork first [generate the whole-face proof](PROOF.md). Pass the independent design with `--design`. Multiple intended colours, named shades beyond black and white on artwork, or multiple active tools can require it. Preflight checks the projected regions, observed palette, slot mapping and target thickness again. Include the actual intent and critical samples. For generated parts, keep `--generated` on every attempt. Review the saved mesh bounds and triangle counts as well as the actual shape, appearance and function.

For flat, face-up artwork use the actual GUI plate's bed coordinates in mm and the top Z of the visible design layer. Pick interior points in each fill, thin stroke and contrasting background using Preview or known transformed geometry. Repeat for each copy. The agent does this work. Show the owner the marked regions or describe their locations. These example coordinates and hex codes are illustrative.

```sh
printmax preflight --project coaster.3mf --gui studio.gcode.3mf --plate 1 \
  --printer Desk --model A1 --nozzle 0.4 --job Coaster \
  --intent "pink logo over white" --design design.json --generated \
  --map '0:A1:PLA:white' --map '1:A2:PLA:#FF00FF' \
  --artwork 'pink fill:A2:#FF00FF:110:120:3.2:0.36' \
  --artwork 'white border:A1:white:138:120:3.2:0.36' --brief
```

Each `--map` describes the observed Studio mapping. Each `--artwork` specifies the independently intended role, slot, spool colour, X, Y, top Z and minimum consecutive thickness in mm. Use the actual spool code. The checker looks up the depositing tool at that location and compares its slice colour and mapped slot with the request. Black and white have aliases. Unexpected colours, missing or mixed coverage and buried samples hold the job. Correct the region assignment on a copy with print-edit, reslice and rerun all points. Never omit a failed point to get a ready receipt.

`--brief` condenses the local receipt. The job name, intent, project and part names, opacity checks and multiple depositing tools can trigger an artwork hold. For genuinely plain parts use `--plain "reason"` and review the copy. Keep all full preflight checks and inspect the complete Preview. Up to 50 points sample nominal bead widths. They cannot establish all pixels, real spool contents or opacity. Preflight counts consecutive layer heights for the matching tool. Omitting the final depth uses 0.24 mm as a trial threshold. Always supply the actual target when known. For face-down or side artwork inspect the corresponding layers manually and disclose any uncertainty.

## Track a single job

Use the actual preflight ID instead of JOB_ID. Recover it with `printmax status --printer Desk`. Confirm the plate from fresh evidence or the user. Reuse it during troubleshooting for up to 15 minutes on the same job. Invalidate with `clear JOB_ID unknown` on any possible disturbance. Verify current printer state and the exact Studio summary again. A new job requires fresh evidence and fresh consent.

```sh
printmax clear JOB_ID clear
# Use quantities read from Studio, actual decisions and the requested watch mode.
printmax preview JOB_ID --gui studio.gcode.3mf --item 'Sleeve=1' \
  --decision 'wall_loops=Keep the grip wall stiff' --price-kg 20 --currency SGD \
  --watch smart --bed-temp 60 --leveling on --flow-cal auto
# Show the plate and review. Wait for an explicit go, then recheck the live dialog.
printmax reserve JOB_ID --approval KEY --gui studio.gcode.3mf --idle --go \
  --bed-temp 60 --leveling on --flow-cal auto
# Only after seeing the matching job leave idle on Device
printmax active JOB_ID --observed-job Grip --device-state printing
# Only after verifying the outcome
printmax finish JOB_ID finished
printmax feedback --last-job
```

For live concerns add repeatable flags such as `--warning "Check the Y-axis belt alert in Device" --warning "Confirm the entire plate is clear and seated"`. Any warning blocks approval across repeated previews. To clear prior warnings, record fresh evidence with `--warnings-resolved "what changed"` and repeat `--warning` for any remaining concerns. Recheck every unresolved item before creating another preview. The compact `visual` (summary.html) and full `report` are private and bound to the receipt. Show the compact visual inline before asking for consent, including when the job is on hold.

Play builds the selected slice one layer at a time. Drag to pause and inspect an individual layer or change speed in layers per second. Drag the angled view or focus it and use the arrow keys to orbit. Zoom with the wheel or +/−. Use Side to compare heights and Reset view to return. Show supports only changes visibility in the two playback views. It never edits the slice or clears a hold. Orange includes support interfaces, which may sit above a lower part and beneath a roof. Inspect the layers immediately below and above, and verify removal access in Studio. The depth-tested view uses illustrative strand widths and 0.05 mm XY rounding. It cannot establish clearances, physical appearance or elapsed time. Missing paths, more than two million segments or 10,000 layers, and unsupported coordinates can leave only static views. The local HTML runs offline and does not control the printer.

The summary pairs the selected plate’s embedded Studio thumbnail, when available, with two views drawn from its G-code. Plain G-code has no Studio plate thumbnail. The right-hand view defaults to layer 1. Use `preview JOB_ID --layer 12` with the usual options to inspect another layer before approval. Orange marks support, purple marks brim and blue marks other paths, independent of filament colour. Check Studio for missing features or omitted moves. A new preview replaces the previous approval key.

Use `preview --brief` for a shorter response when the agent has already read preflight. The files retain the full evidence. Open `report` locally. Show `image` or the full visual review with the live settings before requesting permission. `receipt` contains the full local evidence. The top view draws path centres from the exported plate, omitting the purge and tower. Check widths, supports, tool changes and small or obscured details directly in Studio. Counts are operator readbacks checked against object IDs where available. Repeat `--item` for each product and `--decision` for each AI choice. Use the actual setting key and a reason. The value comes from the slice. The optional blended price covers sliced filament only.

Use `--watch off` unless the owner requested monitoring. For a requested watch, use the owner's `printmax watch updates` preference or a job-specific `quiet`, `smart` or `detailed`. Starting the watch is a separate step after verifying the active job. A watch preference never grants permission to pause.

On a hold, `preview` returns exit 2 and no approval key. Otherwise use the current `approval` as KEY within 15 minutes. The key identifies the exact review. It cannot establish consent. Repeat the review after any change, including a new mapping or a revised sample verdict. Generating another review invalidates the earlier key. The reservation checks the receipt, bound inputs, options and current plate confirmation. Read back live options and physical spool assignments yourself before Send.

Reservation consumes the confirmation. If Send may have happened, leave it reserved and investigate. Never retry on uncertainty. Use `finish JOB_ID never-sent --verified-unsent` only with positive evidence that nothing was sent. Other terminal outcomes are `failed` and `stopped`. Device Finished leaves yield unknown. An explicit [clean owner review](LEARNING.md#after-removal) can inform the next matching setup recommendation. The guard is local to this data directory and printer name. It cannot prevent direct sends or sends from another computer.

Log encountered warnings, manual actions and failed automation via `printmax event JOB_ID --help`. Feedback covers the most recent preflight and recorded events. It only includes fixed categories and numeric slice metrics. It excludes job names, paths, camera details, raw log text, profiles, IDs and toolpaths. Review before sharing. No automatic upload.

## Functional fit

Use bed coordinates in mm from Preview. Put one or more probes in a JSON file. For an X probe, `at` fixes Y and `centre` locates the feature on X. Swap the axes for Y. Use the exact sliced Z top of each layer.

```json
{"simplified": true, "probes": [
  {"kind":"gap", "axis":"x", "at":100, "centre":125, "z":0.4, "min":5.9, "max":6.1},
  {"kind":"material", "axis":"y", "at":128, "centre":104, "z":0.4, "min":0.4, "max":0.7}
]}
```

Run `printmax fit studio.gcode.3mf --plate 1 --spec fit.json`. Check magnet pockets and snap clearances in both directions over relevant layers. For a bump, probe where only the bump should be present, then compare the clear span against adjacent layers. The checker intersects round-ended line beads using annotated widths. It approximates XY I/J arcs with short chords. Overlapping lines merge. Supports and adjoining material count. Missing coverage, blocked gaps, unsupported paths and missing features need review. Probe checks cannot prove dimensions between sections, press fit, stiffness or retention. For a simplified coupon compare its wall loops, unsupported length, ribs, orientation and infill with the full model. Test physically before relying on the fit.


## Spool exceptions

Set `"manual_only": true` on an exceptional local rule. A previous successful job cannot silently reactivate it. Use `--confirm` for the current spool only after checking its condition. Never carry a temperature workaround for damp filament into a shared profile.

## Recheck a multicolour plate

Carry the requested wall generator into preflight with `--wall-generator arachne` or `--wall-generator classic`. After a profile switch or filament refresh, save the project again, export the actual Studio plate and rerun preflight. Compare first-layer height and line width, nozzle, normal layer height, density and pattern. Check overrides. A matching pair of Classic files still fails an explicit Arachne request.

Read `changes.deposition_order` in order. Tools and unused entries use zero-based indices. Layers start at one. Map each depositing tool with `--map`. Label any unavailable source as unknown and hold. Show the first spool, each transition including repeats on one layer, and any separate pause commands. Toolpaths indicate deposition order. Only Device can confirm a firmware unload prompt.

For an external spool and AMS, confirm the actual routing and who will handle each intervention before using `--confirm-native-swap`. Never add a pause just because both colours appear on one layer. Repeat `--planned-pause N` for deliberate G-code pauses. A pause on a tool-change layer needs review even if expected. Keep all existing script checks and approval steps.

## Preserve an approved support recipe

Run `printmax support-lock approved.3mf --plate 1 --out supports.json` on a reviewed Bambu sliced plate. Keep separate private files for each printer, nozzle, material and intended support setup. Check local overrides before choosing a reference. Add `--support-report supports.json` to preflight. Compare the reference against the saved project, emitted settings and overrides even when the two fresh exports agree. Missing settings or lost support paths hold the job. Inspect the reported layers in Studio Preview. Layer labels alone cannot prove effective separation or clean removal.

## Narrow rings

Check `settings_review.footprint` on the GUI slice. Near-concentric outer-wall contours within 3 mm centreline spacing trigger review. Look for a distinct set of enclosing brim paths on every ring. Missing or ambiguous separation holds preflight. Check irregular shapes, partial contours, path gaps, per-object overrides and neighbouring footprints manually in Preview. Report configured width, first-layer settings and commanded outer feed separately. A retry candidate is a 5 mm outer brim and 20 mm/s initial layer instead of 50 mm/s. This is a trial, with physical adhesion unverified. Keep the owner's original project.

## Review the saved design

Include the owner's constraints in `--intent` and pass `--generated` for a model the agent created or edited. Use `--fit-spec fit.json` for the same probes used by `fit`, or `--pocket-spec pockets.json` for the same checks used by `pockets`. Enclosed magnets require pocket checks. Describe whether the pocket is enclosed or open. Press fits alone do not imply a pause.

1. Run preflight with the actual project, Studio export and mappings. Read `self_review.checks` and every issue. If a generated model or functional goal needs review, the first receipt holds.
2. Reopen the saved copy and compare dimensions, preserved regions and assignments. Inspect Preview at the critical layers. Report anything still unknown, including physical fit. If a required check is missing, stay on hold.
3. Repeat the same command with `--review-key KEY --geometry "saved model observations" --function "Preview observations and limits"` using the returned `self_review.key`. These are the reviewer's observations. The tool checks their presence and binds them to the job, files, routes and checks. It cannot verify the truth of written observations. Changes require fresh review. Keep the separate owner go and bed check.

Open retries on the same printer and plate inherit checks from the latest matching job name or project path. Keep both stable where possible. Each prior point needs the same role, colour, slot and at least the same depth. After repositioning or raising the artwork, supply all new coordinates with `--relocate "what moved and why"` and review again. A new name and new project path start a separate job. Never use renaming to bypass a hold.

## Correct a copy

For an approved setting that reverted, apply only the requested options. Use a new output name. This example restores Arachne, a back seam and a saved support recipe.

```sh
./printmax correct --project working.3mf --out retry.3mf --plate 1 \
  --wall-generator arachne --seam back --support-report support.json
```

The command checks factory scripts and conflicting overrides, removes stale slice data and runs one headless Studio slice. It writes the copy only after the selected plate meets the requested checks. Inspect other plates too because settings are project-wide. Export the new GUI slice and rerun full preflight. If it fails, report the failed check and stop. For wrong colours, correct the specific part assignment on a copy only when unambiguous. Painted areas and changes to solid depth need separate editing and fresh samples. No command here operates the printer.

## Tall parts and detachment

Read `settings_review.footprint.stability` from preflight. For each flagged object, inspect the actual first-layer contact, the orientation of the long axis, the tallest unsupported section and the plate's condition. After a failure, check for lift, a shifted base, nozzle strikes and unresolved motion or belt alerts. A late detachment alone doesn't identify the cause. Keep unresolved device warnings on the receipt.

- The screen measures peak depositing Z against first-layer outer-wall centrelines sampled every 5° per object ID. It excludes supports, skirts and brims from base width. It flags height over 25 mm at 4× the narrow span, or 3× the Y span on an A1 family moving bed. At 150 mm and above it also flags 2.5× the narrow span. Missing or degenerate bases at 100 mm and above need review. These are conservative review heuristics, not printer specifications. Shared IDs, separate feet, variable wall contact and missing markers can conceal a risk.
- Each hold lists all matching `rules` and the measured spans in mm. `turn_90` suggests widening the base along bed travel. `turn_90_clears` predicts whether swapping X and Y would clear every geometry rule for this object. A 200 mm tall drawer on a 124.4 × 40 mm base reaches the A1 threshold at 120 mm with 40 mm along Y. Turned 90°, it still reaches the 2.5× rule at 150 mm and the 4× rule at 160 mm because its narrow span stays 40 mm. A brim adds no width to this measurement.
- On an A1 compare a quarter-turn with the wider contact along Y. Try an outer brim on a copy. Check for deposited paths, actual contact, bed limits and clearance around each part. For aligned moving assemblies use [joint trials](../print-fit/PRINT_IN_PLACE.md#try-corrections-on-private-copies) with `--correct`. This can compare a 5 mm outer brim, rotation and both together. Never allow a brim across a running gap. Consider removable single-layer tabs on exposed fixed edges if necessary. Recheck bridge, movement and support after every change.
- Re-slice and repeat preflight to verify a predicted change. A rotation estimate cannot release the current hold. After reviewing the final slice, repeat preflight with its current `--review-key`, `--geometry`, `--function` and `--stability-review` describing the evidence and mitigation. Leave it held if evidence is missing. These notes record human or agent judgment. They cannot measure adhesion or guarantee success. Watch for late lifting and sway as height increases.

After a confirmed detachment, record `printmax review JOB_ID --check adhesion=fail --note "Detached late in the print"` on the closed job. Use the same `--case` for revisions on that printer. The latest explicit mixed or failed adhesion review triggers the hold even if the new slice is wider. A later explicit adhesion pass supersedes that history. A Finished status alone cannot clear it. Start a linked watch to carry the risk into monitoring.

## Check decorative surfaces before asking to print

Run this on the **actual Studio export** for decorative parts, customer-facing work and any requested finish. Preserve the original and compare a separate trial with the same plate contents and hardware. Omit `--standard` if no baseline exists.

```sh
printmax finish-check --file trial.gcode --standard original.gcode --show-face front --show-face back --out seam.html
```

Show the offline rotatable view and the time and grams difference. Describe both settings and observed paths. Front means minimum plate Y. Inspect each printed copy, opening and vertical band in Studio's seam and speed views. Starts include short restarted contours. They cannot identify every actual seam, prove extrusion pressure or predict a blemish. An opening can change wall speed, cooling and layer duration. Inspect the mesh first, then compare one change at a time.

For a two-faced vase avoid placing the join through either face. Try painting the side seam or rotating the part 90 degrees. Check the actual starts after slicing. Recheck support direction, small bridges, footprint and eye walls. For smooth PLA compare a contour scarf with a conventional seam and inspect the ramp. On A1 0.4 PLA a 60 mm/s outer-wall ceiling is a trial. Keep calibrated limits on other setups. Avoid forcing scarf on texture, flexible materials and functional fits.

Add `--feature finish` and repeat `--show-face` for each visible side on preflight. Preserve other review arguments. Use the returned key with `--review-key KEY --geometry "..." --function "..." --surface-review "..."` only after inspecting the exact paths. State where seams actually land, speed changes near openings, mitigating edits and remaining risk. If a seam crosses a decorative face, propose a corrected copy or obtain explicit owner acceptance of the tradeoff. Missing wall evidence stays on hold. Never treat a bridge review as cosmetic approval.

After cooling, use `printmax review JOB_ID --check finish=pass --note "…"` only for an owner-confirmed pass. Record fail or unknown otherwise. Use a stable case and a specific setup including filament lot and orientation. Matching recorded settings are advice. Reinspect every slice.

### Compare two Studio reviews

Preview both slices with the same printer, nozzle, plate number, case, job name, named quantities and filament routes. The most recent matching review supplies the baseline. The receipt records its G-code hash, selected process settings that differ and whole-plate time and mass deltas when available. Identical G-code or missing comparison evidence gives no highlights. Check that revisions represent the same design and layout before attributing a difference to one setting. Object overrides can change the actual paths.

Use repeatable options such as `--decision "support_top_z_distance=Test easier removal under the lip" --trial support --trial brim`. Use `--trial texture` to offer a separate fuzzy skin test. Trials provide advice only. Open the plate controls for playback and Details for reserve, finish evidence and settings.
