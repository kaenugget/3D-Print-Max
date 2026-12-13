"""Heuristic for one build surface. Never certifies adhesion."""

import re


def has_brim(path):
    feature = False
    with open(path, "rb") as f:
        for line in f:
            if line.startswith(b"; FEATURE:"):
                feature = line.strip().lower() == b"; feature: brim"
            if (
                feature
                and re.match(rb"G[0123] ", line)
                and re.search(rb" [XY]", line)
                and re.search(rb" E(?:0*\.)?\d*[1-9]", line)
            ):
                return True
    return False


def assess(report, material="", plate="", adhesion="unknown", brim="unknown"):
    s = report["summary"]
    w, d, h = s["size_mm"]
    area = s["bed_contact_mm2"]
    ratio = min(1, area / max(w * d, 0.001))
    slender = s["height_to_base_ratio"]
    warp = any(m in material.upper() for m in ("ABS", "ASA", "PA6", "PA12", "PC", "NYLON"))
    reasons = []
    if area <= 0:
        reasons.append("no contact detected")
    if area < 100 and h > 15:
        reasons.append("small contact area")
    if ratio < 0.08 and h > 25:
        reasons.append("sparse base")
    if slender > 4 and h > 25:
        reasons.append("tall relative to support")
    if warp and (h > 25 or max(w, d) > 80):
        reasons.append("warp-prone material")
    if adhesion == "poor":
        reasons.append("reported poor adhesion")
    solid = (
        area >= 300 and ratio >= 0.7 and slender <= 6 and material.upper() == "PLA" and "PEI" in plate.upper()
    )
    # Brim is evidence of mitigation only when a toolpath was seen for this part.
    mitigated = (
        adhesion != "poor"
        and not warp
        and (solid or (brim == "observed" and area >= 50 and ratio >= 0.25 and slender <= 6))
    )
    warn = bool(reasons) and not mitigated
    report["contact_assessment"] = dict(
        material=material,
        plate=plate,
        adhesion=adhesion,
        brim=brim,
        percent_of_xy_box=round(ratio * 100, 1),
        reasons=reasons,
        warning=warn,
    )
    issues = report["issues"]
    issues[:] = [i for i in issues if i["code"] != "small_bed_contact"]
    if warn:
        suggestion = (
            "Inspect the existing brim and first layer. Consider reorientation or a wider base."
            if brim in ("configured", "observed", "mixed")
            else "Inspect the first layer, adhesion and orientation. Consider an outer brim."
        )
        issues.append(
            dict(
                severity="warning",
                code="small_bed_contact",
                fix_layer="slicer_or_edit",
                summary=f"Bed contact {area:.1f} mm² ({ratio:.1%} of XY box, height/base {slender:.1f}x, brim {brim}). "
                + ", ".join(reasons),
                suggestion=suggestion,
            )
        )
