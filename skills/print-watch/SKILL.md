---
name: print-watch
description: Check on a running Bambu Lab print by reading Bambu Studio's Device tab with computer use and looking at the printer through a second camera (a Tapo, for example) or the printer's own. Records directly from a selected Bambu Studio Device camera or Tapo Live View on macOS without RTSP. Saves timestamped photos at checks, captures independently during a watch and makes a local MP4 timelapse. Reports progress, time left, temperatures, errors and what the picture shows. Use when the user asks to check, watch or monitor a print, asks whether a print looks OK, or wants to be told if a print is failing. Defaults to observation. Honour the owner’s saved pause policy and any stricter current instruction.
---

# print-watch

For [mixed plates across chats](../print-send/SHOP.md#one-plate-assembled-from-several-chats), check `printmax shop runs PRINTER` first. Only the sending chat logs the final sliced plate, with one verified --run and repeated --source labels at activation. Other chats reuse the same job ID. Count time, filament and waste once per physical run. Never resend based on a missing record alone.


For retrospective diagnosis with a clear overhead image, [compare the completed layer, photo and model](../print-edit/DESIGN_CHECKS.md#investigate-a-failed-layer). Keep the normal watch schedule. Never use the overlay alone to confirm a failure or trigger Pause.

Look at the print the way the owner would: read Bambu Studio's Device tab, then look at a picture of the printer. Bambu Studio is already signed in to the printer, so this works on a normal cloud-connected printer with no Developer Mode and no access codes.

Reading the Device tab needs a computer-use tool that can see and click in desktop apps (in Codex, `@Computer`). Without one, a second camera can still give a picture; say that the printer's own readings are missing. Never use the printer's LAN protocols, network ports or access code.

## Rules

A wrong click here can ruin a print or damage a printer, so the allowed actions are a short list.

**Allowed:** select a camera-only crop in the local Print Max picker, bring Bambu Studio to the front, select the printer if several are listed, press play on the camera view, switch the printer light on if the picture is too dark to judge, scroll, take screenshots, run `camera.py status`, `camera.py snapshot` and local `printmax watch` recording commands, open Live View in the camera's own app.

**Pause once only under the confirmed-failure procedure below.** All other signs are alert-only. A request to watch or send grants no pause permission.

**Never:** Stop or cancel a print. Start, send or resume a print, including pressing Resume on a pause. Press any button in a dialog that Bambu Studio puts over the Device tab. Change temperature, speed, fans or filament. Load or unload filament. Touch the Prepare or Preview tabs, or the open project. Accept anything about firmware, updates, login or permissions; leave it and tell the user. Run `camera.py setup`, read `~/.3d-print-max/camera.json`, or ask for a camera password in chat. Click a button or an icon in the camera's app: the round button on a camera's tile switches that camera off.

When you are unsure what a control does, do not click it. Take a screenshot and ask.

## Confirmed-failure procedure

1. Use the same private Print Max home through send, watch and every scheduled check. Separate owners sharing a computer need separate `PRINTMAX_HOME` directories. Check `printmax watch policy`. Only on explicit owner instruction save `printmax watch policy pause-confirmed` or revoke with `printmax watch policy observe-only`. An explicit observe-only job always wins. Pass `--observe-only` at watch start or on the next observation to lock that watch down. Read `printmax watch status ID` each time. Missing identity, unclear authority or a conflicting instruction means alert and observe only.
2. For a tracked job use the existing ID and verified run from send. Otherwise supply `--printer NAME --device-job TITLE --run RUN` together at start. RUN must be a unique identifier or exact start timestamp independently verifiable from Device. Never invent one or reuse a filename as a run. Without reliable binding continue observing. Use `printmax watch prompt ID` for each scheduled handoff. Keep the same ID and owner profile, and carry any stricter instruction verbatim. The command produces instructions for the scheduler. It does not schedule a check.
3. On suspected spaghetti, detachment or nozzle blob alert immediately. Take another fresh `watch check ID` after about five seconds, within this check. Align using plate edges and fixed landmarks on the moving plate. Verify the same defect persists. Exclude transient strands, purge, brims, reflections and printhead occlusion. For each frame independently verify the current Device identity. Record e.g. `printmax watch observe ID --state printing --layer 13 --printer NAME --device-job TITLE --run RUN --photo PHOTO --visibility clear --clock HH:MM:SS --sign spaghetti`. Other signs are `detachment` and `nozzle-blob`. Use actual readings. On clockless Studio only, substitute `--live-motion` after directly seeing continuous live movement. No motion or stale clock means no intervention. Use `--stable` only after observing stable adhesion relative to the bed.
4. Only with effective opt-in and two confirmed frames, re-read Device immediately. Verify the exact printer, job, run, current layer, Printing state and unobscured Pause control. Exclude pending firmware or planned pauses, swaps, errors and dialogs. Run `printmax watch pause-check ID --printer NAME --device-job TITLE --run RUN --device-state printing --layer N --plate-relative --control-visible` only when each assertion is true. It consumes the one opportunity on eligibility. Never reuse a receipt. Only if eligible and everything remains unchanged, press Pause once immediately through computer use. A blocked or ambiguous click consumes the attempt too.
5. If Studio offers Resume while still reporting Printing, record `--state unknown`, alert immediately and recheck in five seconds. A parked head alone cannot confirm Paused. Keep watching without a second click. Read Device again within seconds. Record the same three verified identity fields with `watch observe ID --state paused --layer N` only after seeing Paused. Report the sign, photo, layer and verified or uncertain outcome immediately. Never repeat the click, resume, cancel or dismiss a dialog. If blocked, uncertain or observe-only, alert immediately and keep watching. Keep the schedule enabled through an incident. If timing or access prevents a check, report the coverage gap.

## Driving Bambu Studio

Learned on two real runs (2026-11-25: Codex on macOS, Bambu Studio 2.9.1 and 2.9.2, an A1).

- **Bind the app by bundle id:** `const studio = await cua.getApp('com.bambulab.bambu-studio')`. The display name returns "Invalid app", and the call needs `await`.
- **One instance only.** Before the first check, make sure exactly one Bambu Studio is running and no Bambu Studio installer disk image is mounted: `pgrep -x BambuStudio` prints one line, and `ls /Volumes` shows no Bambu Studio volume. With two, the tool attaches to the wrong window. Tell the user; do not quit either one yourself.
- **Clicks on the top bar do not work.** The Prepare, Preview and Device tabs sit in the window's top bar. A click there is either ignored or returns "noWindowsAvailable". Clicks inside the page and inside dialogs work; use the screenshot's own pixel coordinates, not half scale.
- **A click that reports success may have done nothing.** Take a screenshot after every click and check that the screen changed before going on.
- **Tool faults are not printer faults.** "Computer Use server error -10005: noWindowsAvailable" away from the top bar, and "Invalid app", come from the computer-use helper. Retry twice, a few seconds apart. If it still fails, stop clicking, tell the user the helper needs restarting, and report whatever a camera can still show.
- **Confirm it is the right print.** Give the printer's name and the job's name in the first report.

## Choose one camera

On macOS run `printmax watch preference`. Honour an explicit request first. If no choice is saved, offer once during setup, “I’ll use Bambu Studio’s camera. Do you also own a Tapo you’d prefer to use instead?” Proceed with Studio if there is no answer. Only remember an explicit preference with `printmax watch preference studio` or `printmax watch preference tapo`. Use `reset` to forget it. Never start both cameras. If playback fails, offer the alternative before switching.

Pass `--studio` or `--tapo` explicitly for the chosen app. A bare start on macOS uses the saved choice, otherwise preserves an existing configured stream and defaults to Studio when no stream is configured. Use `--stream` for a configured stream or `start --manual` to archive camera-only files supplied at inspection. A running watch keeps its original source.

## Bambu Studio camera on a Mac

When the owner asks for the slicer or printer camera, use Studio first. Skip Tapo and stream discovery. Keep one visible Bambu Studio window on Device, with the right printer selected and video playing. Confirm movement before starting. Follow the Play retry limit under Getting a picture. The recorder cannot start playback or identify the printer by itself.

- Run `printmax watch studio` to check window availability. This does not save a frame or check playback.
- For one photo use `printmax watch check --studio`. For a recording use `printmax watch start --studio` with the active `--job JOB_ID` if tracked. The picker and optional `--crop` use the same coordinates and macOS permissions as Tapo. Select only the video inside Device, excluding controls and printer details.
- Run `printmax watch check ID` immediately and inspect the crop. Use the same ID for subsequent checks, status, reselect and finish. Compare frames and live Device progress separately. Studio frames have no verified camera clock. Repeated images, obscured parts and a stale feed limit what can be concluded.
- Keep Device open and the Mac awake. End recording before changing tabs, printers or layouts. Another page or dialog could occupy the crop. Scene checks can miss overlays. A blank or missing feed is a monitoring gap. Report it and check playback again before continuing. Never silently change cameras.

## Tapo Live View on a Mac

If the owner requests Tapo or has no configured stream and uses the Tapo app, use this path first. It requires macOS 14+, Swift command line tools, and Screen Recording access for the host running Print Max. It uses the signed-in app. Skip RTSP discovery, camera account setup and password requests. Sending alone never starts recording.

1. Confirm the right printer and camera. Reuse the already playing Live View without clicking inside Tapo. If no view is open, see “Getting a picture”. Leave one Tapo window visible, unminimized and on that camera. Do not navigate elsewhere inside Tapo during the watch. Run `printmax watch tapo` for an availability check and window dimensions. This command does not take a picture or verify that video is playing.
2. For an ongoing watch use `printmax watch start --tapo`, adding `--job JOB_ID` for an active tracked print. For just one photo use `printmax watch check --tapo`. Both open a local selection overlay. Tell the owner to drag around the printer video once, excluding controls and unrelated areas. Esc cancels. The picker times out after 90 seconds. If you can already identify the precise camera bounds from current app evidence, append `--crop X,Y,WIDTH,HEIGHT` in window-relative logical points from the upper left. Do not guess coordinates or use Retina screenshot pixels directly.
3. Immediately use `printmax watch check ID` for a new watch and inspect the saved photo for the right camera, framing and freshness. Pass the ID through every check. The timer uses the same crop without raising Tapo, selecting another camera, recording audio or capturing the desktop. Keep the Mac awake. If the app stops streaming, report that the view is unavailable.
4. Check `health`, `missed` and any `capture_error` in `printmax watch status ID`. Blank frames, major changes from the selected scene and a hidden, resized or replaced window can cause a miss. If the app has timed out, reopen the same Live View. Use `printmax watch reselect ID` to rebind a changed window during an open watch. Inspect the new frame. Camera identity cannot be established by image similarity alone. Lighting and print growth can trigger a false rejection, and small overlays can escape detection.
5. If Screen Recording permission is missing, tell the owner which access is needed. Never accept system prompts. When capture cannot be used, fall back to inspecting the app visually or the Device camera. Explain gaps in the recording.

The capture helper checks for a running `/Wrapper/Tapo.app` process before resolving a single window. On inspection photos, local macOS Vision looks for one readable clock in the crop. Include the overlay if possible. `camera_clock` compares the overlay with capture time within 90 seconds. A date is checked when readable. A time alone cannot rule out an old recording. Confirm motion and the camera identity separately. If the clock is absent, wrong or frozen, report limited evidence. Only the selected camera crop is saved.

## Photos and timelapse

Archive a fresh camera photo at every inspection by default. Respect requests for no recording or a shorter duration. Keep the archive private. Never record the desktop, a whole app window, credentials or unrelated footage. These commands run locally. If `printmax` is unavailable, substitute `python3 <this skill's folder>/scripts/watch.py` for `printmax watch`.

- **Single check** — Run `printmax watch check` without an ID. This saves a timestamped photo without starting a timer.
- **Ongoing watch** — After confirming the print and before the first inspection, run `printmax watch start --job JOB_ID` for an active tracked job. Omit `--job JOB_ID` for a print started elsewhere. Keep the returned ID across all checks and handoffs. Start once. Use `--minutes N` to bound a time-limited watch. Tell the owner in the first report what is being saved.
- **At each inspection** — Run `printmax watch check ID` and look at the returned photo. For further useful pictures, repeat with the same ID. Every successful check saves a separate image with the UTC capture time in its filename. An earlier frame is for comparison only. If the job changes, end this watch before taking pictures of another job.
- **Between inspections** — With a selected Studio or Tapo view, or a configured room stream with ffmpeg, the local timer takes its own frame immediately and every 30 seconds, independent of the AI check schedule. Use `--interval SECONDS` to change the cadence or `--checks-only` for inspection photos alone. Timer frames receive no automatic AI inspection. For an app without automatic capture, save the camera-only crop at each inspection with `printmax watch check ID --image CAMERA.png`. Omit ID for a single check. If unable to save a camera-only image, say so and continue the visual check. Never substitute a screenshot of the desktop.
- **During troubleshooting** — Use `printmax watch status ID` to check the latest photo, missed count and timer. Three byte-identical photos in a row flag `possibly-frozen`. Confirm movement in Live View before giving a fresh visual verdict. A static scene can also repeat. Report gaps or a stopped timer. The timer ends after 20 minutes without a recorded observation, or at the requested time limit, and builds a partial movie. A checks-only session needs an explicit finish. If a timer stopped unexpectedly, confirm the same print is still active before restarting it. For an untracked print, finish the old ID and start a fresh recording.
- **At every exit** — Take one last inspection photo while the job is still in view. If Device reports the actual printing duration for this run, pass it as `--hours` in decimal hours to printmax finish. Never use the slicer prediction or monitoring duration. Report any due maintenance reminders separately from print success. For an actual tracked job outcome, `printmax finish JOB_ID finished|failed|stopped` finalizes its recording automatically. Otherwise run `printmax watch finish ID` to end only the recording. Do this also on owner cancellation, handoff failure, time limit or inability to continue. Never mark a running print finished because watching ended. Include the movie link, archive path, frame count and any gaps in the final report.

The local archive lives under `~/.3d-print-max/watches/ID/` or the configured Print Max home. Originals stay there outside the rolling snapshot cache until the owner removes them. At 30 seconds there are about 120 timer photos per hour. Capture pauses below 512 MiB of free space. With ffmpeg installed, two or more images produce a silent H.264 MP4 in capture order. Very short clips play more slowly. For one frame, link the photo. If encoding fails, fix the encoder or free space and retry `printmax watch finish ID`. This leaves the print log untouched.

## One check

1. Bring Bambu Studio to the front. If it is not running, say so and ask before opening it.
2. The Device tab has to be showing. Bambu Studio switches to it by itself when a print is sent. If another tab is showing, ask the owner to click Device once; your click on it will probably fail.
3. Read the Device tab:

| Reading | Where |
|---|---|
| State, job name, percent, layer x of y, time left | under "Printing Progress" |
| Nozzle and bed, current and target | the two icon rows under "Control" |
| Warnings and errors | behind the "Assistant (HMS)" badge. The text is in the accessibility tree, so it can be read without opening it. Copy it exactly |

   Read the temperatures two ways on every check, from the accessibility text and from the screenshot: the accessibility text sometimes holds only the targets. When a dialog covers the page, read the accessibility text and leave the dialog alone.
4. Save and inspect a fresh photo as described above. Use the fallback cameras below if needed.
5. Compare the picture with the failure list and give a verdict.

What the Device tab shows at different moments:

- **Before the first layer:** "Changing filament" or the name of a calibration step, with the layer at 0. The nozzle target can read 220 while the filament loads even when the job prints at 190, because the start routine flushes hotter. Both are normal.
- **A planned pause:** "Task paused due to the pause command added to the file", with a code such as [0300-8013 ...], in a dialog over the page.
- **Done:** "Finished", 100%, "-0min".
- **A temperature that looks wrong:** read it again two minutes later, both ways, before treating it as a problem. On one real print a single check read 146 / 90 mid-print; two minutes later it was 190 / 190 and stayed there.

## Getting a picture

For a Studio or Tapo watch use the requested app path above. Otherwise run `camera.py status` to distinguish app monitoring history, configuration errors and missing ffmpeg. A previous Live View check does not establish a configured RTSP stream. Snapshot tries Tapo stream 2 if stream 1 fails without an authentication error. Record `printmax event JOB_ID camera-failed` for a failed attempt. Use the first of these that gives a fresh clear frame.

1. **A second camera read by script, if one is set up.** `python3 <this skill's folder>/scripts/camera.py status` says whether one is. Use the watch check command above for the archive. The standalone `camera.py snapshot` has a separate rolling cache. Open the image and look at it. This needs no clicking, so prefer it.
2. **The camera's own app,** through computer use. This worked with the Tapo app:
   - Bind it by the path of the running app. `pgrep -lf Tapo` prints a path ending in `/Wrapper/Tapo.app`; use that. The bundle id `com.tplink.tapo` is ambiguous, and `/Applications/Tapo.app` is not the running app.
   - If already playing, leave it alone. Otherwise open the picture with the accessibility action on the camera's element: `performSecondaryAction(<camera element>, 'Live View')`.
   - Click nothing else in that app.
3. **Bambu Studio's camera** on the Device tab. Press Play, wait 5 seconds, take a screenshot. If the picture is still blurred behind the Play button, press once more and wait 10 seconds. After two tries, give up on it. It has not gone live in any real run yet.

If none gives a clear frame, the verdict is **could not see**. Never judge a print from a blurred, frozen or black frame.

A room camera sits further back than the printer's own, so it shows only the big failures: spaghetti, a part knocked loose, a blob on the nozzle, and whether the plate is clear. It cannot show a first layer, stringing or fine detail; say so. The print head hides a small part in most frames, so take 4 to 6 frames a few seconds apart (repeat `printmax watch check ID` during a watch) and use the ones where the part is visible. Say which camera the picture came from.

If the owner wants an alternative stream and no second camera is set up, tell the user once that they can add one. They run this themselves in a terminal, because it asks for the camera's username and password:

```
python3 <this skill's folder>/scripts/camera.py setup
```

It needs `ffmpeg` (`brew install ffmpeg`). A Tapo camera first needs a Camera Account, created in the Tapo app under the camera's Advanced Settings.

## What a failure looks like

| Sign | What you would see |
|---|---|
| Spaghetti | Loose strands or a tangle where a solid part should be; the nozzle laying plastic in mid-air |
| Part came loose | The part is tilted, has moved from where it was in the previous frame, or is gone from the bed |
| Nozzle blob | A lump of plastic wrapped around the nozzle or the hotend |
| Layer shift | The top of the part is offset sideways from the bottom, like a step |
| Lifted corner | A corner or edge curling up off the bed |
| Nothing printing | The layer count climbs between checks but the part is no taller |
| Bad first layer | On layers 1 and 2: gaps between lines, lines dragged around, bare patches |

When the verdict is **failing** or **worth a look** and `print-guide` is installed beside this skill, look the sign up for its likely causes: `python3 <this skill's folder>/../print-guide/scripts/guide.py search SIGN --table problems`.

These are normal and are not failures: the prime tower beside the part, support material under overhangs, the purge pile at the side, a skirt or brim, and the thin wipe line at the front of the bed.

On an A1 or A1 mini the bed itself slides back and forth, so the part sits in a different place in every frame. Judge whether the part moved relative to the bed, not relative to the picture. Take a second frame a few seconds later before calling anything a failure.

## Planned pauses

Some jobs pause on purpose: to drop in a magnet or a nut, or to swap a colour. If the user told you about one and the print pauses at that layer, report it as expected: "paused at layer 31 for the magnets, as planned". Never press Resume; the user does that. Check again every three minutes. When Device first confirms printing has resumed, take a fresh look within five seconds. Check the new extrusion and adhesion. Return to minute checks until stable. After an hour paused, report the timeout and the pending action.

A pause at any other layer, or one the user did not mention, is **worth a look**.

## Record each observation

If the Device accessibility tree disappears, inspect a current screenshot of the Studio dialog. Read the warning without dismissing it. A programmed pause needs a matching known layer and clear pause evidence. Record `--source dialog` only after reading it. Use `--state warning` for unresolved warnings and `--state unknown --source unavailable` for unreadable status. Never infer a pause from a missing tree.

After `watch check`, use the returned photo path and the matching Device state. Supply planned pause layers from the brief or verified slice on the first observation. Repeat the flag for each pause. The watch remembers them. These examples show separate observations.

```sh
printmax watch observe ID --state printing --layer 2 --total 702 --pause-layer 31 --photo PHOTO --visibility obstructed
printmax watch observe ID --state paused --layer 31 --source dialog
printmax watch observe ID --state printing --layer 695 --remaining 50
printmax watch observe ID --state finished --layer 702
```

Use `--clock HH:MM:SS` or an ISO timestamp only when read directly from that inspection photo. Use `--visibility obstructed` when the head blocks the part. Report “the printhead hides the first layer, adhesion unverified” even when Device readings look normal. Use `clear` only when the relevant area is visible. Keep appearance, adhesion and physical fit separate.

`observe` records the supplied evidence locally in `observations.jsonl`. Use `next_check_seconds` to schedule the next agent check. The command never reads the printer by itself. A confirmed terminal state ends the recording and attempts the movie. Last layer alone cannot end a watch. Record the actual outcome separately with `printmax finish`. An unexpected pause needs an immediate alert and continued checks. The one-hour planned pause or swap timeout still applies.

## Report

For repeat work, distinguish runtime and material actually consumed from slicer estimates. Reconcile [shop records](../print-send/SHOP.md) once per confirmed job, including failures, when the owner supplies usage. Keep observed functional outcomes in `printmax trial`. A camera cannot weigh filament or confirm a physical fit.

Run `printmax watch report ID` at handoff. For a finished tracked job use `printmax report JOB_ID` to combine that evidence with materials and updated owner feedback. Show the last visible layer and time, verified selected photos, number of visible and limited checks, missed captures, overdue checks and any pending action. Use the local timelapse link where available. Describe any unverified frames as unavailable. Pair this with the Studio estimates, material cost when provided, and outstanding physical checks from `printmax finish JOB_ID finished` only once Device confirms that outcome.

Device Finished means physical yield unknown, even at the final layer. Reserve `ok` for owner-confirmed usable output. At completion, use the [physical review guide](../print-send/LEARNING.md). Ask the owner for the relevant cooled-part checks from `printmax review JOB_ID`. An already logged job can be found with `printmax learn`. Keep print completion and functional outcome separate. When the owner reports a measured result, [record the trial](../print-guide/PLANNING.md) against the actual slice and setup. Never turn camera evidence alone into a fit, seal, strength or durability pass.

Keep it to a few lines:

```
A1 "printer name", printing "job name": 42%, layer 96 of 228, 1h 05m left. Nozzle 220/220, bed 65/65. No warnings.
Room camera: looks fine. Part is upright with clean walls, no strands. Too far back to judge fine detail.
```

Use one of four verdicts:

- **looks fine**
- **worth a look**: say what, and why you are unsure
- **failing**: say which sign, and where in the frame
- **could not see**: give the Device readings and say plainly that the part was not checked

For a one-off check, include the useful camera crop when available. For an ongoing watch, follow the notification rules below. Always flag a suspected failure immediately.

## Watching over time

Read `printmax watch updates`. The owner can save a preference with `printmax watch updates quiet`, `smart` or `detailed`. A requested `watch start --updates MODE` overrides the job choice for this run. The job choice overrides the saved default. None changes inspection frequency, grants camera access or authorizes Pause.

- **Smart** is the default. Show the first visible check, observed adhesion, progress milestones (25%, 50%, 75%, 95%), pauses, resumed printing, visibility recovery, concerns and completion.
- **Quiet** keeps alerts, the return to printing and completion. Always acknowledge startup and identify the printer and job.
- **Detailed** includes every recorded inspection.

Use `notify` and `photo_to_show` from `observe`. Reuse that inspected crop when helpful. Keep all other frames local. A 30-second archive never needs a model call per frame. Inspecting a picture can use image tokens, and a host may reprocess attachments. Never offer a token guarantee. A missed check, stale feed, lost recording, unexpected state or safety concern needs immediate reporting in every mode.

On a timer watch, the local recorder logs overdue checks after five seconds of grace and repeated capture problems to `alerts.jsonl`. It requests a desktop notification where supported. Delivery is unconfirmed. Check `watch status ID` for `coverage.alert`, `overdue_seconds` and `timer_running`. If coverage lapses, warn now and check the active run. A checks-only watch needs an independent scheduled agent. A sleeping computer or stopped recorder cannot alert you on its own.

Choose how to run the checks for the requested duration.

- **This thread has computer use:** loop here.
- **Only delegated runs have computer use:** chain single-check runs. Each run waits, checks once and returns its report; pass the watch ID and report on and start the next run. Keep the same recorder running across checks. Do not start one long delegated watch: its lines stay hidden until it ends.

Then:

- **Tall parts or previous adhesion trouble.** For a linked watch with `stability_watch`, check at least every five minutes after stable adhesion, every two minutes from halfway through the layers and every minute from 75% onward or when progress is unknown. Keep any faster checks. Compare the base to plate landmarks and look for rising corners, sway or a sideways shift. Record `--concern corner-lift`, `--concern sway` or `--concern shift` on a printing observation. Alert and recheck with a fresh frame in five seconds. A concern never authorizes a pause. Confirm actual detachment separately using the two-frame procedure.
- Follow `next_check_seconds`. Check every minute through layer 15 and until adhesion is visibly stable, every minute approaching a planned pause, every three minutes during it and every ten minutes during ordinary printing. Shorten checks near the finish using remaining seconds and the last layers. Layer speeds vary. Check sooner if progress accelerates.
- Wait with plain sleeps of 3 minutes or less, several in a row for a longer wait. One 9-minute sleep ended a run with a provider "400 Bad Request". Do not hold the screen in between.
- Record every check. When an update is due, send the verdict and the key observation. Report significant changes in full.
- **Failing:** raise the alarm with the picture. Follow the confirmed-failure procedure above.
- **Worth a look:** raise the alarm, check again within seconds, and keep watching.
- **Could not see,** three checks in a row: raise the alarm. A watch that cannot see is not a watch.
- Stop when the print reaches a verified terminal Device state; when a planned pause has lasted an hour; or when the time the user gave runs out. Say why you stopped, and say what the camera could not show, so the owner knows what to check by hand.
- For a tracked send, verify the matching job and record the actual outcome with `printmax finish JOB_ID finished|failed|stopped`. Use `printmax status --printer NAME` to recover the ID. For a legacy untracked print only, record how it ended with `python3 <this skill's folder>/../print-send/scripts/printlog.py finish --printer NAME --outcome finished|failed|stopped`.

**Raising the alarm.** A line in the middle of a long turn can go unseen. If you have a shell, also post a desktop notification:

```
osascript -e 'display notification "Looks like spaghetti at layer 40" with title "print-watch" sound name "Sosumi"'
```

If desktop notification fails, use the available immediate user alert channel and continue the watch. Never disable scheduled checks just to deliver an alert. A visual failure is not a terminal Device state.

## Limits

- Proven on real A1 prints (2026-11-25): loading this skill, Device readings through a whole print, recognising a planned pause and the finish, pictures through the Tapo app, and a watch run as a chain of single checks.
- The macOS picker, crop, independent capture and MP4 were tested on a synthetic window. Actual Tapo playback, protected video behaviour and app timeouts still need a live test.
- Not yet proven: `camera.py` against a real camera, Bambu Studio's own camera, live pause intervention, and whether the desktop notification appears (the command returned without an error). Report any step that did not work as described so the skill can be fixed.
- A camera check every few minutes misses things and sometimes sees problems that are not there. It does not make it safe to leave a printer unattended.
- The Mac must stay awake with Bambu Studio open.

## Native filament prompt

When Device explicitly requests filament removal, alert the owner immediately with the visible instruction, current layer, job ID and next spool. Record the actual route, for example `printmax watch observe ID --state paused --source dialog --layer 1 --swap 'External glow to AMS black'`. A layer number or error code alone cannot identify a swap. Treat an unrelated warning separately. Never click Continue or operate the printer.

Keep the pending action visible through missing observations. A confirmed return to printing clears it. On timeout, report that monitoring stopped, show the pending action and offer to continue. Once the owner confirms the same job is still running or waiting, use `printmax watch continue ID --same-job`. Check Device immediately. The original recording and history stay together. The previous time limit expires and regular inspection timeouts still apply.

## Related checks

For a loose or failed part, use [print-recover](../print-recover/SKILL.md) with the matching sliced export and current layer. Identify affected group members before discussing a skip. Leave that decision and action with the operator.

See [print-inventory](../print-inventory/SKILL.md) for tracked rolls. Finish the tracked job once. For a stopped job ask for a scale reading before reusing the roll.

For printer alerts, notify first and keep checks running. After immediate safety actions, follow [current warning guidance](../print-send/SKILL.md#when-a-printer-alert-appears). Give a model-specific official link, beginner steps and a way to verify the fix. Never interrupt a planned pause or dismiss a dialog to look up an alert.
