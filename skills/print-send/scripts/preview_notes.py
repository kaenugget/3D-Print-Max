"""Compare saved Studio settings and offer optional trials. Never edit a job."""
from collections.abc import Mapping, Sequence
from typing import Any

Record = Mapping[str, Any]

LABELS = {
    "enable_support": "Supports",
    "support_top_z_distance": "Support top gap (mm)",
    "support_interface_top_layers": "Support interface layers",
    "support_object_xy_distance": "Support side gap (mm)",
    "brim_type": "Brim",
    "brim_width": "Brim width (mm)",
    "brim_object_gap": "Brim gap (mm)",
    "initial_layer_speed": "First layer (mm/s)",
    "seam_position": "Seam position",
    "seam_slope_type": "Scarf setting",
    "outer_wall_speed": "Outer wall (mm/s)",
    "fuzzy_skin": "Fuzzy skin",
    "wall_loops": "Walls",
    "sparse_infill_density": "Infill",
    "layer_height": "Layer height (mm)",
}


def comparison(job: Record, history: Sequence[Record], decisions: list[dict[str, Any]]) -> dict[str, Any]:
    """Use only the last matching review. Never infer a change from a preset."""
    scope = ("printer", "nozzle", "plate", "case", "name", "items", "routes")
    if not all(job.get(k) for k in scope) or not job.get("sha"):
        return {}
    prior = next((p for p in reversed(history)
                  if all(p.get(k) == job[k] for k in scope)), None)
    if not prior or not prior.get("sha") or prior["sha"] == job["sha"]:
        return {}
    before = (prior.get("brief") or {}).get("settings", {})
    after = job["brief"]["settings"]
    reasons = {d["setting"]: d["reason"] for d in decisions}
    rows = []
    for k in dict.fromkeys([*reasons, *LABELS]):
        if k not in LABELS or not before.get(k) or not after.get(k) or before[k] == after[k]:
            continue
        if k.startswith("support_") and after.get("enable_support") != ["1"]:
            continue
        if k in ("brim_width", "brim_object_gap") and after.get("brim_type") in (None, ["no_brim"]):
            continue
        rows.append(dict(setting=k, label=LABELS[k], before=before[k], after=after[k],
                         reason=reasons.get(k)))
    if not rows:
        return {}
    delta = {}
    for key in ("seconds", "grams"):
        old = prior.get("metrics", {}).get("gui", {}).get(key)
        new = job["metrics"]["gui"].get(key)
        if old is not None and new is not None:
            delta[key] = round(new - old, 2)
    return dict(previous_sha256=prior["sha"], changes=rows, estimate_delta=delta)


def trials(job: Record, requested: list[str]) -> list[str]:
    info = job["brief"]
    cfg = info["settings"]
    tips = []
    if info.get("support_layers") or "support" in requested:
        tips.append("For easier support removal, check the exit path. If supports stick, test one larger top gap step on a cutout and check for sag.")
    brim = cfg.get("brim_type")
    outer = brim in (["outer_only"], ["outer_and_inner"], ["brim_outer_only"], ["brim_outer_and_inner"])
    if outer or info.get("stability") or info.get("previous_adhesion_issue") or "brim" in requested:
        start = "Inspect the outer brim paths." if outer else "Compare an outer brim on a copy."
        tips.append(start + " Check first-layer contact and moving gaps. If removal is difficult, test one larger brim gap step and recheck adhesion.")
    texture = "texture" in requested or "texture" in job.get("features", [])
    if texture and not cfg.get("fuzzy_skin"):
        tips.append("Check the current fuzzy skin setting in Studio before trying texture on a sample.")
    if texture and cfg.get("fuzzy_skin") == ["none"]:
        if job.get("requirements", {}).get("in_place") or info.get("in_place"):
            tips.append("Keep the moving joint smooth. Test any texture on a separate cosmetic sample.")
        else:
            tips.append("To soften visible layer lines, compare our external fuzzy skin preset on a small sample. Keep the first layer, lettering and mating surfaces smooth. Test separately from scarf seams.")
    return tips
