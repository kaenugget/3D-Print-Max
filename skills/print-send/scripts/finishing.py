"""Cosmetic trials. These settings are scoped to a fresh mesh project."""
import json
from pathlib import Path
from slices import SEAMS


def make_plan(mode, surface, material, seam):
    if mode not in ("auto", "smooth", "textured", "iron"):
        raise ValueError("Unknown surface finish")
    family = material.split("-")[0]
    speed = "30" if family == "tpu" else "60"
    textured = mode == "textured"
    if textured and seam == "scarf":
        raise ValueError("Compare texture and scarf separately")
    if mode == "auto" and surface.get("single_layer_trial"):
        seam = seam or "aligned"
    if mode == "iron" and not surface["broad_top"]:
        raise ValueError("No broad highest plane for ironing. Check the show face.")
    iron = mode == "iron" or (mode == "auto" and surface["broad_top"] and family == "pla" and not surface.get("single_layer_trial"))
    if not seam:
        seam = "scarf" if surface["curved_walls"] and family != "tpu" and not textured else "aligned"
    settings = dict(outer_wall_speed=speed, ironing_type="topmost" if iron else "no ironing",
                    fuzzy_skin="external" if textured else "none", **SEAMS[seam])
    if textured:
        settings.update(fuzzy_skin_thickness="0.2", fuzzy_skin_point_distance="0.8", fuzzy_skin_first_layer="0")
    return dict(mode=mode, seam=seam, settings=settings, geometry=surface,
                limits="Trial speeds are requested ceilings. Verify visible faces, strength and fit on a cooled sample.")


def check(plan, cfg, info, overrides):
    expected = plan["settings"]
    issues = []
    for key, value in expected.items():
        if cfg.get(key) not in (value, [value]) or info["settings"].get(key) != [value]:
            issues.append("finish-mismatch-" + key)
        for rows in (overrides, info.get("overrides")):
            if any(row[2] == key and row[3] != value for row in rows or []):
                issues.append("finish-override-" + key)
    if expected["ironing_type"] == "topmost" and not info.get("ironing_layers"):
        issues.append("ironing-path-unverified")
    if plan["seam"] == "scarf" and not info.get("rising_outer_wall_layers"):
        issues.append("scarf-ramp-unverified")
    return sorted(set(issues))


def read(path):
    report = json.loads(Path(path).read_text())
    plan = report.get("finish")
    if not plan or report.get("state") != "review" or plan != make_plan(
        plan["mode"], plan["geometry"], report["material"], plan["seam"]
    ):
        raise ValueError("Use a successful mesh finish review.json")
    return plan
