# Use your printer and nozzle

A small logo can lose the centre of an “e” when you change nozzles. A plate that fits an A1 can also be too wide for an A1 mini. Start with the hardware the owner will use and carry it through every test.

## Find the right setup

Run these from a checkout, or use the installed `printmax` command.

```sh
python3 printmax printers
python3 printmax printers --model "A1 mini"
python3 printmax settings everyday --material pla --model P1S --nozzle 0.6
python3 printmax settings detail --material pla --model "A1 mini" --nozzle 0.2
python3 printmax settings everyday --material pla --model "Prusa MINI" --nozzle 0.4
```

`printers` reads local Bambu Studio profiles. It cannot tell which printer is connected or what nozzle is fitted. Use the full model name it returns. Bambu models also accept short names like `P1S`, `A1 mini` and `X1C`. The owner label in `--printer Desk` identifies a particular unit. An AMS slot like `A1` identifies a spool position.

1. Confirm the physical nozzle, plate and spool. If the owner has a saved project, read its setup first. Resolve any disagreement before slicing.
2. Check the returned machine name, build volume, process, first layer, regular layers and filament. Studio can share a process across models. A P1S may legitimately use a process labelled X1C when that process lists the exact P1S and nozzle.
3. Treat `unresolved` as a reason to stop and inspect the installed profiles. The lookup checks compatibility, inherited values and layer limits. The nozzle size helps find a process at a suitable height. The settings come from the selected profile. Missing strength or product presets stay unresolved.
4. Recheck estimates, the first layer, support release and the smallest detail on the new setup. A previous print on another machine or nozzle cannot establish a good fit.

## Try one feature

```sh
python3 printmax plan "coaster with fine lettering" --model "A1 mini" --nozzle 0.2
python3 printmax surface examples/workshop/linework/linework.stl --model P1S --nozzle 0.6 --upright
python3 printmax calibrate colour --model P1S --nozzle 0.6 --target 0.36 --verify --out colour-test
python3 printmax supports petg --model P2S --nozzle 0.6
```

For a 0.36 mm colour target and 0.30 mm layers, one layer falls short. The first trial rounds up to two layers, or 0.60 mm. The next two add one layer each. Use `--layer` and `--first` to specify the real schedule when it differs from Standard. The verified colour trial uses two factory PLA assignments and enough solid bottom layers to back the artwork. It measures three points in a temporary slice. The saved 3MF contains the geometry and tool assignments. Select both actual spools, make the backing solid, re-slice and check again. Judge opacity on the cooled piece.

For supports, inspect the gap in Preview. A factory gap is a setting. Only a test print can show whether supports come off cleanly. Existing A1 reference results stay labelled with their machine.

## Prepare a copy

```sh
python3 printmax prepare examples/workshop/flow-tile/flow-tile.stl --model X1C --nozzle 0.8 --material pla --finish auto --upright --out tile
python3 printmax layout examples/workshop/support/ledge.stl --model P1S --nozzle 0.6 --benchmark --upright --out ledge
python3 printmax orient examples/workshop/bridge/bridge.stl --model "A1 mini" --nozzle 0.2 --benchmark --out rotations
```

Use a new folder for each run. The mesh tools use the chosen bed and reserve a rectangle around declared exclusions. Check clips, brim, tower, travel and support clearance in the final arrangement. `orient` compares normal supports. `layout` compares normal and tree supports per item. The older `--benchmark-a1` and `--verify-a1` shortcuts still select A1 0.4 mm.

For a mesh, pass both options or use an [onboarded spool](ONBOARDING.md) with `prepare --spool`. Without either, mesh preparation retains the original A1 0.4 mm example. For a 3MF, `prepare` reads the saved project and holds an unverifiable setup. To change printers, switch in a copy in Studio, review overrides and slice again.

**No installed profile?** Supply measured dimensions for geometry checks, for example `printmax surface part.stl --bed 220 220 250 --nozzle 0.6 --first-layer 0.3`. The same bed and nozzle options work with `analyze` and `layout`. A geometry check cannot supply a machine preset or certify a print.

## Limits and verification

The profile tools cover single-nozzle machines with rectangular plates and explicit compatible presets. Dual-nozzle machines, unsupported heater commands and incomplete profiles need manual review. Other brands can use matching Studio profiles offline. Sending and device monitoring remain Bambu workflows. A listed model alone establishes neither slicer compatibility for a particular material nor hardware testing.

For a nonstandard installation, set `BAMBU_STUDIO_BIN` to the Studio executable and `PRINTMAX_FACTORY` to the trusted Studio `profiles/BBL` directory. Keep the sibling vendor directories and their index files in place. `PRINTMAX_STUDIO` selects the Studio data directory for owner preferences. Use only trusted profiles. Printer profiles can contain executable G-code.

To repeat the offline checks with Blender, uv and Bambu Studio installed, run `python3 scripts/printer_trials.py new-results` from the checkout. It writes review packets and a local summary with slice and reopen checks for nine setups plus four two-colour swatches. It sends nothing to a device.
