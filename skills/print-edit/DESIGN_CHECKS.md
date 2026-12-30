# Checks before spending a full plate

Run these commands from the checkout. Use a fresh folder for each output. For installed skills use `python3 <print-send>/scripts/printmax.py` in place of `./printmax`.

## Check the setup and choose a spool

```sh
./printmax doctor
./printmax doctor --require workshop --require slicing
./printmax choose "flexible phone bumper" --grams 38 --feed external --printer Desk --nozzle 0.4 --colour black --orientation=+Z
```

Doctor checks the eleven skill folders, Python, owner storage and optional capabilities. Require only what the job needs. Workshop probes the local uv cache offline. Run `./printmax orient --help` to fetch missing workshop dependencies when online. Slicing needs Bambu Studio. Watch checks macOS permissions for the current host process without requesting them. Movie, repair and library have separate checks. Detection alone cannot verify a camera, printer or installed profile.

Give [inventory](../print-send/SHOP.md) and filament onboarding the same spool ID. Compare the material shortlist against stock, colour, feed path, printer, nozzle and prior tests. Resolve conflicting or missing records. A family match alone cannot establish suitability. The ranking changes no presets. Use measured consumption including waste and reserve when specifying grams.

After a real trial, record the model axis pointing up with the existing test result, for example `./printmax filament record roll-01 first-layer pass --orientation=+Z --note "Even coverage on the cooled sample"`. Keep failures. Check the trial context in `choose` before using a value again. Older records with no orientation cannot confirm a specific orientation. Use an equals sign for negative axes, such as `--orientation=-X`.

## Compare six ways to place one part

```sh
./printmax analyze examples/workshop/fit/fit.stl
./printmax orient examples/workshop/bridge/bridge.stl --load-axis=+X --show-face=+Z --out rotations
./printmax orient examples/workshop/bridge/bridge.stl --load-axis=+X --show-face=+Z --benchmark-a1 --material pla --out sliced-rotations
```

Use one closed solid in mm. Compare bed contact and overhangs alongside the main tensile load and the face that needs to look good. The six options point each principal axis up. Load across layer boundaries and visible support scars are risk indicators. Strength remains unmeasured. Report the tradeoff that matters to the owner.

For another setup replace `--benchmark-a1` with `--benchmark --model P1S --nozzle 0.6` using the fitted hardware. Only the benchmark asks Studio to slice. It uses the matched factory profiles with automatic normal supports. Compare successful estimates for time, mass and labelled support extrusion. Keep any failures visible. Re-slice the chosen copy with the actual printer, plate, spool and settings.

In the mesh analysis inspect thin sections, gaps, round features and inward shells. A nested void can be intentional. The access screen samples up to 512 downward triangle centres with five straight rays each. Inspect blocked locations in section view for trapped supports. Curved removal paths and tool access still need judgement.

## Test a real connector

```sh
./printmax coupon examples/workshop/fit/fit.stl --bore 1 --margin 3 --out sample
```

Use the one-based bore index from analysis. The output is a true-scale STL with a checked opening. To include a clip or unusual seat, use `--box X0 Y0 Z0 X1 Y1 Z1` in original model millimetres instead of the bore flag. Include the root and surrounding walls. Compare the report, cut faces and opening with the original. Keep the original orientation and process when slicing. A crop can change cooling, stiffness and retention. Reject a misleading sample. STL carries no project settings.

## Investigate a failed layer

```sh
./printmax photo overhead.png --slice studio.gcode.3mf --plate 1 --model oriented.stl \
  --model-offset 110 120 --layer 14 --bounds 90 100 130 140 --out findings --symptom "corners lifting"
```

Use a high-contrast overhead frame showing the last completed layer. Replace the example numbers. Bounds give the visible bed rectangle in mm, minimum XY then maximum XY. The offset translates the already oriented model into those bed coordinates. If the rectangle does not fill the frame, specify `--corners` with four pixel XY pairs in top-left, top-right, bottom-right, bottom-left order. Use `--light-part` for a light silhouette.

In `comparison.png` blue outlines the complete model, red marks missing material and amber marks extra material relative to cumulative sliced paths. A difference above 5% prompts inspection. Check registration first. Supports, the printhead, lighting, perspective and shadows can distort the result. Treat matching guide entries as hypotheses. Confirm with fresh frames. This command cannot confirm adhesion or trigger printer actions.
