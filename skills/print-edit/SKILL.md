---
name: print-edit
description: Inspect or repair meshes, generate coupons and mating features, trace a measured flat part from a photo, optimise orientations and plate layouts, or edit Bambu Studio projects with receipts.
---

# print-edit

For rails, retainers and any handed part, [verify direction against the original mate](../print-fit/HANDEDNESS.md). Preserve the fixed frame, use rotations and translations only and check every feature against the final Studio slice with `--mate` and `--handed-spec`. Hold before requesting a go if you cannot prove the intended side.

For [mixed plates across chats](../print-send/SHOP.md#one-plate-assembled-from-several-chats), check `printmax shop runs PRINTER` first. Only the sending chat logs the final sliced plate, with one verified --run and repeated --source labels at activation. Other chats reuse the same job ID. Count time, filament and waste once per physical run. Never resend based on a missing record alone.


For any opening, raised detail or newly appearing feature, locate its first extrusion in the sliced plate. Run the [layer support check](../print-send/SUPPORTS.md) on the export. Compare the flagged XY and height in Preview before and after a fix. Include the centre of each curved cutout, even if the legs or another copy have supports. If held, check orientation, local support painting and removal access on a copy. Re-slice and hand the actual export back to full preflight.

Use [the actual printer and nozzle](../print-guide/PRINTERS.md) for dimensions, orientation, layout, narrow strokes and slicing. Carry the existing 3MF setup through review. Resolve mismatches with the owner before changing it.

For an existing project, use `printmax memory --hardware LABEL` to recover the owner's measured dimensions or `printmax memory --case NAME` for prior results. Verify a matching setup before reusing either.

For a functional or cosmetic change [check access and compare orientations](DESIGN_CHECKS.md) before slicing. Preserve connector roots in test cuts. For flat artwork [compare regions](../print-send/PROOF.md) with the original design and verify both spool assignment and colour thickness on the corrected slice.

Before calling your work ready, reopen the saved copy, compare protected geometry and assignment with the original, slice it and inspect the critical features against the owner's request. Carry `--generated --intent "GOAL"` and the relevant probes into [preflight](../print-send/PREFLIGHT.md#review-the-saved-design). Keep missing evidence explicit. For a known settings regression, use [one correction on a copy](../print-send/PREFLIGHT.md#correct-a-copy) and verify the new slice.

When a user proposes a fix, check the symptom first. For washed-out artwork, [inspect the sliced tool and thickness](../print-guide/PLANNING.md#check-the-agents-work) before adding material. Show the cause, the smallest change and the result of checking the revised slice.

Before every slice inspect the main visible face, thin strokes and openings, support access and seams. Read the automatic `cosmetic_review` in `prepare` or run `printmax surface MODEL`, then [prepare a finish trial](../print-guide/FINISHING.md#before-slicing) only when requested. Use `--show-face` if known. For a confirmed active roll with owner-approved finish tests, pass `--spool NAME` on new mesh trials and review [what was reused](../print-guide/FINISHING.md#remember-a-finish). Leave fuzzy skin opt-in. Keep seam painting and adaptive layers as explicit Studio steps. Preserve existing 3MF assignments.

Use `printmax prepare MODEL.stl --material pla --out NEW_FOLDER` for a review copy. Keep existing 3MF assignments with `printmax prepare MODEL.3mf --share --out NEW_FOLDER`. Check `review.json` for holds. Review the geometry-only copy separately for rights, names, paint and colours. Keep the local project private.

For inlays run `printmax pieces MODEL --out NEW_FOLDER` on both the insert and housing. Match the numbered XY outlines in `pieces.svg` with the bounds in `report.json`. Inspect detached loops, internal shells and mating recesses before joining anything. Compare overhangs with actual bridge layers even if Studio reports no warnings.

For print-in-place assemblies keep the moving shells together at their original offsets. Avoid union, independent arrangement and blanket support or brim fixes. [Check travel and sliced clearances](../print-fit/PRINT_IN_PLACE.md) after each change, including scaling.

Use the [workshop](WORKSHOP.md) for `printmax analyze` on functional meshes, `calibrate` for colour, fit, thread and snap coupons, `trace` for measured flat silhouettes, `assemble` for hardware or modular joints and `layout` for orientation, supports and grouped plates. Use the workshop's new-folder outputs. Check any lost slicer metadata and re-slice before sending. Keep the original and confirm physical measurements independently.

Edits to a slicer project fail quietly: the slice succeeds and the file opens, but the layer height, the prime tower or a designer's per-part setting changed along the way. And downloaded or generated models often carry hidden mesh defects, unprintable thin walls, steep overhangs, or Bambu printer lock-in. This skill checks, highlights, repairs, edits, exports generic 3MFs, and produces a verifiable receipt before filament is spent.

Before slicing for an owner, use [preflight](../print-send/PREFLIGHT.md) to match the installed filament and preserve existing Studio work. Keep the input intact. Check the revised project against the actual Studio export before sending. For functional features run `printmax fit` on the final slice and flag any coupon that changes stiffness. For bed-contact concerns run `check --slice` on the configured project, with `--material`, `--plate-type` and `--adhesion` when known. Reassess after a brim change and visually inspect first-layer coverage. The contact percentage uses the whole XY bounding box, so review disconnected parts separately.

Core editing commands run through one script with no Python dependencies beyond the standard library. Slicing uses the installed Bambu Studio in a throwaway data directory; mesh diagnostics, visual error highlighting, repairs and mesh edits use headless Blender (`blender --background --factory-startup`) when installed.

```
# Slicer project inspection, editing & receipts
python3 <this skill's folder>/scripts/printedit.py inspect PROJECT.3mf
python3 <this skill's folder>/scripts/printedit.py set IN.3mf OUT.3mf --part 'REGEX' key=value ...
python3 <this skill's folder>/scripts/printedit.py receipt BEFORE.3mf AFTER.3mf --slice --allow 'GLOB' ...

# Printer-independent generic 3MF export (for sharing / uploading without printer lock-in)
python3 <this skill's folder>/scripts/printedit.py export-generic IN.3mf OUT.3mf [--flatten]

# Model printability check & color-coded error highlight render
python3 <this skill's folder>/scripts/printedit.py check MODEL.(3mf|stl|obj) [--nozzle 0.4] [--overhang 45] [--slice] [--render OUT.png]

# Mesh repair (never overwrites input; prints before/after receipt)
python3 <this skill's folder>/scripts/printedit.py repair IN OUT --fix-all [--auto-orient] [--solidify MM] [--remesh MM] [--render OUT.png]

# Direct CAD-style geometry edits on .3mf / .stl / .obj
python3 <this skill's folder>/scripts/printedit.py edit-mesh IN OUT [--scale F | --size-x MM] [--offset-xy MM] [--flatten-bottom MM] [--cut-z MM --keep top|bottom] [--add-hole X,Y,Z,DIA,DEPTH[,AXIS]] [--add-box-cut X,Y,Z,W,D,H] [--add-boss X,Y,Z,DIA,HEIGHT[,AXIS]]

# Edit journal + visual story (each step, who did it, the model morphing between steps)
python3 <this skill's folder>/scripts/printedit.py snap JOURNAL_DIR [MODEL] --by NAME --note "what changed and why"
python3 <this skill's folder>/scripts/printedit.py story JOURNAL_DIR [--serve] [--open]

# Parametric CAD source edits (.scad, CadQuery / build123d / Blender .py)
python3 <this skill's folder>/scripts/printedit.py cad inspect PART.(scad|py)
python3 <this skill's folder>/scripts/printedit.py cad set IN OUT param=value ... [--export OUT.(stl|3mf)] [--check] [--render OUT.png]
```

Set `BAMBU_STUDIO_BIN` or `BLENDER_BIN` if either app is not at its default macOS path.

## Enclosed pockets

Check `nested_shell_review` before proposing a normal repair. A closed inward shell within the same mesh may be a deliberate void. Verify the pocket, last open layer, insertion pause and roof in Preview. A press-fit seat can remain open. Confirm the intended retention method first.

The Blender check tests same-object shell bounds, surface overlap and ray parity in three directions from up to three points. It expects consistent closed surfaces. Touching bounds, ambiguous probes or more than 512 shells can require manual inspection. It cannot certify intent, self-intersection freedom, separate modifier objects or functional fit. Automatic normal, hole, remesh and solidify repairs stop on nested or uncertain targets.

## Workflow

Read the [print plan](../print-guide/PLANNING.md) when changing a functional part. Preserve the original, identify the mating faces and protect their dimensions through edits. Use `printmax gauge` for vertical bore trials. Preserve spring length, roots and surrounding walls in flex samples. Check actual filament paths for thin artwork and features after edits.

1. **Inspect or check first.** Run `inspect` for Bambu project structure and `check` (with `--render OUT.png` when visual inspection helps) to detect non-manifold edges/holes, inverted normals, floating islands, steep overhangs, thin walls below nozzle width, tiny bed-contact area, and slicer warnings (`--slice`).
2. **Pick the right fix layer:**
   - **Slicer settings (`set`)**: steep overhangs → apply `"Everyday tree supports"`; single-perimeter thin walls → `wall_generator=arachne`; for a bed-contact warning check footprint, contact fraction, height, material, plate and existing brim together. If needed, trial a brim and recheck the sliced footprint.
   - **Mesh repair (`repair`)**: open holes, inverted normals, off-bed Z (`--fix-all`), poor orientation (`--auto-orient`), paper-thin shells (`--solidify MM`), or severe self-intersections (`--remesh MM`).
   - **A large solid shape (`bulky_solid`)**: a question, not an error. Compare it with the purpose brief (`guide.py purpose WORDS`). Keep the bulk when mass, compression or wear is the job (weighted base, doorstop, vise jaws), and offer a ballast pocket as the cheaper way to get weight. Otherwise hollow it: a 2–4 mm shell with ribs or a honeycomb underneath, using the purpose's walls and infill. Show the grams before and after.
   - **Direct CAD-style mesh edit (`edit-mesh`)**: resize, adjust XY clearances (`--offset-xy -0.15`), flatten a rounded bottom (`--flatten-bottom`), split a tall model (`--cut-z`), or boolean-cut/add holes, pockets and bosses.
   - **Parametric CAD source edit (`cad set`)**: when `.scad` or `.py` (CadQuery, build123d, Blender Python) source exists, edit parameters cleanly there, rebuild with `--export`, and re-verify with `--check`.
3. **Never overwrite the input.** Every editing/repair/export command writes a new file and prints a before/after receipt.
4. **Show the receipt and diagnostic render to the user**, including anything outside scope or remaining findings. Do not summarise warnings away.
5. **For sharing or uploading without printer lock-in**, run `export-generic IN.3mf OUT.3mf`. It strips all Bambu `Metadata/*` (printer, filament, process, plate layout, G-code, thumbnails), preserves human-readable part names and standard 3MF `<basematerials>` colors, and strips Bambu `paint_*` triangle attributes. Add `--flatten` for a single Core-only `3D/3dmodel.model` with maximum slicer compatibility.
6. **Never start a print.** Hand the file over; `print-send` handles sending.

## Edit journal and story viewer

Let the owner watch the model change, and see which agent changed what. Use one journal per project, for example `~/.3d-print-max/journals/<project>`.

- **Turn it on for the whole run.** Set `PRINTMAX_JOURNAL=<dir>`, and give each subagent its own `PRINTMAX_AGENT=<role>` (designer, reviewer, repairer, cad-editor and so on). Then `repair`, `edit-mesh`, `cad set --export`, `set` and `check` record a step on their own, with the receipt, the findings and the mesh. `--journal DIR --by NAME` does the same for one command. Parallel subagents can share a journal; writes are locked.
- **Changes made with other tools** (Blender MCP, CadQuery, OpenSCAD, a hand-edited file): export the model and run `snap JOURNAL_DIR MODEL --by NAME --note "..."`. Without a model, `snap` records a note, such as a review verdict. Give each exported file its own name so earlier steps keep their source.
- **From Blender MCP**, run this inside Blender after each change:
  ```python
  import bpy, subprocess, time
  path = f"/tmp/pm-step-{int(time.time())}.stl"
  bpy.ops.wm.stl_export(filepath=path)
  subprocess.run(["python3", "<this skill's folder>/scripts/printedit.py", "snap", "<JOURNAL_DIR>", path, "--by", "blender-mcp", "--note", "what changed"])
  ```
  The owner can also watch Blender's own window live; the journal adds the record, the change heat map and the playback.
- **Show it.** `story JOURNAL_DIR --serve --open` serves the viewer on localhost; new steps morph in by themselves while the agents work (Ctrl-C stops it). Run it in the background and leave it running for the session. Without `--serve`, `JOURNAL_DIR/story.html` is a single file to open or send, rebuilt after every step. It needs internet once to load three.js.
- **What the viewer shows:** a step list with each agent's colour, note, size, volume, approximate grams, findings and receipt. There is a 3D view you can orbit; scrubbing the slider morphs each step out of the previous shape. "Show changes" colours what moved, from grey (unchanged) through amber to red, and "Ghost previous" overlays the earlier shape. Play runs the whole story, Record saves it as a video, and `story.html#s=3.5` opens halfway between steps 3 and 4.
- Very dense meshes are thinned to about 150k triangles for viewing only; the files are untouched.

## Diagnostic render legend (`check --render OUT.png`)

Renders a 2×2 contact sheet (Front Iso, Back Iso, Underside, Top) with faces color-coded by highest-severity issue:

| Color | Meaning |
|---|---|
| Light gray | Clean printable geometry |
| Red | Non-manifold edges, open holes, or inverted normals |
| Cyan | Floating shells above the bed with no solid underneath |
| Magenta | Thin walls (`< nozzle` critical or `< 2× nozzle` warning) |
| Orange | Steep overhangs (`> overhang` threshold, default 45°) |

## Change paths

`--allow` takes shell-style globs over these paths. Repeat the flag for several.

| Path | Meaning |
|---|---|
| `machine/<key>` | printer preset values, including `printer_model` |
| `filament/<key>` | filament preset values, colours and types |
| `process/<key>` | print settings such as `layer_height`, `wall_loops`, `enable_prime_tower` |
| `object/<object>/<key>` | per-object overrides, plus `plate` and `placement` |
| `part/<object>/<part>/<key>` | per-part overrides, plus `subtype` and `exists` |
| `plates/count` | number of plates |

Example: fuzzy skin on one part only.

```
printedit.py set cottage.3mf cottage-fuzzy.3mf --part 'roof snow' fuzzy_skin=external fuzzy_skin_thickness=0.2
printedit.py receipt cottage.3mf cottage-fuzzy.3mf --slice --allow 'part/*/*roof snow*/fuzzy_skin*'
```

## Setting names

`set` accepts Bambu Studio's own setting keys and rejects anything the project does not know. Common per-part keys:

- `extruder`: filament slot, counted from 1
- `fuzzy_skin`: `none`, `external`, `all`, `allwalls`; with `fuzzy_skin_thickness` (0 to 1 mm) and `fuzzy_skin_point_distance` (0 to 5 mm)
- `wall_loops`, `sparse_infill_density`, `sparse_infill_pattern`, `top_shell_layers`, `bottom_shell_layers`
- `enable_support`, `brim_type`, `seam_position`

For which setting to change and by how much, look it up in the `print-guide` skill before editing. Its tables use the same setting names, and its presets (the user's usual supports, fuzzy skin textures) can be passed straight to `set`: `$(python3 <print-guide folder>/scripts/guide.py preset args NAME)`. Supports go on an object (`--object`); fuzzy skin can go on one part (`--part`).

## Known limits

- **Changing printer or material is not automated yet.** Bambu Studio's command line can load other presets, but on a four-colour test project it turned off the prime tower and swapped the designer's 0.12 mm layers for 0.20 mm while reporting success. Until a careful version exists, do the swap in Bambu Studio and run `receipt` on the result with `--allow 'machine/*' --allow 'filament/*'`.
- **The layer line is approximate.** It counts extruding moves per layer and flags layers that moved by more than 10%. Bambu Studio's toolpaths are not repeatable byte for byte, so this cannot prove that an untouched layer is identical.
- **The receipt's time and weight are close to what gets printed, not identical.** Bambu Studio slices again when the file is opened in its window, and the result differs slightly: 9.88 g against 9.91 g on one real job.
- **Stored transforms and mesh files change whenever Bambu Studio saves.** The receipt reports those separately and uses the sliced size to show whether the shape changed.
- Painted colour, painted supports and painted fuzzy skin are detected by `inspect` but cannot be edited.
- Tested on Bambu Studio 2.8.2 on macOS with an A1 project. This skill does not touch a printer: `print-send` sends a job and `print-watch` watches it.

## Related checks

Use [print-model](../print-model/SKILL.md) for archived revisions and saved geometry comparisons. Use [print-fit](../print-fit/SKILL.md) for reversible assembly and pocket timing. Recheck the approved support recipe after every re-slice.
