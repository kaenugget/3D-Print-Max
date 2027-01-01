---
name: print-send
description: Estimate sliced G-code, track inventory, price jobs and monitor maintenance across printers. For Bambu Studio only, preflight and send a checked job once after the user gives the go.
---

# print-send

For rails, retainers and any handed part, [verify direction against the original mate](../print-fit/HANDEDNESS.md). Preserve the fixed frame, use rotations and translations only and check every feature against the final Studio slice with `--mate` and `--handed-spec`. Hold before requesting a go if you cannot prove the intended side.

For [mixed plates across chats](SHOP.md#one-plate-assembled-from-several-chats), check `printmax shop runs PRINTER` first. Only the sending chat logs the final sliced plate, with one verified --run and repeated --source labels at activation. Other chats reuse the same job ID. Count time, filament and waste once per physical run. Never resend based on a missing record alone.


Before each send workflow run `printmax fleet --online` from the active skill, or use `fleet --expect SHA256` with the team's trusted build for offline work. Compare the same fingerprint on each computer. If the command is missing, copies differ or a check fails, stop before Send and [refresh the active installation](SUPPORTS.md#check-the-installed-build). Restart the assistant after an update. Never substitute a log entry or a desktop click for a current reservation.

**Inspect visible surfaces before sending.** Identify all decorative sides from the reference and owner intent, including a second face on the back. For these jobs use [finish-check](PREFLIGHT.md#check-decorative-surfaces-before-asking-to-print), show the rotatable seam view and compare time and material with a corrected slice. Pass `--feature finish` and repeat `--show-face` on preflight. Check actual joins, speed and bands near openings. Hold until this exact slice has a surface review.

**Review the finish before requesting a go.** Carry every mesh overhang warning into the final slice review. Match its actual orientation, XY and Z to the first affected lines. Show the user a paused close look at the risk and the layer below. State the layer, span if measured, likely visible defect and one concrete fix before asking for approval. If playback is unavailable, show the static support crops. Inspect all copies and any unmarked warnings too. For visible lips and sliding faces, prefer a verified new orientation, removable local support or an approved chamfer. Hold if uncertain. [Resolve bridge finish](SUPPORTS.md#review-the-underside) even when both ends have backing.

**Required for every print, including repeats and retries.** Run `printmax preflight` on the final Studio export, show the owner the `preview` receipt and [local support evidence](SUPPORTS.md), obtain a fresh go, then run `reserve` successfully immediately before Send. If any step is unavailable, inconclusive or held, stop. Never substitute an ad hoc script, support setting, total support count, picture of the whole plate, or earlier approval. Do not direct the owner to send a held plate manually.

Inspect both sides of openings, letters, arches, faces, inserts and horizontal cutouts. Find the first layer above the gap in every copy. A smile can start in midair before either corner closes. Verify backing directly beneath the first piece or both ends of a straight bridge. Show the problem location even on a hold. Check release access and finish before proposing support on the model. A trial can inform a new copy but cannot authorize the original slice.

Check the [printer model and installed nozzle](../print-guide/PRINTERS.md) against the actual device and the final slice. Offline profiles also cover other brands. Keep send and device controls restricted to supported Bambu Studio workflows.

When continuing an owner's project across assistants, run `printmax memory` to check the local store and coaching mode. Recall only the relevant `--spool NAME`, `--hardware LABEL` or `--case NAME`. Check the setup and any holds before reusing a measurement. Keep labels and notes private. Fresh send approval is required for every job.

For the simulated coaster walkthrough use `python3 scripts/printmax.py demo` from this skill folder. For an opt-in category-only feedback card, use `feedback --anonymous --topic TOPIC --result RESULT`. Only add `--last-job` when the owner wants to include broad check categories from the latest job. Share nothing automatically.

For a new setup run `printmax doctor`. For face-up artwork [scan the whole plate](PROOF.md) before presenting a send summary. Build the independent design from the owner's brief and original artwork. Show the proof and supply `--design` to preflight with every actual tool mapping. Verify critical points too. Treat unknown or conflicting intent, missing strokes and unverified depth as holds.

Carry the owner's goal into preflight with `--intent`. For models you created or edited, always supply `--generated`. Inspect the saved geometry, Preview and intended function before recording [the bound review](PREFLIGHT.md#review-the-saved-design). Surface checks use `--artwork 'Role:Slot:#RRGGBB:X:Y:TopZ:MinMM'`. Use the owner's tested depth for that combination. Sample each critical region and each copy. Include `--fit-spec` for measurable fit constraints and `--pocket-spec` for embedded magnets. A written observation cannot clear failed probes.

For a reverted wall generator, seam or support recipe, [correct a copy once](PREFLIGHT.md#correct-a-copy), inspect the new Studio slice and repeat the checks. Keep the same job name. A failed correction stays on hold.

For a tall print or a previous detachment, [check stability](PREFLIGHT.md#tall-parts-and-detachment) before asking for approval. Show the height, narrow contact span and bed travel direction. Compare rotation and an external brim on copies. Keep moving gaps clear. Never dismiss a stability hold because Studio says “Auto brim” or the first layer looked good.

For print-in-place jobs, include the owner's motion in `--intent` and pass [`--in-place-spec`](../print-fit/PRINT_IN_PLACE.md) with the aligned 3MF and final Studio export. Keep failed bridge, joint and first-layer checks visible. Hold if a moving part or its clearance is unverified.

On a joint hold, [try corrections on private copies](../print-fit/PRINT_IN_PLACE.md#try-corrections-on-private-copies) with `printmax in-place --correct` for a trusted aligned Studio project and matching slice. Show the comparison and first blocked layer. Keep the hold if a trial fails or access is uncertain. Review a qualifying copy in Studio and repeat full preflight before requesting approval.


For artwork, joints, rings or enclosed inserts, [review the actual slice](../print-guide/PLANNING.md#check-the-agents-work) before the send checklist. Use the named trial and declared setup when available. Explain unresolved checks and keep the full preflight and owner approval separate.

When the user chose a surface trial, include `--finish-report FOLDER/review.json` in preflight. Review the final [finish evidence](../print-guide/FINISHING.md#verify-the-result) and inspect the actual visible face. Hold unexplained changes.

For fine artwork, pass the requested wall generator into preflight. Show [the actual deposition order](PREFLIGHT.md#recheck-a-multicolour-plate), including layer-one changes and unused profiles. Resolve missing source mappings and duplicate pauses before asking for approval.

Start a print the way the owner would: Print plate in Bambu Studio. That is the route that works on a normal cloud-connected printer with no Developer Mode. This skill adds the checks a careful owner makes before pressing it, and keeps a log so the next job needs fewer questions.

Sending needs a computer-use tool (in Codex, `@Computer`). Without one, do the checks, give the user the summary, and let them press Print themselves. Never use the printer's LAN protocols, network ports or access code.

## Rules

- **One go, one send.** Send only after the user has seen the summary below and said go for this job, in this conversation. A go for an earlier job does not count.
- **Send once.** If you cannot tell whether a send worked, do not send again: a second copy would start on top of the finished part. Report and stop.
- **Never click through a warning.** If Bambu Studio warns about filament, nozzle, plate type or anything else, read it out and stop.
- **Allowed:** slice the plate, open the send dialog, set the options inside it, Send, and Cancel in the send dialog.
- **Never:** stop, pause or resume a print. Change temperatures or speed. Load or unload filament. Change the project's settings. Accept a firmware, update, login or permission dialog.

## Preflight and receipts

Use [shop records](SHOP.md) for `printmax estimate`, `shop quote`, inventory, service counters and `coverage` on artwork. Check each filament against the final Studio plate. Treat other manufacturers and slicers as planning-only. These commands provide no authorization to print.

Use [PREFLIGHT.md](PREFLIGHT.md) throughout a send. Run `printmax presets` for each slot before slicing, then `printmax audit` on the working copy. Prefer the owner's verified installed profile and successful slot mapping. Explain any discrepancy before changing anything. A custom warning can occur even when all eight script sections match. Show the audit, changed settings and temperatures. Leave acknowledgement to the owner.

Before a repeat job use `printmax learn --printer NAME --feature FEATURE` and the [physical review guide](LEARNING.md). Add a stable `--case` and a specific `--setup` to preflight. Bring up prior failures, use the Studio estimate for the actual plate, and show material and time differences separately.

Export the actual Studio slice to a new file. Run `printmax preflight` before requesting the go. Show CLI and GUI differences, first-layer and subsequent deposition targets, and actual slot mappings. Check unresolved overrides in Studio. Stop on any hold or missing evidence. Record troubleshooting with `printmax event`. Never include raw notes or camera URLs in a feedback report.

## One approval for a prepared plate

For colour-specific jobs, identify the intended spool for each design region from the brief before accepting Studio's mapping. Never choose by closest RGB alone. If a shade substitution is unclear, resolve it before slicing. For face-up artwork, select sample points yourself and include [artwork checks](PREFLIGHT.md#check-top-artwork-against-the-intended-spool) in preflight. Keep them on every retry. If intent or coverage cannot be established, stop and explain what needs visual confirmation.

Use `preflight --brief` to check each region. For every stroke, distinguish a wrong filament, inadequate depth and missing evidence. Correct the assignment first. Show the intended and observed slots, colour and measured depth against the requested depth. Resolve all holds.

Before asking for the go, [make a visual receipt](PREFLIGHT.md#track-a-single-job) with `printmax preview`. Count the pieces in Studio, show the actual plate map and explain the settings you chose. Include the owner's requested monitoring mode. Check Studio Preview for anything the map omits. A new slice, mapping, spool, setup, decision or change of options needs fresh review and a new go. For a batch, [verify the sample and first plate](LEARNING.md#repeat-a-reviewed-plate) before any repeat.

## Driving Bambu Studio

Learned on real runs (2026-11-25: Codex on macOS, Bambu Studio 2.9.1 and 2.9.2, an A1).

- Preserve the current Studio session. Work on a separate copy, avoid Save over the original and leave unrelated or unsaved work intact. If opening the job would discard work, stop.
- If paste fails inside the macOS Open dialog's Go to Folder sheet, visually confirm focus on the path field. Use its accessibility setValue action with the absolute path, or run `swift <this skill's folder>/scripts/studio_path.swift /absolute/path` with Studio frontmost. Verify the selected file before opening. Never run this in a Save sheet.
- **Bind the app by bundle id:** `const studio = await cua.getApp('com.bambulab.bambu-studio')`. The display name returns "Invalid app", and the call needs `await`.
- **One instance only,** and no Bambu Studio installer disk image mounted (`pgrep -x BambuStudio`, `ls /Volumes`). With two, the tool attaches to the wrong window. Tell the user; do not quit one yourself.
- **Clicks on the top bar do not work.** The tabs and the Slice and Print buttons return "Computer Use server error -10005: noWindowsAvailable". Use the keys instead:

| Key | What it does |
|---|---|
| Cmd+R | slices the plate and switches to Preview |
| Cmd+Shift+G | opens the send dialog (the same as Print plate) |

- **Clicks inside dialogs work.** Use the screenshot's own pixel coordinates, not half scale. Take a screenshot after every click and check that the screen changed.
- **The Device tab cannot be opened from here.** No key for it is known. Bambu Studio switches to it by itself after a send.
- **Startup prompts.** Close the new-version release note. "Would you like to restore your last unsaved project?" decides whether the owner's unsaved work comes back: ask the owner the first time, and press Cancel only once they have said it does not matter.
- Away from the top bar, "noWindowsAvailable" and "Invalid app" are faults in the computer-use helper. Retry twice, then stop and tell the user it needs restarting.

## Before asking for the go

For repeat runs, use the [plate budget](../print-guide/PLANNING.md) on the final Studio slice. Show full plates, extra pieces, time and each colour’s demand against measured net stock. Reconcile project filament numbers with the send dialog. Confirm any test result required by the brief. A budget or prior trial cannot authorize a send or another plate.

1. **The job.** Open the file in Bambu Studio and slice it there (Cmd+R). Take the print time and filament weight from Bambu Studio's own Preview: it slices again even when the file was sliced from the command line, and the numbers differ slightly (9.88 g against 9.91 g on one job). Note the filaments, plate type and bed temperature, plus any pause the user planned, with its layer and reason. If the `print-edit` skill is installed beside this one, `python3 <this skill's folder>/../print-edit/scripts/printedit.py inspect FILE` lists them; if the project was edited, show its receipt first.
2. **Does the amount match the purpose?** Look at Bambu Studio's Preview of the sliced plate yourself, and show it to the owner with the time and grams. Compare them with the purpose brief (see `print-guide`, "Start from the purpose"). If there is no brief, find out what the part is for first, with `guide.py purpose WORDS` and one question if needed. Bulk is fine when the purpose needs it (a weighted base, a doorstop, vise jaws). Raise it plainly, before the go, when the grams or time are well beyond the brief or the purpose's typical weight, when `print-edit`'s `check` reports `bulky_solid` and nothing in the brief needs mass, or when infill is well above what the purpose calls for. Offer the fixes (hollow with ribs or a honeycomb, a ballast pocket, the purpose's infill) and how many grams each saves. One real AI-designed phone stand printed overnight as a giant slab: the design looked good, two AI reviewers judged its shape, and nobody compared the plastic with the job. Approving a design is not approving the slice. An owner who says "print it" before seeing the time and grams still gets the numbers, and an overnight job waits for their answer unless the brief set a time and gram limit and the job is within it.
3. **The printer and the filament.** Open the send dialog (Cmd+Shift+G) and read it. Nothing is sent until Send is pressed. It names the printer, shows each filament as a tile mapped to a slot, and says so when the printer is not free ("The printer is busy on other print job"). Check the printer is the right one and free, and that the mapped slot holds the job's filament type and colour. Then press Cancel. If `print-guide` is installed beside this skill, `python3 <this skill's folder>/../print-guide/scripts/guide.py filament NAME` lists Bambu's own warnings for that filament, such as one that must not go through the AMS.
4. **The plate.** Follow `print-watch` for a fresh image. Use the owner’s selected camera. Default to `printmax watch check --studio` on macOS. For Tapo use `printmax watch check --tapo`. Use `camera.py snapshot` for a configured stream or inspect the camera app directly. If the feed is frozen or visibility is uncertain, require fresh evidence before recording plate clearance. Look for a part, a brim, a purge line or scraps left on the plate.
5. **The start-of-print options.** Next section.

Whatever you could not check, ask the owner about. Never assume the plate is clear or the printer is free.

## Bed leveling and flow dynamics calibration

Both add time to the start of every print, and both are sometimes needed. Decide for each job. Do not carry the last job's choice forward without saying so.

**If the dialog offers a third choice called Auto beside On and Off, choose Auto.** The printer then checks and skips by itself. As of Bambu Studio 2.8.2 the H2 series, P2S, X2D and A2L offer it. The X1, P1, A1 and A1 mini have plain on/off toggles, and the P1 has no flow dynamics option. A toggle labelled "Auto Bed Leveling" is still plain on/off.

**Otherwise ask the log:**

```
python3 <this skill's folder>/scripts/printlog.py advise --printer NAME --filament "FILAMENT PRESET" --plate "PLATE TYPE" --bed-temp N --plate-moved yes|no|unknown --nozzle MM --setup "EXACT SETUP"
```

- `--plate-moved` is the one thing the log cannot know. Ask the user whether the plate has been taken off or re-seated since the last print.
- When the user mentions a nozzle change, moving the printer or maintenance, record it: `printlog.py event --printer NAME --what nozzle|moved|maintenance`.
- For a spool that has never been printed, add `--new-spool`.

The rule behind the advice is **on, unless there is evidence for skipping**. Leveling can be skipped when the last levelled or clean print was on the same plate, at a similar bed temperature, and the plate has not moved. Flow dynamics calibration can be skipped when this filament has printed cleanly on this nozzle before. A calibration that was not needed costs a few minutes. A skipped one that was needed can cost the print.

What the user says wins. If they want both off, set both off and record that.

Tell a user who often skips flow dynamics calibration these two things, once:

- The measurement taken at the start of a print is used for that print and is not saved. With the option off, the printer uses the value saved for that filament, or a default.
- For a filament they print all the time, calibrating it once from Bambu Studio's Calibration tab and saving the result means the option can stay off after that.

## The summary

Lead with the compact visual from `printmax preview`, including on holds. Pass each unresolved printer alert or owner check as a separate `--warning "message"`. This blocks approval. Warnings persist on retries. Use `--warnings-resolved "fresh evidence"` only after rechecking and repeat `--warning` for any still open. If a prior warning is unresolved, never drop it to get a key.

Render the returned `visual` HTML inline or show its local screenshot. If the client cannot render HTML, embed the available `model_image` (Studio thumbnail), `image` (all layers) and `layer_image` (one sliced layer) images and list the key decisions and outstanding checks beside it. Link the full `report` for detail. Show the rotatable layer preview and Play control when available. For trapped support risks inspect the side view and step through the interface with supports visible. Link the local visual for clients that disable scripts. Playback is illustrative and cannot start a print. Default to layer 1 for adhesion or choose `--layer N` for a critical bridge or joint. Check that the thumbnail matches Studio. It is a rendering, never evidence of a finished print. Never substitute a guessed model image. When only text is available, label the plate view unavailable. On a hold, ask only for the missing checks and wait before asking for a go.

Keep chat brief. Lead with the job and any hold, then Studio time, grams, material, slot and printer. Show expected roll balances if tracked. Flag untracked or uncertain stock, shortages, visible seam risks, planned pauses, important changes and outstanding checks without waiting for the owner to ask. Use the compact card for quantities, settings, reasons and reserve calculations. Expand on request. Never infer that a collapsed check passed. Verify the live settings before asking for approval. Keep archives private.

For decorative work or a visible surface, identify the show faces in plate coordinates and pass --show-face for each. Review wall starts, speed changes and scarf path evidence. Never claim a scarf was used from the setting alone. If the visible faces are unknown, ask which faces matter.

## Sending

1. Open the send dialog again (Cmd+Shift+G). Check that the job is the one in the summary and that the printer is still free.
2. Set the options to what was agreed. In Bambu Studio 2.9.2 they sit directly in the dialog as on/off toggles: "Auto Bed Leveling", "Flow Dynamics Calibration", "Timelapse". Take a screenshot and read every field back from it before going on.
3. Record the fresh plate confirmation with `printmax clear` as described in the receipt guide. Reuse a current confirmation for this job only while the bed remains undisturbed. Run `printmax reserve JOB_ID --approval KEY` with the agreed options, fresh idle check, explicit go and exported slice immediately before pressing **Send**, once. A refusal means stop.
4. Bambu Studio switches to the Device tab. The job's name should appear and the state should leave idle within two minutes. Report what you see. If the job has not started, report that and stop. Do not send again.
5. Check `printmax discover --pid PID --since SLICE_START_UNIX --job JOB_ID` for the newest Studio G-code. Match PID, plate, time, job and digest. Review actual temperatures and pauses. An absent or mismatched export calls for a fresh check in Studio. Never resend to resolve uncertainty.
6. Record the observed matching active job with `printmax active`. This adds the print log entry. If startup is uncertain, log `startup-uncertain`, leave the reservation open and stop.
7. Read `printmax watch policy` from the owner’s profile. Record the exact Device run ID or verified start timestamp with `printmax active ... --run RUN` when available. Pass an explicit observe-only instruction through `active --observe-only`. Keep that override with the job across troubleshooting. Send never presses Pause. Use the returned watch command only when monitoring is requested, then generate the scheduled instructions with `printmax watch prompt ID`. A requested watch still needs a successful start. Pass on the job ID and planned pauses. Verify `watch status ID`, coverage, timer mode and next due time before telling the owner monitoring is active. Alert immediately on a failed handoff. With monitoring off, obtain consent before starting. At the verified end use `printmax finish JOB_ID finished|failed|stopped`. Use `printmax review JOB_ID` after cooling. Record only owner observations. For troubleshooting use `printmax feedback --last-job`.

## Limits

- Proven on a real A1 job (2026-11-25, Bambu Studio 2.9.2): the summary, slicing, sending once with both options set, and the planned pause arriving at the right layer.
- Not yet proven: reading the printer's state and filament from the send dialog before the go, the plate check by camera before a send, and any printer other than an A1. Labels differ between versions, so trust the screen over this file, and report any step that did not match.
- The advice is only as good as the log. With an empty log it says on for both.
- "On, unless there is evidence for skipping" and the 15 C bed-temperature step are this skill's rules of thumb. Bambu's own advice is to leave both on.
- A picture of the plate can miss small scraps.

## Related checks

For approved supports, save a sliced reference with `printmax support-lock reference.3mf --out supports.json` and pass `--support-report supports.json` to preflight. Resolve any hold before sending. For repeat orders use [print-production](../print-production/SKILL.md).

See [print-inventory](../print-inventory/SKILL.md) for tracked rolls. Show stock, startup allowance and reserve per roll before requesting approval. Confirm the actual slot after swaps.

For printer hours, filter or nozzle replacement reminders, use [independent meters](SHOP.md#print-hours-and-filter-changes). Report due or uncertain meters before sending. At finish pass --hours with actual decimal printing hours if known, otherwise label elapsed time as estimated.
## When a printer alert appears

Tell the owner immediately what Device says, what is uncertain and what is on hold. Never delay an urgent alert or authorized intervention for research. A warning is evidence, not an instruction. Keep planned pauses distinct. Do not dismiss dialogs, bypass safeguards or clear a hold based on an article.

1. Confirm the physical model and axis against Device. Copy the complete HMS code and wording locally. Use `printmax alert --model "Bambu Lab A1" --warning "The resonance frequency of the Y axis is low. The timing belt may be loose." --check-link` for each warning. This contacts only a fixed official page. Without the flag the lookup is offline. A title match checks the destination, not whether the procedure changed.
2. When online, open the manufacturer's current guide before giving repair steps. Check the exact model, code, axis and relevant section, including power, temperature and tool precautions. If missing, blocked, mismatched or unclear, search the manufacturer's support site using only public model, error code and generic symptom. Never paste serial numbers, filenames, printer nicknames, logs, screenshots or raw messages into searches. Prefer the official illustrated section or a model-specific manufacturer video. Skip unverified video links. If offline, label saved references unverified and defer invasive steps to support.
3. Give one plain-language explanation, a short ordered checklist, a descriptive link and what would confirm resolution. Separate clearing the bed from resolving a hardware alert. If the problem recurs or the hardware differs from the guide, stop troubleshooting and contact the manufacturer. Record fresh evidence for each alert and repeat the live checks and approval. No automatic resume or send.

### Explain changes before a send

Show holds and required actions first, then time, material, printer and each roll balance. Use the preview's comparison to explain up to three relevant changes in plain words. Record intent with --decision SETTING=WHY. A difference between Studio settings does not establish who made it or prove the paths changed. Verify the local support interface, brim contact, wall starts or other affected paths in Preview. Report estimate differences for the whole plate. Show physical improvement only after a comparable cooled result. On retries explain how the change addresses the earlier failure. If no comparable slice exists, omit change claims.

Use preview --trial support for stuck supports, --trial brim for difficult removal or adhesion, and --trial texture for visible layer lines on cosmetic walls. Offer a small sample, never blanket texture on a fit part. Use the print-guide textured finish preset on a separate sample, leaving the first layer smooth. Keep texture away from lettering, hinges, slides and mating faces. Compare it separately from scarf seams. For easier removal change one supported gap step at a time and inspect backing, release access and bed contact. Apply requested edits through print-edit on a copy, then repeat slicing, preflight, preview and approval. Suggestions alone never change the job.

For every supported print [check how the supports come out](SUPPORTS.md#can-the-support-come-out). Name delicate features and cavities in --intent, even on a downloaded model. Review the actual interface tool, removal route and fragment size separately from layer backing. Hold uncertain jobs. If an AMS switch or buffer alert appears, identify the hardware and exact code before assuming the tube is stuck. Never pull harder to diagnose a sensor alert.
