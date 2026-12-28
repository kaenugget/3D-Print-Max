---
name: print-guide
description: Plan FDM jobs, prepare calibration trials, choose materials and finishes, learn from measured results, diagnose failures and compare print costs and inventory.
---

# print-guide

When continuing an owner's project across assistants, run `printmax memory` to check the local store and coaching mode. Recall only the relevant `--spool NAME`, `--hardware LABEL` or `--case NAME`. Check the setup and any holds before reusing a measurement. Keep labels and notes private. Fresh send approval is required for every job.

If the parts should move straight off the bed, start with the [print-in-place check](../print-fit/PRINT_IN_PLACE.md). Identify the required motion. Use a representative cooled joint to choose clearance on the intended printer, nozzle, filament and layer schedule.

Before a revision, look up `printmax requirements CASE` and run `printmax test-plan CASE`. Keep [the owner's reasons and design targets](../print-send/LEARNING.md#keep-design-decisions-across-revisions) with the same `--case` when files change. For example, check both the actual logo filament and its minimum solid colour depth. Before repetitions, require a cooled sample and a checked representative plate.

For a first-use walkthrough run `python3 ../print-send/scripts/printmax.py demo` from this skill's folder (Windows uses `py -3`). Show which stroke has the wrong spool, which needs more depth and what changed after the second measurement. This synthetic exercise needs no printer. Use `demo --proofs NEW_FOLDER` when a visual is requested and the workshop is available.

For community settings use `printmax recipes`. Distinguish a reported result from an unverified trial. Prefer the owner's own measured test for the same setup. When the owner explicitly opts into sharing feedback, prepare a local card with `printmax feedback --anonymous --topic TOPIC --result RESULT`. Show it before sharing. Public GitHub posts reveal the author's account.

On first use run `printmax doctor`. For material or orientation questions [compare local spools and print directions](../print-edit/DESIGN_CHECKS.md). For face-up artwork [compare the whole sliced face with the intended design](../print-send/PROOF.md). Bring the owner the first mismatch and a visual proof before proposing a fix.

Use the local [owner mode and measurements](PLANNING.md#remember-a-measurement) when available. In expert mode lead with evidence, holds and the next action. Keep the same checks in both modes. Avoid including private history in shared reports.

On face-up artwork run `printmax plan "GOAL" --slice FILE --artwork X Y TOP_Z FILAMENT MIN_MM` for each critical point in one command. FILAMENT is one-based. Compare with the intended spool again in send preflight. When the plate yield is unknown, omit both quantity flags and give only a one-plate estimate.

For each new design or troubleshooting request, start with the [goal and evidence review](PLANNING.md#check-the-agents-work). Run `printmax plan` with the owner’s goal. Lead with one likely failure, explain why in everyday words and give the smallest useful check. Label the source of each recommendation. Let experienced owners ask for just measurements.

Before slicing, [inspect the visible surfaces](FINISHING.md#before-slicing) with `printmax surface MODEL`. Use the automatic review in `prepare` if available. Distinguish layer steps, a vertical seam and top ridges. Check thin solids and openings separately from spool and colour depth. After cooling, [remember a finish](FINISHING.md#remember-a-finish) only at the owner’s request. Pass the confirmed active `--spool` for future matching mesh trials.

For visible vertical joins, [compare placement and contour scarf](SLICING.md#hide-a-visible-seam). Carry the selected `--seam` through preparation and final preflight. Inspect the intended surface in Preview.

For glow artwork, look up “glow insert depth” and “solid fine artwork”. Compare the thin surface with a separate, deeper test insert. Check the narrowest channel, every loose loop and the actual colour depth. Review how often the owner would need to swap spools during an integrated print.

For a new spool or calibration request, follow [filament onboarding](ONBOARDING.md). Read the label and existing passport, choose the smallest useful mode, prepare the packet, guide each supported slicer test and collect physical results. Leave unclear settings pending.

Before recommending a process or preparing a mesh, identify the [printer and fitted nozzle](PRINTERS.md) from the project or spool record. Use `printmax printers` to find installed profiles. Confirm missing or conflicting hardware with the owner. Use both `--model` and `--nozzle` throughout. Keep another machine’s trial results separate.

For slicer recommendations read [SLICING.md](SLICING.md). Run `printmax settings --material pla` to list trials, then `printmax settings GOAL --material PRODUCT`. For a matching P1S, for example, add `--model P1S --nozzle 0.6`. Distinguish factory references, owner presets and proposed experiments. Never assume generic, high-flow and flexible AMS products share settings.

For calibration, replacement parts or joining parts, use the [workshop](../print-edit/WORKSHOP.md). For sanding, paint, texture and bonded seams, use [finishing trials](FINISHING.md). For remaining stock, quoting, printer selection and maintenance, use the [local shop](../print-send/SHOP.md). Before recommending a dimension, use `printmax learn --feature FEATURE` for [owner observations](../print-send/LEARNING.md) and `printmax trial --summary` for measured tests. Check opacity across colours and designs, retention across fits and any changed hardware. Keep unknowns open. Treat reports as historical observations.

Look things up here before answering from memory. Printing advice is full of confident numbers that are wrong for the user's printer and filament; this skill gives the ones that can be checked.

Before advising on an owner's actual filament or slicing a job, check installed presets and successful print history with the sibling [preflight guide](../print-send/PREFLIGHT.md). Use `printmax presets` with the observed printer, nozzle, material, colour and physical slot. Report missing or ambiguous matches and distinguish first-layer and later targets. The factory lookup below supplies a baseline only.

For new work use the [planning examples](PLANNING.md). Use the installed `printmax` command, or run `python3 <this skill's folder>/../print-send/scripts/printmax.py` with the same arguments. For standalone planning and gauges, run `scripts/plan.py` or `scripts/gauge.py` directly with Python 3.

```sh
printmax plan "replacement outdoor snap-fit enclosure"
printmax plan "white logo on a black coaster" --layer-height 0.12
printmax trial
```

The reference tables use Python 3 and its standard library.

```
python3 <this skill's folder>/scripts/guide.py purpose WORDS...           # what it is for -> shape, walls, infill, when solid is right
python3 <this skill's folder>/scripts/guide.py search WORDS...            # best rows across all tables
python3 <this skill's folder>/scripts/guide.py search WORDS... --table problems
python3 <this skill's folder>/scripts/guide.py list                       # what each table covers
python3 <this skill's folder>/scripts/guide.py filament PETG HF           # real numbers from Bambu Studio's presets
python3 <this skill's folder>/scripts/guide.py printer A1                 # build volume and start-of-print options
python3 <this skill's folder>/scripts/guide.py preset list                # named groups of exact settings
python3 <this skill's folder>/scripts/guide.py preset args NAME           # the same, as arguments for printedit.py set
```

For colour artwork record the intended region and spool before palette matching. A pale pink render can map to white. Confirm whether the owner wants pastel pink or their loaded magenta. Preserve distinct assignments for the fill and background. Have print-send [sample the actual GUI slice](../print-send/PREFLIGHT.md#check-top-artwork-against-the-intended-spool) separately from checking opacity.

## Start with a practical test

Read the planner's `reference_kits` and choose one small test for the observed problem. Run `printmax library NAME` to verify the files and read the instructions. Use [these examples](PLANNING.md#choose-the-first-sample) to interpret symptoms the planner missed. Report any `reference_slices` as examples for the named profile. A sample in the library has no physical pass until the owner tests it.

For fine artwork, check stroke width and open gaps in Preview even when the user only mentions colour. A vanished stroke needs a path before adding layers can help. Distinguish steps on slopes, a vertical seam and a rough flat top. For supports, show how they come out before tuning release. If the owner has a working recipe for that spool, keep it as the control.

Use `printmax library` for bundled example kits, `printmax supports pla|petg|tpu` for sliced ledge evidence and `printmax diagnose "observed symptom"` for possible causes. Use one material argument. With a user-provided photo, compare visible signs against the intended model and the same layer in Preview. Explain uncertainty, distinguish camera obstruction from defects and suggest a single-variable test. The CLI ranks text symptoms only.

Keep creator examples separate from calibrated settings. Do not carry a temperature workaround for damp material to a new spool. Use the product drying guidance and retest the correct profile.

## What is in it

| Table | Rows | Answers |
|---|---|---|
| `purposes` | 20 | What a part is for (desk stand, bracket, prototype, weighted base, enclosure...) mapped to its shape, walls, infill, material, when solid is the right call, and what to ask |
| `presets` | 5, plus the user's own | Exact settings to apply as they stand: the owner's everyday tree supports, fuzzy skin to hide layer lines, and the fine pebbled stone fuzzy skin |
| `problems` | 34 | What a failure looks like, its causes in order of likelihood, what to fix first, and the settings involved |
| `recipes` | 19 | Settings for goals including strength, speed, surface finish, clear PETG panels and less multi-colour waste |
| `design-rules` | 36 | Shape parts for printing, including glue-free magnet seats, snap fits, surface colour thickness for logos and inlays, and layer heights |
| `materials` | 17 | What each filament family is for, its limits, and how to handle it |
| `plates` | 5 | Which build plate suits what, and when to use glue |
| `calibration` | 8 | Which calibration fixes what, and when to run it |

The tables are plain CSV in the `data` folder and can be read whole.

`filament` and `printer` do not use the tables. They read the presets inside the user's own Bambu Studio, so the numbers match the printer, nozzle and version they have. `filament` also prints Bambu Studio's own warnings for that filament, such as "TPU is not supported by AMS". With no `--printer`, it uses the printer selected in Bambu Studio.

## Start from the purpose

How much plastic a part needs depends on what it is for, and the model file alone does not say. A phone stand printed as a solid slab and a doorstop printed as a solid slab are the same shape, but one is waste and the other is right. One AI-designed phone stand went out overnight as a giant slab: the design looked good, two AI reviewers checked it, and nobody asked what the stand had to do.

Before designing, editing or slicing a part:

1. **Identify what would ruin the print.** Run `printmax plan "USER GOAL"` with the intended use and environment. Infer additional checks from the model and user context. Use `--focus` for relevant missed cases. Treat matches as prompts. For hazards, resolve consequences of failure before recommending fabrication settings. For ordinary use, look up `guide.py purpose WORDS` and discard irrelevant matches. Check `printmax trial` for related local observations, including failures.
2. **Infer first, then ask.** The request, the file names and the conversation usually say what it is. Ask only what is still unknown, and no more than two questions. The ones that change the most are whether it must be heavy and what load it carries.
3. **Write the brief in a few lines:** purpose, load, where it will live, the bulk decision and why ("hollow with ribs: it only holds a phone"; "solid: it is a doorstop"), the settings, and the expected time and grams. State your assumptions so the user can correct them. If an edit journal is in use, record the brief as a step (`printedit.py snap DIR --kind brief --note "..."`).
4. **Review against the brief, not only the looks.** A reviewer, human or agent, asks whether the shape and the amount of plastic suit the purpose. `print-send` compares the sliced grams and time with the brief before asking for the go.

Lead with the highest-cost likely mistake, the cheapest test that would expose it and a pass condition the owner can observe. Keep the rest in the working brief. A novice can describe the outcome without knowing slicer terms. Distinguish estimates before slicing, measured toolpaths, camera observations and owner-tested results.

For an unfamiliar job, identify the actual interface, failure mode and one parameter to vary. Preserve other influential conditions. If a smaller sample changes the behaviour, test a full-size first article. Never infer a physical pass from a completed job. Keep personal results out of shared tables.

## How to use it

1. **Search with the user's own words.** "corners lifting", "too tight", "white looks pink" all find their row. Say which row the advice came from.
2. **Take filament and printer numbers from `filament` and `printer`,** never from memory or from the tables. The tables hold typical behaviour; the presets hold the numbers.
3. **For a failed print, follow the row's order.** Causes are listed most likely first. Wet filament and a dirty plate cause more failures than any setting, so rule those out before changing settings. Change one thing at a time.
4. **Treat table numbers as starting points** and say so. For anything that must fit, the answer is a fit test (see `calibration`), not a number.
5. **Do not argue with a "Bambu says NOT ALLOWED" line.** Tell the user what it says.
6. **When designing a part to be printed,** start with the purpose brief, read `design-rules`, and check the build volume with `printer`. For an opaque logo or other surface artwork, apply the Surface colour thickness rule and verify the assigned filament depth in the slice.

## Presets

A preset is a named group of exact settings, ready to apply. The other tables give ranges to reason with; a preset gives the values to use.

- **The user's own presets come first.** They live in `~/.3d-print-max/presets.csv`, outside this skill, so installing a new version of the skill never overwrites them. When the user says "my usual supports" or names one of their textures, use theirs.
- **Apply one with the `print-edit` skill,** which writes a new file and shows a receipt:

```
python3 <print-edit folder>/scripts/printedit.py set IN.3mf OUT.3mf --part 'snow' $(python3 <this skill's folder>/scripts/guide.py preset args hide layer lines)
```

  Support presets go on a whole object (`--object`): Bambu Studio applies support settings per object. Fuzzy skin works on a single part (`--part`), including the noise type, scale and other texture settings. That was checked by slicing.
- **Save one** when the user settles on settings they want again. Ask for a name and where the values came from:

```
python3 <this skill's folder>/scripts/guide.py preset add "Stone fuzzy skin" fuzzy_skin=external fuzzy_skin_noise_type=... --use-for "stone-like walls" --source "video: TITLE"
```

  It refuses setting names Bambu Studio does not have, options it does not accept, and anything that is not an exact value. Never fill a preset with values you made up; if the user cannot find the numbers, say so and save nothing. `--shared` saves into this skill's own table instead, for presets that should ship to everyone.

Fuzzy skin options, from Bambu Studio 2.8.2's own descriptions:

| Setting | Options |
|---|---|
| `fuzzy_skin` | `none`, `external` (outside walls), `all`, `allwalls`, `disabled_fuzzy` (off for this part when the object has it on) |
| `fuzzy_skin_noise_type` | `classic` (uniform random), `perlin` (a more even texture), `billow` (like perlin, clumpier), `ridgedmulti` (sharp, jagged ridges: "marble-like"), `voronoi` (cells, each pushed out by a random amount: "patchwork") |
| `fuzzy_skin_mode` | `displacement` (the nozzle moves sideways) or `extrusion` (the path stays straight and the amount of plastic varies) |
| `fuzzy_skin_thickness`, `fuzzy_skin_point_distance` | how deep the texture goes, and how far apart its points are, in mm |
| `fuzzy_skin_scale`, `fuzzy_skin_octaves`, `fuzzy_skin_persistence` | for the noise types other than classic: the size of the features in mm, how many layers of detail, and how fast the finer detail fades (lower is smoother) |

## Applying a setting

The `settings` column uses Bambu Studio's real setting names, checked against a saved project.

- **Process settings** (layers, walls, infill, supports, brim, seam, speeds, ironing, fuzzy skin) can be applied to one object or part with the `print-edit` skill, which also shows a receipt of what changed.
- **Filament settings** (names starting `filament_`, plus `nozzle_temperature`, the fan settings and the plate temperatures) belong to the filament preset. Tell the user to change them in Bambu Studio's filament settings.
- **Printer settings** (`z_hop_types`, `wipe`) belong to the printer preset.

Never start a print from this skill. `print-send` does that, after its own checks.

## How far to trust it

- **Checked by machine:** every setting name in the tables exists in a project saved by Bambu Studio 2.8.2 (`guide.py check`). Option values such as `tree(auto)` and `outer_only` were checked against the same version, and preset values are checked when saved.
- **The presets:** 'Everyday tree supports' is based on prior projects. 'Fuzzy skin, hide layer lines' is a starting value that has not been compared on a real print.
- **Read live:** everything `filament` and `printer` print.
- **Checked against sources (2026-12-04):** magnet pockets, things dropped in mid-print, light colour over dark, layer height limits, colour bleed and dark showing through. Each row names its sources. They still disagree on some numbers (flush volumes by a factor of three), and none gives magnet pull per millimetre of cap, so a fit gauge or a step-test swatch for the user's own spool beats any table number.
- **Rules of thumb:** the causes, fixes, clearances and design numbers. They are common practice for a 0.4 mm nozzle, written 2026-11-25, and have not been tested print by print. When one turns out wrong for the user's setup, say so and suggest correcting the table.
- OrcaSlicer shares most setting names with Bambu Studio, but that has not been checked here.

## Adding to it

Edit the CSV, keep every field in double quotes, then run `guide.py check`. It rejects incomplete rows, repeated names and setting names Bambu Studio does not have.

## Related checks

Route broken clips and bracket bending to [print-strength](../print-strength/SKILL.md), reference-led revisions to [print-model](../print-model/SKILL.md), mating parts and inserts to [print-fit](../print-fit/SKILL.md), failed plates to [print-recover](../print-recover/SKILL.md) and repeat orders to [print-production](../print-production/SKILL.md).

For multi-part builds use [print-assembly](../print-assembly/SKILL.md) to check insertion order, hardware access and magnet pairing before slicing.
