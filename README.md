# 3D Print Max · public beta

Four AI skills and a local CLI for designing parts, testing fit, checking slicer output and reviewing real prints. Start with a small experiment before spending a full plate of filament.

[Download the beta](https://github.com/kaenugget/3d-print-max/releases/tag/v0.5.0-beta.1) · [Browse 11 model kits](MODELS.md) · [Share a print trial](CONTRIBUTING.md)

![Support, sliding fit, cable hook and snap-fit samples rendered in Blender](examples/workshop/samples.png)

## Try it without a printer

On macOS with Python 3.11+, download and unzip the release, then open a terminal in its folder.

```sh
python3 printmax library snap
python3 printmax supports pla
python3 printmax diagnose "corners lifting"
```

To use an AI agent, install the four [skill directories](skills) together in a compatible skill location. Keep the full download for models and replay scripts. Review the code and permission prompts first. Camera monitoring is optional. Printer actions require a separate go for the current job. The CLI never sends a print.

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

Try the [slicer guide](skills/print-guide/SLICING.md) for 18 print goals and nine PLA, PETG and TPU profiles. Start offline or add a Bambu model and 0.4 mm nozzle for local factory settings. These commands only read settings.

```sh
./printmax settings --material pla
./printmax settings logo --material pla
./printmax settings grip --material tpu --model A1 --nozzle 0.4
```

## Use the last print to improve the next one

[Review a cooled part](skills/print-send/LEARNING.md) with `./printmax review JOB_ID`. Find observations with `./printmax learn --feature magnet`. Preflight now brings up earlier failures on this printer. An unanswered fit check stays open even after a successful print.

[Monitor a print](skills/print-watch/SKILL.md) through an existing Tapo Live View on macOS. `./printmax watch observe` records Device evidence and suggests the next inspection time. The separate camera timer still defaults to 30 seconds. The mesh checker now flags nested cavities for review before any automatic repair.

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

For CLI use, unpack the folder, open a terminal there and run `python3 printmax --help`. For an agent, install the four folders from `skills/` side by side in its skill directory. If `printmax` is absent from PATH use `python3 skills/print-send/scripts/printmax.py`. The package contains no account or printer settings.

Keep the four skill folders together. On macOS, run `./printmax` from this folder with Python 3. The standalone planner and gauge generator also run directly with Python 3 and the standard library. Budgeting needs the bundled slice reader and a Bambu Studio sliced plate. The workshop uses uv and a pinned Python 3.11 environment downloaded on first use. The original print-edit diagnostics and project repairs use Blender. Studio controls and Tapo app capture use macOS. No command above operates a printer.

| When | Skill | Evidence |
|---|---|---|
| Before modelling | [print-guide](skills/print-guide/SKILL.md) | Intended use, smallest representative trial, success criteria |
| Before committing the design | [print-edit](skills/print-edit/SKILL.md) | Dimensions, mesh issues, preserved features and sliced paths |
| Before starting a job | [print-send](skills/print-send/PREFLIGHT.md) | Actual presets, temperatures, colour mapping, time and material |
| During and after the print | [print-watch](skills/print-watch/SKILL.md) | Device state, visible problems, local photos and owner-reported results |

For developers, run `python3 -B -m unittest discover -s tests` and `python3 -B skills/print-guide/scripts/guide.py check`. The standard suite skips opt-in window capture and requires uv for workshop geometry tests. macOS is the tested host. PrusaSlicer, OrcaSlicer and Cura adapters use recognised text G-code for estimates only. Bambu Studio is the only live device workflow.


## Scope and license

The MIT license covers original code, documentation and sample models. External programs, linked references and dependencies retain their own terms. This project is independent of printer and slicer vendors. Slicer results cannot establish physical fit or certify a part for critical use.
