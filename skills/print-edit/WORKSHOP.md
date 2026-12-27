# Fit, assembly and plate layout

Use `printmax` from PATH or `python3 ../print-send/scripts/printmax.py` relative to this skill. Geometry tools use `uv` with isolated Python 3.11 and [pinned requirements](scripts/workshop/requirements.txt). The first use may download packages. Without uv, install these in a dedicated Python 3.11 environment and run that Python. Studio comparisons need Bambu Studio and its bundled A1 profiles. Each build creates a **new** directory with millimetre geometry and a JSON receipt. Paths in receipts can be private.

## Start with a model

```sh
printmax analyze housing.stl --wall 1.2 --gap 0.35 --bed 256 256 256 > inspection.json
```

Read `concerns` first. Each gap and wall witness gives two XYZ points in model coordinates. Review in context. A bevel can be thin by design. These are face-normal samples from up to 2,000 triangle centres. Small features between rays, angled gaps, hidden self-intersections and dynamic clearance can escape detection. Round features are candidate circular boundaries on horizontal flats, including pocket floors. Measure the real mating surfaces. For open or inconsistent meshes, run `printedit.py check` before editing.

Input geometry may be STL, OBJ, PLY or 3MF. Confirm overall dimensions before editing. For slicer projects inspect the original object list, units, transforms and plates first. A mesh import can combine instances, negative volumes, modifiers or multiple plates. Extract only the intended positive geometry when unsure. Generated STL files lose paints, settings and assembly metadata. Always keep the original.

## Generate one test first

```sh
printmax calibrate colour --layer .12 --first .20 --target .24 --out logo
printmax calibrate fit --diameter 6 --depth 2 --floor 1 --out pockets
printmax calibrate thread --diameter 8 --pitch 1.5 --clearances .15,.25,.35 --out threads
printmax calibrate snap --length 22 --thickness 1.6 --width 5 --out clips
```

- **Colour**. Load `colour.3mf` as a single object containing two volumes. Confirm filament 1 for backing and 2 for artwork, or import both STLs as one multipart object. Starting from the clipped corner, judge the three 20 mm zones after cooling. Disable variable layers. Optional `--verify-a1` compares actual deposited colour at three centres in a disposable factory PLA slice. The geometry file carries no printer profile. Reapply settings in Studio and check the actual print slice.
- **Fit**. The pointed end marks the first bore. Offsets are across the whole diameter. Use `--floor 0` for through holes. Match the actual material, orientation and wall. Check snap retention separately.
- **Thread**. Try the supplied screw against each numbered nut. The custom printed mating pair uses a continuous helical profile. Clearances here are radial. Use a supplier drawing or gauge for standard hardware.
- **Snap**. Print the arm and catches flat. Align them in the plane of the bed. Smaller clearances deflect the arm more. Test for permanent set, wear and cracking before repeating with the actual root and wall. Keep trials separated and in order.

### Reuse a reference part

Use `printmax library` to find existing models. To regenerate a kit in a new folder, use `printmax sample linework --out my-lines`. Also available through `sample` are `contour`, `seam`, `dimensions`, `support-channel`, `turn-button`, `keyhole`, `nut-trap` and `cable-clip`. Read the generated instructions and retain the nominal dimensions when comparing slicer settings. Use `sample` with `button-release`, `sliding-lock`, `ratchet`, `gears`, `adjustable-hinge`, `gasket` or `leak-cup` for assembly experiments. For `in-place-hinge` and `captive-slider` preserve the two aligned shells in one STL. Check moving gaps, brim and bridging in Preview. These are fixed references. Edit a copy for custom hardware.

Arrange each STL as a separate object for these trials. The peg head and crossbar print flat on the bed. Leave space behind the slotted plate to insert and turn the crossbar. Use the cable clip's rigid test rod before trying a loose cable. These demonstrate geometry, with no load or retention rating.

## Reconstruct a flat replacement

```sh
printmax trace photo.png --width 60 --check-height 30 --tolerance .25 --thickness 4 --out copy
printmax trace photo.png --reference 60 360 660 360 60 --thickness 4 --out copy-ref
```

Use one high-contrast silhouette against a plain background. Hold the camera square to the part, avoid shadows, fill the frame with space around all edges and measure thickness independently. For bright parts on a dark background add `--light-part`. Use measured full width or two pixel points and their known separation in mm on the same plane. Pixel origin is top left. Inspect `outline.png` edge by edge, including every hole. Independently verify another dimension and pin centres. Tiny contours may be filtered. This is a constant-thickness extrusion. Depth variations, perspective correction, hidden faces and threads require additional measurements and modelling.

## Add an interface

```sh
printmax assemble split blank.stl --z 12 --at 10 8 --at 32 16 --diameter 4 --depth 6 --clearance .30 --out sections
printmax assemble hinge --diameter 3 --length 24 --clearance .3 --out joint
printmax assemble screw blank.stl --at 16 14 --diameter 3.4 --wall 2 --out clearance
printmax assemble insert blank.stl --at 16 14 --diameter 4.1 --depth 5 --wall 2 --out pilot
```

These coordinates and hardware dimensions are examples. Supply the actual XY centres. The editor checks a cylindrical material envelope around each vertical feature on one closed solid. A screw gets a straight through clearance hole. An insert gets a straight pilot starting at the top plane. Match the specific insert maker’s pilot shape, boss, installation and depth requirements. Measure head clearance, access, bottom wall and screw engagement separately.

A horizontal [split with separate dowels](https://help.prusa3d.com/article/cut-tool_1779) needs solid material on both sides. Use asymmetric spacing for orientation. Print one dowel per socket pair. Clearance changes bore diameter and shortens each dowel by that amount overall. The generated hinge uses the clearance as both diametral gap and axial gap between knuckles. Its pin needs separate retention. Separate all assembly parts and inspect the bores and supports before fabrication.

## Choose orientation and arrange a plate

```sh
printmax layout a.stl b.stl --copies 3 --groups red white --bed 256 256 256 --margin 10 --spacing 8 --out plates
printmax layout bracket.stl --benchmark-a1 --out alternatives
```

Choose an orientation that preserves strength, mating surfaces and cosmetic faces. Use `--upright` to keep the part’s Z axis or when a trial depends on that direction. Multiple connected components stay upright together. The six principal orientations are screened for usable dimensions and minimal contact or slenderness. The geometric score prioritises reducing projected unsupported columns. It can overcount lower supporting geometry and bridges. Read stability flags even on the selected orientation.

For other setups, use [the actual printer and nozzle](../print-guide/PRINTERS.md) with `--benchmark`, for example `--benchmark --model P1S --nozzle 0.6 --material petg`.

The A1 benchmark screens feasible rotations, then compares automatic normal and tree supports with factory Generic PLA at 0.20 mm, prioritising stability and underside finish, then shorter spans, lower estimated mass and time. The receipt lists rejected and successful slices. Treat this as a per-part estimate. A support-free or custom profile may perform better. Transfer the selected settings, check removal access and re-slice the final arrangement.

Each input stays rigid. Use one group key per input to separate incompatible materials and reduce colour swaps. The packer tests three shelf orders and in-plane quarter turns on rectangular envelopes. It creates simultaneous-print plates. It cannot reserve machine-specific keep-outs or predict the exact support, brim and purge tower footprint. Verify placement in the destination slicer, especially if it recentres a plate. Use [print-send](../print-send/PREFLIGHT.md) only for the final checked job.
