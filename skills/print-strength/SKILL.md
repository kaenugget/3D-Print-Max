---
name: print-strength
description: Compare bending, flex and layer-direction risk in a printed clip, latch, arm or bracket using a measured planar beam model. Use for broken clips, load paths and redesigns. Cannot certify loads or solve arbitrary solid meshes.
---

# Print Strength

Identify what broke, how the part was oriented, which surfaces are held and where force enters. Ask whether the requirement is a fixed insertion distance or a fixed force. Preserve this choice across designs. A softer clip may require less force while losing retention.

1. Use [the sample](clip.json) as a schema. Replace dimensions and material values. Label missing properties as hypothetical, never present example data as a filament rating. If given only a photo or mesh, identify the dimensions and constraints that need confirmation. Do not claim a simulation of the supplied solid.
2. Run `python3 scripts/strength.py --spec case.json --out new-folder` from this skill or `printmax strength --demo --out example`. Open report.html and read results.json. The demo compares a 2.5 mm rim against a 1.2 mm rim at equal insertion displacement.
3. Report the governing member and end, build direction, peak stress, load and travel. Explain how the load path shifts. For forced displacement try freeing a longer strip, easing a sharp root or reducing stiffness. For fixed force try reducing leverage or deepening the section. Make a second case with one justified change. Keep material, clamped locations and load point comparable. Check insertion force, retention and working clearances separately. A render cannot establish that a fillet reduced local stress.
4. Give a physical validation plan. Preserve the full flexible length, clamp geometry, print orientation and settings. Measure push and extraction, check for cracks and permanent set, then repeat under actual temperature and cycling conditions. Stop at unexpected deformation. Refer load-critical or injury-risk applications for qualified engineering review. Never turn a simulated ratio into a rated load or permission to print.

## Input and limits

Nodes are [x,y] in mm with zero-based IDs. Each member is [node A, node B, out-of-plane width, in-plane thickness] for a solid rectangular section. Shared nodes are rigid joints. Crossings without a shared node are disconnected. Clamps fix both translations and rotation. Apply exactly one signed load in x or y, either N or mm. A prescribed displacement leaves the transverse direction and rotation free. Cases share node IDs for the constraints and load.

Build normal z means flat. For x or y builds use axis-aligned members. Material arrays are [elastic modulus MPa, normal stress limit MPa] for loading along the layers and across them. Use measured values for the actual print. Direction selects one effective property pair per member. This is a simplified directional model.

The [Euler–Bernoulli frame](https://teachbooks.tudelft.nl/computational-modelling/structural_linear/euler_bernouilli.html) assumes small deflections, slender members and linear elasticity. It uses axial force and end moments to estimate extreme fibre stress. The nominal ratio is the smallest input limit divided by corresponding stress. Treat warnings as reasons to revisit assumptions. The eight-to-one and 0.1 motion warnings are screening heuristics. No shear, joint stress concentration, thermal load, creep, fatigue, layer peeling, contact, buckling or sliced infill is solved.
