"""Reuse only owner-selected, slice-backed cosmetic choices in offline mesh trials."""

import json

import hardware
import profiles
import slices

GROUP = {
    "linework": "paths",
    "contour": "steps",
    "seam": "join",
    "support": "release",
    "support-channel": "release",
}
MACHINE = "Bambu Lab A1 0.4 nozzle"
BED = "Textured PEI Plate"


SUPPORT_OPTIONS = {
    "support_style": (
        "tree_slim",
        "tree_strong",
        "default",
        "grid",
        "snug",
        "organic",
        "tree_hybrid",
    ),
    "support_object_xy_distance": ("0.3", "0.35", "0.4", "0.5"),
}


def heights(ref):
    machine=ref.get("factory_machine")
    if machine:
        return tuple(f"{n:g}" for n in machine["layer_heights_mm"])
    return ("0.12","0.16","0.2") if ref["machine"]==MACHINE else ()


def top_gaps(ref):
    stock=(ref.get("factory_process") or {}).get("support_top_z_distance")
    return ("0.2", "0.24", "0.28") + ((str(stock),) if stock else ())


def evidence(test, doc, ref=None):
    """Extract a small typed choice. Never merge arbitrary G-code header fields."""
    cfg = doc["settings"]
    ref=ref or dict(machine=MACHINE)
    bed=ref.get("bed_type", BED if ref["machine"]==MACHINE else None)
    nozzle=ref["machine"].rsplit(" ",2)[1]
    if (
        cfg.get("curr_bed_type") != [bed]
        or cfg.get("printer_settings_id") != [ref["machine"]]
        or cfg.get("nozzle_diameter") != [nozzle]
        or doc["errors"]
        or any(key != "extruder" for _, _, key, _ in doc.get("overrides") or [])
    ):
        raise ValueError(
            "Use one calibration slice for the same printer, nozzle and plate without setting overrides"
        )

    def choice(key, allowed):
        for value in allowed:
            if cfg.get(key) == [value]:
                return value
        raise ValueError("Unsupported or missing trial setting " + key)

    height = choice("layer_height", heights(ref))
    steps = doc.get("object_layer_steps")
    if not steps or any(
        abs(steps[key] - float(height)) > 0.0001 for key in ("min_mm", "max_mm")
    ):
        raise ValueError("Use a constant, verified layer height after the first layer")
    group = GROUP.get(test)
    if group == "steps":
        return {"height": height}
    if group == "paths":
        return dict(
            height=height, wall=choice("wall_generator", ("arachne", "classic"))
        )
    if group == "join":
        for name, settings in slices.SEAMS.items():
            if all(cfg.get(k) == [v] for k, v in settings.items()) and (
                name != "scarf" or doc.get("rising_outer_wall_layers")
            ):
                return dict(height=height, seam=name)
        raise ValueError("Use a verified aligned, back or contour scarf trial")
    if (
        group == "release"
        and cfg.get("enable_support") == ["1"]
        and doc.get("support_layers")
    ):
        return dict(
            height=height,
            support=choice("support_type", ("tree(auto)", "normal(auto)")),
            gap=choice("support_top_z_distance", top_gaps(ref)),
            interface=choice("support_interface_top_layers", ("1", "2", "3")),
            extras={
                key: choice(key, allowed)
                for key, allowed in SUPPORT_OPTIONS.items()
                if key in cfg
            },
        )
    raise ValueError(
        "Choose contour, seam, linework or a supported ledge/channel trial"
    )


def current(a, entry, resolved):
    fields = entry["setup"]
    expected = getattr(a, "reference", None)
    if (
        fields["material"] != a.material
        or resolved["reference"]["machine"] != hardware.machine_name(fields.get("model","A1"),fields["nozzle"])
        or (expected is not None and any(expected.get(k)!=resolved["reference"].get(k)
            for k in ("machine","factory_process","factory_filament","bed_type")))
        or fields["condition"] != "dry"
        or resolved["reference"].get("unresolved")
        or resolved["holds"]
        or not resolved["selected"]
        or entry["context_id"] != resolved["context_id"]
    ):
        raise ValueError(
            "Spool, material or installed setup unverified. Check onboard before reusing a finish."
        )
    if (
        a.printer
        and (
            a.printer != fields["printer"]
            or a.slot.upper() != fields["slot"].upper()
            or profiles.colour(a.colour) != fields["colour"]
        )
    ) or (a.confirm and a.confirm != resolved["selected"]["preset"]):
        raise ValueError(
            "Requested printer, slot, colour or preset conflicts with this spool"
        )


def lookup(a, surface, supports):
    import onboarding

    entry = (
        json.loads(onboarding.FILE.read_text()).get(a.spool.strip())
        if onboarding.FILE.exists()
        else None
    )
    if not entry:
        raise ValueError("Unknown spool. Run onboard first.")
    fields = entry["setup"]
    live = onboarding.resolve(fields)
    current(a, entry, live)
    ref = live["reference"]
    baseline=(ref.get("factory_process") or {}).get("layer_height","0.2")
    latest = {}
    for row in entry["history"]:
        if row["context_id"] != entry["context_id"] or row["test"] in onboarding.NATIVE:
            latest.clear()
            continue
        group = GROUP.get(row["test"])
        if group:
            latest[group] = row
    changes = {}
    notes = []
    evidence_ids = {}
    kits = surface["kits"]
    # A contour result can change the layer schedule. Other choices must match it.
    for group in ("steps", "paths", "join", "release"):
        row = latest.get(group)
        if not row or row["result"] != "pass" or not row.get("reuse"):
            continue
        trial = row["reuse"]
        test = row["test"]
        if row.get("orientation") != surface["up"] or not row.get("slice_sha256"):
            notes.append(test + " skipped. Check orientation and slice evidence.")
            continue
        height = trial["height"]
        if height not in heights(ref) or (
            group != "steps" and height != changes.get("layer_height", baseline)
        ):
            notes.append(test + " skipped. Different layer height.")
            continue
        if group == "steps" and "contour" in kits:
            changes["layer_height"] = height
        elif (
            group == "paths"
            and "linework" in kits
            and not a.wall_generator
            and trial["wall"] in ("classic", "arachne")
        ):
            changes["wall_generator"] = trial["wall"]
        elif (
            group == "join"
            and "seam" in kits
            and not (a.finish or a.seam)
            and trial["seam"] in slices.SEAMS
        ):
            changes.update(slices.SEAMS[trial["seam"]])
        elif (
            group == "release"
            and trial["support"] in ("tree(auto)", "normal(auto)")
            and trial["support"].split("(")[0] in supports
            and trial["gap"] in top_gaps(ref)
            and trial["interface"] in ("1", "2", "3")
        ):
            for key, value in trial.get("extras", {}).items():
                if value not in SUPPORT_OPTIONS.get(key, ()):
                    raise ValueError("Unsupported saved support option")
                changes[key] = value
            changes.update(
                support_type=trial["support"],
                support_top_z_distance=trial["gap"],
                support_interface_top_layers=trial["interface"],
            )
        else:
            notes.append(
                test + " skipped. Check the model features or explicit options."
            )
            continue
        evidence_ids[test] = row["slice_sha256"]
    if "support_type" in changes:
        supports = [changes["support_type"].split("(")[0]]
    return dict(
        settings=changes,
        supports=supports,
        evidence=evidence_ids,
        notes=notes,
        scope="Owner trial on this roll. Recheck the factory reference in Preview with the actual spool and profile.",
    )
