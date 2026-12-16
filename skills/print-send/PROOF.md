# Check the whole face of a design

Start with the owner's drawing or intended model. A missing flower leaves no toolpath, so a scan of the slice alone cannot tell you where it should have been. Make the design file for the owner. Ask about ambiguous spool choices, such as whether the available magenta should stand in for pale pink.

## See the problem

From the repository root, use fresh output folders. The workshop requires uv and Python 3.11. A first run may download dependencies.

```sh
python3 examples/agent-check/proof-demo.py demo
./printmax proof demo/sample.gcode.txt --design demo/design.json --out checked
```

This synthetic exercise should exit **2**. Never print the sample. Open `checked/proof.png`. All three strokes should be magenta with at least 0.36 mm of continuous colour. From left to right, the first measures 0.48 mm, the second measures 0.28 mm and the last is white. Fix the tool selection before adding thickness.

## Scan a real plate

```sh
./printmax proof studio.gcode.3mf --plate 1 --out discovered
```

Without an independent design this returns a hold. Use `report.json` for the detected islands, suggested interior coordinates, top heights and minimum depths. Inspect `surface.png`, `depth.png` and `checks.png` alongside Studio Preview. Check the top face of every copy, including small disconnected strokes. The discovery threshold of 0.24 mm is a trial value. Use a cooled, tested sample of the actual colour over the backing to set each minimum.

Build a JSON file in painting order, backing first. Later regions cover earlier ones. Here the owner has confirmed that “pink” means the magenta spool in A2. Use observed codes and slots for the actual job.

```json
{
  "regions": [
    {"role":"backing","part":"1/1","tool":0,"slot":"A1","colour":"#FFFFFF","min_mm":0.24},
    {"role":"logo","part":"1/2","tool":1,"slot":"A2","colour":"#FF00FF","names":["pink","magenta"],"min_mm":0.36}
  ]
}
```

- `part` identifies the one-based build instance and the original mesh object ID. Read `geometry_evidence` from a full preflight receipt. Include each projected printable part once. The 3MF must be in mm and match the plate layout. Use a single-plate copy. Duplicate IDs, hidden parts and multi-plate offsets can make projection unsuitable.
- For a drawn region replace `"part":"1/2"` with e.g. `"polygon":[[10,10],[20,10],[20,20],[10,20]]` in bed XY mm. Cover the entire visible design including backing. Omit `--reference` when using only polygons. Never trace the suspect slice as its own ground truth.
- `tool` starts at zero in sliced G-code. Studio's first project filament is tool 0. `slot` is the physical position. Only add colour names confirmed by the owner. Never pick the nearest shade automatically.

```sh
./printmax proof studio.gcode.3mf --plate 1 --design design.json --reference coaster.3mf --out checked-plate
```

Compare the proof with the independent drawing and the physical spools. A standalone proof cannot see the loaded AMS. For [send preflight](PREFLIGHT.md#check-top-artwork-against-the-intended-spool) pass the same design, intent, project, GUI export, actual mappings and critical points. Preflight projects parts from the project and recomputes the proof. It requires a fresh review of the saved model and function. The receipt binds these inputs. Keep them available until reservation. Any hold requires investigation. Show the owner the affected regions and repeat on the corrected slice.

## Measurement limits

This samples face-up model paths on a 0.1 mm XY grid. It sums consecutive layer heights for the visible tool at each cell. It excludes identified supports, skirts, brims and ironing. It uses nominal bead widths. Adjacent colours may overlap at edges, tiny details can fall between samples and printed opacity depends on the material. Mixed tools, missing regions and unassigned paths need review. Check edge discrepancies against Preview. A finer standalone grid such as `--step 0.05` can help. Never erase a design region to silence a warning.

Use one by-layer plate with increasing Z. The parser limits the scan to 1.5 million segments and 10 million cells, with additional work limits on dense paths. For unsupported files, curved or vertical art, underside graphics or uncertain registration, leave the check open and inspect individual layers in Studio. A pass does not authorize sending.
