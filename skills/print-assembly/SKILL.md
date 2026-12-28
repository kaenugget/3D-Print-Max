---
name: print-assembly
description: Plan multi-part FDM builds, check straight insertion and driver access, verify magnet pairs, list printed parts and purchased hardware, and animate assembly or a product turnaround. Includes diffuser and cable review.
---

# Build it in order

Start with the final assembled coordinate system in mm. Identify each printed piece and hardware instance, how it is held, and the order someone can actually install it. Ask for unknown fastener lengths, polarity, mounting faces or tool reach. Use measured dimensions from the model or drawing. Label approximations. Never infer a fit from a thumbnail.

Copy [lamp.json](lamp.json) as a template. Run `printmax assembly --spec plan.json --out new-folder` or `python3 scripts/assembly.py --demo --out new-folder` from this skill. Open report.html, read results.json and show the user the assembly order, shopping list, first conflict, assumptions and next test. Exit 2 means review holds, 1 means invalid or unassessed and 0 means no detected holds within scope. The example deliberately leaves two physical checks open.

## Prepare the plan

- Give each part a unique name, kind print or buy, shared item label for identical units, #RRGGBB color and one or more solid boxes [xmin,ymin,zmin,xmax,ymax,zmax]. Leave holes open by splitting solids into rails. Include real clearance allowances in the envelopes. Show purchased parts and routed cable volumes too.
- First offset is zero. Each later offset is the translation from seated to starting position on one axis. Start outside the whole obstacle field. The checker sweeps continuously back to zero against earlier pieces. Exact touching is allowed. Include an optional tool box spanning the full driver approach, shaft and handle. It checks earlier pieces only. Check the fastener's own recess separately. A different order or approach can free a blocked screw. Recheck the revised sequence.
- For each magnet pair, a is on the low side of the specified axis, b on the high side. Set pole on each part to the facing pole. Supply max_gap in mm from your design. Use mount surface or pocket. For pocket add pockets keyed by both names with cavity boxes in final coordinates. A flush face can trigger a conservative margin hold. Check actual openings, retention, access, polarity in every permitted orientation and pull force with print-fit. For captured inserts use print-send to verify the sliced pause before closure.
- For lighting declare the shade and cable part names, actual wall thickness and coupon candidates. Compare same-spool samples using the intended wall paths and orientation. Look for pinholes, hotspots and colour shifts. Check bend radius, connector access, heat dissipation and manufacturer limits separately. Set optical_test and thermal_test true only with recorded physical evidence. These fields are user attestations. No electrical or thermal simulation.

## Present the result

Use Explode to inspect declared starts, Play to insert sequentially, drag to rotate and scrub to inspect a step. Turntable rotates the completed diagram. Save film records the sequence and turntable in browsers with canvas recording. Keep the tab active until download. The diagram uses simplified envelopes and approximate face ordering. Use the original CAD for finish renders.

This model cannot verify rotations, hidden geometry, loose parts, friction, strength or flexible routing. Compare against the actual meshes with print-fit, check deflection with print-strength where applicable and review sliced paths before printing. Never send a print based on this report alone.
