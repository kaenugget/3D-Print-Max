# Will the first line have anything under it?

An opening shaped like a smile closes in the middle first. That little piece can appear several layers before it joins the sides. A bridge needs something at both ends. A tree under a nearby foot cannot catch the middle of the smile.

## Check a plate

Export the final sliced plate from Bambu Studio. Select its actual plate number in a sliced 3MF. Use a new private output folder each time.

```sh
printmax support-check studio.gcode.3mf --plate 1 --out opening-review
printmax support-check studio.gcode.3mf --plate 1 --project working-copy.3mf --out support-trials
printmax support-check studio.gcode.3mf --compare revised.gcode.3mf --out compare-openings
```

Open `review.html` and show the local views. `checks.json` contains the selected plate, G-code hashes, checks, measured examples and trial settings. Exit 2 means a hold on the selected slice. Exit 1 means the command could not complete. The comparison has its own status. Neither an offline check nor a trial authorizes a send.

1. Find the reported layer in Studio Preview. Use the Z value as well as the layer number. Separate support layers can shift numbering.
2. Look at the centre of the crop from above. Orange marks material over air. Dark blue marks overlap with the previous model layer. Green marks overlap with nearby support. A little orange around an edge can be normal. Step down through the actual paths, then up to the next two layers. Check every copy and the reverse side.
3. For an isolated start, verify that support reaches that spot. For a bridge, follow the line all the way to both anchors. Look for a change of direction, a missing end or a long stretch that could sag. Check the exact span on a small section with the same orientation, filament, cooling and speed when uncertain.
4. Prefer a different orientation or a self-supporting shape where practical. For a cutout, compare local support painting with support allowed to start on the model. Check that a tool can reach the support and that removal won't damage the face or trap material inside. Keep intentionally clear moving gaps clear.
5. Apply the chosen correction on a copy, re-slice it in Studio and run [full preflight and visual approval](PREFLIGHT.md#before-presenting-a-send-summary) on that new export. The old hold remains on the old slice.

## How the comparison works

On a measured support hold, preflight automatically tries up to two different configurations in disposable project copies when the matching project passes the factory script audit and Studio is available. The first allows model contact. The next uses snug automatic supports at 50°. A tree trial is available if a recipe was already set. These are diagnostic settings, not material recommendations. The trial changes only support settings, including matching object overrides, removes stale slice data, then verifies the effective settings and hardware in a fresh CLI slice. If all supports were disabled it can enable them in the trial. On mixed plates it preserves explicit enable and disable choices. No trial overwrites the project or supplies the job for Send.

Compare matching starts by physical XY and Z, not by layer number. A missing match can mean a feature moved or disappeared. Inspect it in Studio. If an audit, schedule or recipe cannot be verified, inspect a new export separately with `--compare`. Check the selected slice's holds even if a trial improves it.

## What the check measures

- It reads labelled Bambu Studio G-code and slices stored in 3MF. It follows extruding G0/G1 paths and tessellated XY G2/G3 arcs, using the nominal line width. It excludes purge, prime tower, custom code, skirts and brims. It separates support from model paths at intervening heights.
- The grid pitch is at most 0.10 mm, finer for small nozzles. Every model layer is split into connected areas. A new area with no overlap with the previous model layer needs local support within the declared top gap. The percentage measures projected overlap, not strength. Zero is a floating island. Below 15% triggers additional review. More overlap alone does not prove adequate support.
- The checker also looks for disconnected support starts. It searches recent layers within one nozzle diameter for earlier support or within that distance plus the bottom gap for the model. The model check uses the previous model Z as its underside. Independent support heights are handled separately. The maximum supported top and bottom gap setting for this analysis is 0.5 mm.
- It follows walls, bottom surfaces, gap fill and labelled bridges along their extrusion direction. Unbacked runs on bridges are screened from the larger of 0.2 mm or 0.6 line widths, and other runs from the larger of 0.6 mm or two widths. The check looks for both ends and flags bends when path length exceeds the chord by more than the larger of 0.25 mm or 4% of path length. Spans over 10 mm require review. These thresholds are software review rules, not guaranteed printable limits.
- Counts cover the scan. Each group displays up to four example locations. Crops show nominal XY coverage and can clip long features. Inspect the full paths in Studio. Missing evidence, unsupported motion, invalid layer order or exceeded scan bounds means hold. Sequential, spiral and unusual variable-height jobs may need a different slice. Sub-grid details, deposition order within a layer, weak contact, sparse backing, physical sag, cooling, adhesion, removal and nozzle clearance still need judgment. False positives and missed defects are possible.

The send workflow binds the approved report to the exact project and exported plate. Reservation recomputes the support check and refuses missing, changed or held evidence. This protects the Print Max workflow. It cannot disable the Send button in Studio or control another assistant that ignores the skill.

## Review the underside

A straight bridge with two anchors can still leave loose strands under a drawer lip. Check the selected layer, one below and two above. Playback opens paused at the first marked example when starting from layer 1. Leave **Pause preview at marked layers** checked to stop at each marked layer until you press Play again. Select **Next flagged layer** to skip ahead. Use the location menu for other examples on the same layer. **Check layer below** keeps a dashed outline of the upcoming path so you can see what will hold it up. Return to the flagged layer to see the solid mark. Only the preview pauses.

The red circle marks a sampled location and the red line marks the sampled straight span. The selector shows examples, up to four per group. On large jobs where playback is unavailable use the report crops and Studio Preview.

Short anchored runs and sampled outer or overhang walls with only edge contact trigger `bridge-finish-review-required`. Edge contact means the centreline is over air while the nominal bead still overlaps backing for roughly two line widths on a segment. Short facets, unlabelled details and same-layer effects may escape this screen. The support report separates geometric backing from finish. Review every warning before sending. Never infer underside quality from a wide camera view.

1. Compare the affected face across rotations using `printmax layout front.stl --benchmark-a1 --out orientations` for a single A1 reference part. Preserve strength, joint geometry and face constraints. Factory trials rank stability, underside review, span, mass and time in that order.
2. On independent Studio copies, paint support under the affected lip or model an approved self-supporting chamfer outside the fitting envelope. Preserve the original. Supply those copies to compare fresh slices alongside automatic trials.

```sh
printmax support-check actual.gcode.3mf --project original.3mf --alternative painted.3mf --alternative chamfer.3mf --out lip-review
```

3. Compare settings, location, support removal and motion by hand after changes. A shorter span alone cannot prove fit or finish. If a visible face still needs to bridge, test the actual section or obtain explicit acceptance of the finish risk. Repeat preflight with the current `--review-key`, `--geometry`, `--function` and `--bridge-review` describing the observed location, corrective evidence and remaining risk. This note cannot waive missing anchors, unsupported starts or long bridges. A changed slice requires fresh evidence.

## Check the installed build

`printmax fleet` compares the running Python, Swift and Markdown sources across all detected assistant skill folders against the bundled checks fingerprint. Preflight and reservation run this local check automatically. `printmax fleet --online` reads only the public GitHub main fingerprint. Set `PRINTMAX_CHECK_MAIN=1` to require that lookup automatically at both stages. Network errors then block sending. No project data is uploaded. For offline parity pass another machine's trusted running digest to `printmax fleet --expect SHA256`.

From the same trusted checkout on each machine run `python3 printmax install codex --update --dry-run`, then repeat without `--dry-run` for managed copies. Include other installed clients as needed. Back up legacy folders before replacing them. Update linked checkouts at their source. Verify the active copy and restart the assistant. This check cannot force an older assistant to run a new command.

## Can the support come out?

Every final Studio support check screens sampled support and interface deposits, including ordinary decorative models. For mouths, holes, recessed sockets, horns or thin teeth, name the features in preflight --intent. Show the owner the marked layer and the full removal route. A roof with good backing can still trap supports.

1. Inspect Studio by feature and filament. Compare the recorded model, support body and interface tools with the intended project filaments and physical slots. T0 is project filament 1. Check swaps and flushing. A different interface material can still lock around a feature. Never carry a mixed-material zero-gap setting into an all-PLA trial without rechecking the profile and testing release.
2. Inspect each flagged location at actual size. Check jaw access, space to grip, whether broken pieces fit through the opening and nearby thin details. If uncertain, stop. Test a true-scale cutout preserving the opening and surrounding geometry.
3. Compare a rotated or split copy, or paint a local support blocker in Studio. Export the revised plate and use support-check --compare. Inspect both bridge anchors, the longest span, the underside finish and every unsupported start. Keep supports where removing them creates an unsafe span. Re-run the full preflight on the selected revision.
4. For a reviewable warning use the fresh --review-key, --geometry, --function and --removal-review with the actual tools, approach, exit path and fragile features checked. Never dismiss an inaccessible support with a note. A tool mismatch or incomplete scan needs a corrected or smaller plate. A review cannot override those holds.
5. After cooling, record printmax review JOB --check supports=pass (or mixed, fail, unknown) and --note with the release effort and damage. Reuse the case name. Prior problems trigger review when supports return.

The scan takes up to 16 segment centres per layer. It looks for straight 2 mm square tool and 4 mm square pull corridors along six axes through deposited model paths, grouped in half-mm Y and Z bins. These are screening sizes, not measured tool or fragment dimensions. Thin nearby X runs are damage candidates. Sampling can miss small islands. Coarse bins can overstate obstacles. Flexible supports, angled exits, grip, purge effectiveness, actual spools and adhesion need independent checks. Results never guarantee removal.
