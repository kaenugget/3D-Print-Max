# Print a sample before committing to a plate

![Local Blender render of the actual support ledge, slide, hooks and snap kit](examples/workshop/samples.png)

The top row shows the ledge and dovetail kit. The bottom row shows the hooks and snap catches. Colours identify the pieces in the render. All sample meshes use millimetres.

Run `./printmax library` to list models or `./printmax library snap` to verify file hashes and show the local paths. This needs the full repository or release ZIP. Click a folder to inspect its dimensions and instructions.

| Kit | First check |
|---|---|
| [First layer](examples/workshop/first-layer/first-layer.stl) | Use a 0.20 mm first layer and inspect line contact. |
| [Translucency swatch](examples/workshop/swatch/swatch.stl) | Compare 0.2 to 1.0 mm over contrasting surfaces. |
| [Corner wall](examples/workshop/corner/corner.stl) | Inspect bulges at the bend and seam. |
| [Travel posts](examples/workshop/stringing/stringing.stl) | Compare strings across the gap after checking moisture. |
| [Flat top](examples/workshop/flow-tile/flow-tile.stl) | Look for gaps and ridges before ironing. |
| [Bridge ladder](examples/workshop/bridge/bridge.stl) | Compare 5, 10, 15 and 20 mm clear spans without supports. |
| [Slope ladder](examples/workshop/overhang/overhang.stl) | Compare 30°, 45°, 55° and 65° from vertical. |
| [Stepped ironing tile](examples/workshop/ironing/ironing.stl) | Compare top and rim finish. |
| [Texture panel](examples/workshop/texture/texture.stl) | Compare smooth and fuzzy exterior walls. |
| [Flex strip](examples/workshop/flex/flex.stl) | Check bending and recovery at different wall counts. |
| [Support ledge](examples/workshop/support) | Try the [same ledge](examples/workshop/support/ledge.stl) with different support gaps. Check the underside, scarring and removal effort. |
| [Sliding dovetail](examples/workshop/slide) | One rail and three jaws with 0.15, 0.25 and 0.35 mm profile offsets. Start with the loosest. |
| [J hooks](examples/workshop/hooks) | Try 4, 6 and 8 mm channel widths with an actual loose cable. No load rating. |
| [Spring arm and catches](examples/workshop/snap) | The three clearances are 0.15, 0.25 and 0.35 mm. Measure retention after repeated cycles. |
| [Magnet and pin pockets](examples/workshop/fit) | Measure your hardware first. This 6 mm nominal test can be regenerated for other sizes. |
| [Pin hinge](examples/workshop/hinge) | Separate the leaves and pin before slicing. Check free movement and plan pin retention. |
| [Thread ladder](examples/workshop/thread) | Try the same screw with each nut and inspect backlash. These are sample threads. |
| [Logo opacity](examples/workshop/verified-colour) | Open the 3MF as one object. Compare 0.24, 0.36 and 0.48 mm using your actual colour order. |
| [Insert pocket](examples/workshop/insert) | Check bore, wall and actual insert dimensions. |
| [Screw clearance](examples/workshop/screw) | Test the fastener with surrounding walls intact. |
| [Dowel joint](examples/workshop/split) | Split the pieces onto the bed, then check alignment and insertion. |

Arrange mechanical pieces separately. Their file origins can overlap. The colour model is the exception. Preserve alignment and assign the two materials separately. Slice fresh with the correct printer, plate and spool. No sample certifies fit or load capacity.

[Filament onboarding](skills/print-guide/ONBOARDING.md) prepares the relevant subset. [Thirty offline reference slices](examples/workshop/filament-slices.json) cover the ten filament samples on an A1 with a 0.4 mm nozzle and Generic PLA, PETG and TPU. They verify slicing only. Run `python3 -B scripts/filament_trials.py` on a Mac with Bambu Studio installed to repeat the checks.

## Rebuild from source

```sh
./printmax sample support --out ledge
./printmax sample slide --out dovetail
./printmax sample hooks --out hooks
./printmax calibrate snap --clearances .15,.25,.35 --out catches
./printmax calibrate fit --diameter 6 --depth 2 --floor 1 --out pockets
```

Use new output folders. See the [workshop](skills/print-edit/WORKSHOP.md) for adjustments.

## Support release experiment

A1, 0.4 mm nozzle, 0.20 mm Standard, textured PEI. Bambu Studio CLI produced [nine slices](examples/workshop/support/trials.json). The last interface paths were at 15.80, 15.76 and 15.72 mm below the 16 mm-high underside. That matches the requested 0.20, 0.24 and 0.28 mm gaps. The relationship may differ on other models or with adaptive layers.

| Same material for part and supports | Try first | Evidence |
|---|---|---|
| Generic PLA | Slim tree, 0.20 mm | A user reports easy removal with this recipe on other PLA prints. |
| Generic PETG | Slim tree, 0.20 mm | Trial starting point. Try the next gap if the underside sticks. |
| Generic TPU | Strong tree, 0.24 mm | Experimental. First try an orientation that needs no supports. |

Use 35° threshold, two top interface layers, 0.35 mm XY spacing and build-plate-only supports for this ledge. Check that all necessary supports can reach the bed. Change one variable at a time. A larger gap can trade surface quality for easier removal. See [support guidance](https://help.prusa3d.com/article/support-material_1698).

`./printmax supports pla` shows the actual settings and slice estimates. Reproduce with `python3 -B scripts/support_trials.py` on macOS with Bambu Studio installed. The tool slices in temporary folders and discards G-code. Physical trials of this ledge are pending. [Share a measured outcome](https://github.com/kaenugget/3d-print-max/issues/new?template=print-trial.yml).
