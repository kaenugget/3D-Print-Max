# 3D Print Max workflow guide

[Start here](README.md) · [Model library](MODELS.md) · [Contribute a trial](CONTRIBUTING.md)

Use the [0.8 beta](https://github.com/kaenugget/3D-Print-Max/releases/tag/v0.8.0-beta.2) or the current checkout. [Install the skills](docs/INSTALL.md), run `python3 printmax demo` and compare [real print photos](docs/prints/README.md). Use `python3 printmax recipes --goal supports` to see community trials and their limitations.

## Check the job before committing a plate

- [Match a spool to the job, compare orientations and cut a small test from the actual connector](skills/print-edit/DESIGN_CHECKS.md). Start with `./printmax doctor` for a new installation.
- [Inspect the sliced colours and thickness](skills/print-send/PROOF.md). Compare against the intended art and confirm the physical spool mapping.
- [Compare a failed print with the model and sliced layers](skills/print-edit/DESIGN_CHECKS.md#investigate-a-failed-layer) using a registered overhead photograph.

## See the plate before saying go

Ask “Show me what will print, which rolls it uses, and why you chose those settings. Check the logo on every copy. If I say go, watch for trouble and show me progress photos.” The [visual receipt](skills/print-send/PREFLIGHT.md#track-a-single-job) uses the actual exported Studio plate. The owner reviews it in chat. The CLI cannot press Send or read the live dialog.

During a requested watch, [choose the update frequency](skills/print-watch/SKILL.md#watching-over-time). Inspection intervals are independent. After cooling, [record the usable count, keep your design targets and qualify a repeat layout](skills/print-send/LEARNING.md#repeat-a-reviewed-plate).

## Choose a surface finish

Ask “Make this look like a manufactured part. Keep the logo on top and preserve the fit.” The skill can [inspect the surfaces and prepare a Studio trial](skills/print-guide/FINISHING.md#before-slicing).

```sh
./printmax surface examples/workshop/flow-tile/flow-tile.stl --show-face=+Z
./printmax prepare examples/workshop/flow-tile/flow-tile.stl --material pla --show-face=+Z --finish auto --out finish-trial
```

Open the project named in `finish-trial/review.json`. Compare it with a control under the same light. Check the selected face, seam, supports and any functional surfaces in Preview. Use `--finish-report finish-trial/review.json` during preflight to catch a preset change.

## Prepare a model in the current checkout

With Blender, uv and Bambu Studio installed, choose a new output folder for each run.

```sh
./printmax prepare examples/workshop/bridge/bridge.stl --material pla --upright --supports off --out bridge-review
./printmax prepare project.3mf --final plate.gcode.3mf --wall-generator arachne --share --out project-review
./printmax pieces insert.stl --out insert-map
```

For STL or OBJ, the first command checks the mesh and can correct a single closed inverted shell in a copy. Omit `--upright` to rank six orientations. Automatic support trials compare normal and tree on projected overhangs above 1 mm². Each successful trial reopens in Studio and slices again. Pass [the actual printer and nozzle](skills/print-guide/PRINTERS.md), for example `--model P1S --nozzle 0.6`. A bare mesh without a hardware selection or spool uses the A1 0.4 mm reference. The recommendation favours lower estimated mass. Check strength, finish and removal yourself. Add `--printer Desk --slot A1 --colour black` to look up owner preferences. Factory reference projects use a placeholder colour. Select the real spool and preset before the final slice.

For 3MF, the working copy retains project settings. Use a Studio plate export from the same job and select `--plate N` for multiple plates. A missing final export puts the job on hold. `--share` also creates a generic model. Check its part names, colour assignments and attribution before distributing it. Keep the original, job report and printer profiles private.

Read `review.json` and open the indicated project. The separate `pieces.svg` map shows numbered surfaces and bounds. A hold returns exit code 2. Review status never authorizes a send. Follow [final preflight](skills/print-send/PREFLIGHT.md) after any preset or mapping change.

For curved walls, [compare aligned and scarf seams](skills/print-guide/SLICING.md#hide-a-visible-seam) with `./printmax settings seam --material pla`.

## Onboard a spool in the current checkout

[Choose a calibration mode](skills/print-guide/ONBOARDING.md), prepare a private test folder and revisit measured results. For example, substitute the details for your roll and printer.

```sh
./printmax onboard --spool roll-01 --brand Example --material petg --colour black \
  --printer Desk --model A1 --nozzle 0.4 --slot A1 --mode standard --out roll-tests
./printmax filament show roll-01
```

Use `./printmax check model.stl` to inspect a model or `./printmax repair model.stl corrected.stl --fix-normals` for a confirmed winding problem. Inspect the new mesh in Studio. Preserve intentional cavities and check fit again. These commands use headless Blender.

For monitoring, start with the Bambu Studio Device view. Use `./printmax watch preference studio` or `./printmax watch preference tapo` to remember a choice locally.

## Check the colours before sending

In this checkout, ask “Prepare my coasters with magenta petals from A2 and a white border from A1. Show me the plate before sending.” The agent can [check selected points in the sliced top artwork](skills/print-send/PREFLIGHT.md#check-top-artwork-against-the-intended-spool) and summarize spool assignments, grams and time with `preflight --brief`. A white toolpath where magenta was requested puts the job on hold. Confirm the physical spools and the full Preview before giving the go.

## Try it without a printer

On macOS with Python 3.11+, download and unzip the current source, then open a terminal in its folder.

```sh
python3 printmax library snap
python3 printmax supports pla
python3 printmax diagnose "corners lifting"
```

To use an AI agent, install the eight [skill directories](skills) together in a compatible skill location. The installer includes all 39 kits from the current source. Keep the checkout for the repository examples and replay scripts. Review the code and permission prompts first. Camera monitoring is optional. Printer actions require a separate go for the current job. The CLI never sends a print.

## Ask your agent

> I need 80 black coasters with white lettering for a wedding. How can I check the white covers the black, and do I have enough filament?

> The latch on my outdoor enclosure snapped. Help me measure the remaining half, print a test clip and check that the replacement still flexes.

The [planning guide](skills/print-guide/PLANNING.md) walks through real commands. The [example gauge](examples/disc-trial.stl) and its [dimensions](examples/disc-trial.json) are ready to inspect in your slicer.

```sh
./printmax plan "coasters with white lettering for a wedding" --layer-height 0.12
./printmax plan "outdoor enclosure with a snap-fit lid and heat-set inserts"
./printmax plan --list
./printmax --help
```

## Choose a material and process

Try the [slicer guide](skills/print-guide/SLICING.md) for 19 print goals and nine PLA, PETG and TPU profiles. Start offline or add the model and fitted diameter from `./printmax printers` for local factory settings. These commands only read settings.

```sh
./printmax settings --material pla
./printmax settings logo --material pla
./printmax settings grip --material tpu --model A1 --nozzle 0.4
```

## Use the last print to improve the next one

[Review a cooled part](skills/print-send/LEARNING.md) with `./printmax review JOB_ID`. Find observations with `./printmax learn --feature magnet`. Preflight now brings up earlier failures on this printer. An unanswered fit check stays open even after a successful print.

[Monitor a print](skills/print-watch/SKILL.md) through the playing Bambu Studio Device camera (`./printmax watch start --studio`) or Tapo Live View (`--tapo`) on macOS. Select just the video and leave that view open. `./printmax watch observe` records Device evidence and suggests the next inspection time. The separate camera timer still defaults to 30 seconds. The mesh checker now flags nested cavities for review before any automatic repair.

## Try the workshop

![Local Blender render of the printable test parts](examples/workshop/workshop.png)

The artwork layer is raised in this illustration to show the backing. The two volumes touch in the [colour test file](examples/workshop/verified-colour/colour.3mf). For assembly parts, import and arrange separate pieces before slicing.

| Goal | Command or example |
|---|---|
| Check if white covers black | `./printmax calibrate colour --layer .12 --first .20 --out trial` |
| Check the actual sliced artwork | [Three measured depths](examples/workshop/verified-colour/report.json) and [coverage commands](skills/print-send/SHOP.md) |
| Trial a mechanical fit | [Press fits](examples/workshop/fit/report.json), [snap catches](examples/workshop/snap/report.json) and [threaded pairs](examples/workshop/thread/report.json) |
| Find thin walls and narrow gaps | `./printmax analyze examples/disc-trial.stl --wall 1.2` |
| Rebuild a planar shape | [Synthetic image](examples/workshop/outline-fixture.png), [detected outline](examples/workshop/trace/outline.png) and [extrusion](examples/workshop/trace/traced.stl) |
| Join or fasten parts | [Split with dowels](examples/workshop/split/report.json), [hinge](examples/workshop/hinge/report.json), [pilot holes](examples/workshop/insert/report.json) and [screw clearances](examples/workshop/screw/report.json) |
| Reduce waste | [Grouped placement](examples/workshop/packed/report.json) and [A1 support comparison](examples/workshop/support-comparison/report.json) |
| Finish and learn | [Finishing trials](skills/print-guide/FINISHING.md) and `./printmax trial --summary` |
| Quote jobs on multiple printers | [Inventory, costs, service records and other slicer formats](skills/print-send/SHOP.md) |

See the [workshop guide](skills/print-edit/WORKSHOP.md) for commands, dimensions and limits. Results are local software checks. Print test pieces before relying on fit or finish.

## Using the package

For CLI use, unpack the folder, open a terminal there and run `python3 printmax --help`. For an agent, run `python3 printmax install codex` or choose [another client](docs/INSTALL.md). If `printmax` is absent from PATH use `python3 skills/print-send/scripts/printmax.py`. The package contains no account or printer settings.

Keep the eleven skill folders together. On macOS, run `./printmax` from this folder with Python 3. The standalone planner and gauge generator also run directly with Python 3 and the standard library. Budgeting needs the bundled slice reader and a Bambu Studio sliced plate. The workshop uses uv and a pinned Python 3.11 environment downloaded on first use. The original print-edit diagnostics and project repairs use Blender. Studio controls and camera window capture use macOS. No command above operates a printer.

| When | Skill | Evidence |
|---|---|---|
| Before modelling | [print-guide](skills/print-guide/SKILL.md) | Intended use, smallest representative trial, success criteria |
| While shaping a part | [print-model](skills/print-model/SKILL.md) | Fixed views, previous version and changes outside the requested parts |
| Before a functional test | [print-fit](skills/print-fit/SKILL.md) | Sampled insertion, engagement and hardware pause layers |
| Before using a partial roll | [print-inventory](skills/print-inventory/SKILL.md) | Estimate, weigh, track usage and reconcile stops |
| Before putting parts together | [print-assembly](skills/print-assembly/SKILL.md) | Insertion order, driver access, magnets, shopping list and playback |
| When a clip snaps or a bracket flexes | [print-strength](skills/print-strength/SKILL.md) | Animated frame stress, directional material inputs and physical test plan |
| When planning repeats | [print-production](skills/print-production/SKILL.md) | Deadline, stock, cost per set and alternatives |
| When a plate partially fails | [print-recover](skills/print-recover/SKILL.md) | Last deposition, affected parts and named replacement plates |
| Before committing the design | [print-edit](skills/print-edit/SKILL.md) | Dimensions, mesh issues, preserved features and sliced paths |
| Before starting a job | [print-send](skills/print-send/PREFLIGHT.md) | Actual presets, temperatures, colour mapping, time and material |
| During and after the print | [print-watch](skills/print-watch/SKILL.md) | Device state, visible problems, local photos and owner-reported results |

### Try a replacement order

From the repository root, run these commands in a fresh output location.

```sh
./printmax recover examples/recovery/order.json --out replacements
./printmax revision replacements/plate-1.3mf --out review
```

Open `review/assembled.png` to inspect the first layout. The [sample order](examples/recovery/order.json) needs seven tabs and six discs if the pending tab succeeds. Slice each replacement plate in Studio and verify the physical spool mapping. Use `./printmax progress job.3mf --layer 4` on a sliced export. Use the [batch recipe](skills/print-production/SKILL.md) to compare costs with and without the pending tab.

Keep a known-good support setup with `./printmax support-lock approved.3mf --out supports.json` on a sliced export. Pass `--support-report supports.json` to preflight on later jobs to catch settings that silently reset in both exports. Keep the file private.

For developers, run `python3 -B -m unittest discover -s tests` and `python3 -B skills/print-guide/scripts/guide.py check`. The standard suite skips opt-in window capture and requires uv for workshop geometry tests. macOS is the tested host. PrusaSlicer, OrcaSlicer and Cura adapters use recognised text G-code for estimates only. Bambu Studio is the only live device workflow.


## Monitored failures

Observation is the default. Each owner can opt in with `./printmax watch policy pause-confirmed` and revoke with `./printmax watch policy observe-only`. Use `--observe-only` for a single job. Keep separate private Print Max homes for different owners. The [watch procedure](skills/print-watch/SKILL.md#confirmed-failure-procedure) requires a supervising agent, fresh visual evidence and a verified active run. The CLI itself never clicks a printer control. Device completion leaves physical yield unknown.

## Scope and license

The MIT license covers original code, documentation and sample models. The [two research figures](docs/prints/README.md) carry separate CC BY 4.0 credits. External programs, linked references and dependencies retain their own terms. This project is independent of printer and slicer vendors. Slicer results cannot establish physical fit or certify a part for critical use.
