---
name: print-max
description: Coordinate an FDM 3D print from an idea, photo, STL or 3MF through design, slicing, approval, monitoring and recovery. Use for "design and print this", "3D print this", "check this plate", retries or mixed printing tasks. Exclude paper printing and programming output.
---

# 3D Print Max

For rails, retainers and any handed part, [verify direction against the original mate](../print-fit/HANDEDNESS.md). Preserve the fixed frame, use rotations and translations only and check every feature against the final Studio slice with `--mate` and `--handed-spec`. Hold before requesting a go if you cannot prove the intended side.

Start with the owner's goal. Stop at the requested stage. A design request never authorizes sending a job. For a single specialised question use only the relevant skill. Read each linked skill before using it. If the needed skill or evidence is unavailable, explain what remains unchecked.

1. Use [print-guide](../print-guide/SKILL.md) to recall the case, setup and physical results. Ask only for missing constraints that affect the decision. Preserve the source, required faces, dimensions, moving gaps and material intent across stages.
2. For a new design use [print-model](../print-model/SKILL.md). For an existing model or slicer change use [print-edit](../print-edit/SKILL.md) on a copy. Compare orientation, support access and visible faces. For joints and assemblies use [print-fit](../print-fit/SKILL.md) and [print-assembly](../print-assembly/SKILL.md). For loads and thin roots use [print-strength](../print-strength/SKILL.md).
3. Before any print, check the actual sliced plate with [print-send](../print-send/SKILL.md). Carry generated design intent, colour targets, supports, motion and finish checks forward. For mouths, teeth, horns, spikes, recessed roofs, sockets and holes explicitly name the risk in --intent. Inspect [removal evidence](../print-send/SUPPORTS.md#can-the-support-come-out) and compare local blockers, an alternate orientation or a split. Never assume a material pairing guarantees release. If the exit or replacement bridge is uncertain, hold and test a representative cutout.
4. Use [print-inventory](../print-inventory/SKILL.md) for real roll margins and [print-production](../print-production/SKILL.md) for multiple plates or deadlines. Show the current plate, changes, cost in time and material, and unresolved actions. Never request approval while held. For unsupported machines stop at planning.
5. Only print-send can authorize an eligible send after its full checks and the owner's fresh go. Verify the exact active job once. For requested monitoring use [print-watch](../print-watch/SKILL.md) and respect observe-only overrides. For failure use [print-recover](../print-recover/SKILL.md). Recheck revisions from the actual new slice.
6. Finish accounting once per physical run. Ask about cooled fit, support removal and damage. Use printmax review JOB --check supports=pass|mixed|fail|unknown with the actual outcome and optional note. Never infer physical success from a completion message.
