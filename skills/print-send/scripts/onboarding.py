"""Private spool history and targeted calibration packets. No printer control."""
import argparse
import datetime as dt
import json
import math
import re
import shutil
import struct
import tempfile
import zipfile
from pathlib import Path

import hardware
import finish_memory
import printlog
import profiles
import settings
import slices
import workbench

MODES = {
    "quick": "first-layer corner",
    "standard": "first-layer temperature dynamics flow-ratio flow-tile stringing",
    "precision": "first-layer dynamics flow-ratio flow-tile dimensions slide fit",
    "cosmetic": "first-layer flow-tile linework swatch verified-colour contour seam ironing texture support support-channel",
    "performance": "first-layer temperature max-flow dynamics flow-ratio stringing bridge overhang",
}
NATIVE = {
    "temperature": ("nozzle_temperature", "Use a slicer temperature tower inside the spool label range. Check each band in Preview. Compare bridges, strings and cooled layer strength."),
    "dynamics": ("pressure_advance", "Use Studio Flow Dynamics where supported. Compare corners and line ends. Record a saved K value only, never infer it from startup compensation."),
    "flow-ratio": ("filament_flow_ratio", "Use Studio Flow Rate patch calibration. Inspect and feel the top. Record the final ratio, not the patch offset."),
    "max-flow": ("filament_max_volumetric_speed", "Use a slicer volumetric sweep with the exact machine profile. Inspect actual flow in Preview. Record a conservative tested limit in mm³/s below the first defect."),
}
TESTS = set(NATIVE) | set(workbench.MODELS)
FILE = Path(printlog.HOME) / "spools.json"


def configure(sub):
    p = sub.add_parser("onboard", help="Plan calibration and save a private spool passport")
    p.add_argument("--spool", required=True, help="Unique local name including lot or roll number")
    for key in ("brand", "printer", "model", "colour", "slot"):
        p.add_argument("--" + key, required=True)
    p.add_argument("--material", type=str.lower, choices=settings.FILAMENTS, required=True)
    p.add_argument("--nozzle", type=float, required=True)
    p.add_argument("--condition", choices=("unknown", "dry", "suspect"), default="unknown")
    p.add_argument("--range", nargs=2, type=int, metavar=("LOW_C", "HIGH_C"), help="Spool label limits")
    p.add_argument("--confirm", help="Exact owner-confirmed installed preset")
    p.add_argument("--setup", help="Plate, feed path, nozzle changes and other setup notes")
    p.add_argument("--mode", choices=(*MODES, "full"), default="standard")
    p.add_argument("--out", type=Path, help="Prepare outstanding sample files in a new directory")
    p = sub.add_parser("filament", help="Inspect local passports or record cooled test results")
    verbs = p.add_subparsers(dest="action", required=True)
    verbs.add_parser("list")
    verbs.add_parser("show").add_argument("spool")
    p = verbs.add_parser("record")
    p.add_argument("--remember", action="store_true", help="Reuse this passed cosmetic test in matching offline mesh trials")
    p.add_argument("--orientation", choices=("+X","-X","+Y","-Y","+Z","-Z"),help="Model axis facing up on this test")
    p.add_argument("spool")
    p.add_argument("test", choices=sorted(TESTS))
    p.add_argument("result", choices=("pass", "mixed", "fail"))
    p.add_argument("--note", required=True)
    p.add_argument("--value", type=float, help="Final measured setting for a native test")
    p.add_argument("--slice", type=Path, help="Optional exported Bambu evidence for single-spool tests")
    p.add_argument("--plate", type=int, default=1)


def context(a):
    keys = ("brand", "material", "colour", "printer", "model", "nozzle", "slot",
            "condition", "range", "setup", "confirm")
    fields = {k: getattr(a, k) for k in keys}
    if any(isinstance(v, str) and not v.strip() for v in fields.values()):
        raise ValueError("Use nonempty spool and hardware details")
    if a.range and not 0 < a.range[0] < a.range[1]:
        raise ValueError("Supply the lower then upper temperature printed on the spool")
    if not re.fullmatch(r"#[0-9a-f]{6}|white|black", a.colour.lower()):
        raise ValueError("Supply the spool colour as #RRGGBB, white or black")
    fields["colour"] = profiles.colour(a.colour)
    hardware.diameter(a.nozzle)
    hardware.model_name(a.model)
    return fields


def resolve(fields):
    ref = settings.run(argparse.Namespace(goal="everyday", material=fields["material"],
                                         model=fields["model"], nozzle=fields["nozzle"]))
    family = fields["material"].split("-")[0].upper()
    preset = hardware.catalog_for(ref["machine"]).choose(fields["printer"], ref["machine"], family,
                                       fields["colour"], fields["slot"], fields["confirm"])
    choice = preset["selected"]
    limits = fields["range"]
    holds = []
    if ref.get("unresolved"):
        holds.append(ref["unresolved"])
    if fields["condition"] != "dry":
        holds.append("Check moisture and confirm dry condition before tuning. Follow the spool maker's drying guidance.")
    if family == "TPU" and fields["material"] != "tpu-ams" and fields["slot"].lower() != "external":
        holds.append("Use external feed for ordinary TPU. Verify the exact product and feeder.")
    if not choice:
        holds.append("Confirm the exact installed spool profile. A generic profile is only a reference.")
    elif limits and any(not limits[0] <= t <= limits[1] for t in choice["temperatures"]):
        holds.append("Installed temperatures conflict with the spool label.")

    process = ref.get("factory_process")
    # Preserve previously observed A1 results only for the original layer and plate.
    if (ref["machine"] == finish_memory.MACHINE and ref.get("bed_type")==finish_memory.BED and process
            and process["initial_layer_print_height"]=="0.2"):
        process={k:v for k,v in process.items() if k!="initial_layer_print_height" and not k.startswith("support_")}
    stamp = profiles.fingerprint([fields, choice, ref.get("factory_filament"), process,
                                  [e for e in printlog.read() if e.get("printer") == fields["printer"]
                                   and e.get("event") in printlog.EVENTS]])
    return dict(reference=ref, selected=choice, holds=holds, context_id=stamp)


def plan(entry, resolved):
    fields = entry["setup"]
    mode = entry["mode"]
    order = " ".join(MODES[m] for m in ("performance", "standard", "precision", "cosmetic")) if mode == "full" else MODES[mode]
    if fields["material"].startswith("tpu"):
        order += " flex"
    records = [r for r in entry["history"] if r["context_id"] == resolved["context_id"]]
    # A later adjustment invalidates earlier downstream observations in this setup.
    latest = {}
    sequence = list(dict.fromkeys(order.split()))
    for row in records:
        test = row["test"]
        if test in NATIVE and test in sequence:
            for downstream in sequence[sequence.index(test)+1:]:
                latest.pop(downstream, None)
        latest[test] = row
    if "temperature" in order and not fields["range"]:
        resolved["holds"].append("Read the spool temperature limits before a temperature sweep.")
    steps, draft = [], {}
    reference = workbench.EX / "filament-slices.json"
    estimates = json.loads(reference.read_text()) if reference.is_file() else {}
    sample_costs = {}
    if estimates.get("machine") == resolved["reference"]["machine"]:
        for name, row in estimates["samples"].items():
            model = workbench.EX / name / (name + ".stl")
            product = settings.FILAMENTS[fields["material"]]
            if product in row and model.is_file() and workbench.digest(model) == row["sha256"]:
                sample_costs[name] = row[product]
    for name in sequence:
        last = latest.get(name)
        if name in NATIVE:
            key, instruction = NATIVE[name]
            if name == "dynamics" and fields["material"].startswith("tpu"):
                instruction = "Check feeder and calibration support for this TPU. Use a compatible manual line test. Skip unsupported automatic routines."
        else:
            instruction = workbench.MODELS[name]
        passed = last and last["result"] == "pass" and fields["condition"] == "dry"
        if passed and name in NATIVE and last.get("value") is not None:
            draft[key] = last["value"]
        steps.append(dict(test=name, method="slicer" if name in NATIVE else "sample",
                          status="observed-pass" if passed else "review" if last else "pending",
                          instruction=instruction, reference_slice=sample_costs.get(name)))
    return dict(spool=entry["spool"], setup=fields, mode=mode, **resolved, steps=steps,
                next_test=next((s["test"] for s in steps if s["status"] != "observed-pass"), None),
                historical_results=len(entry["history"]) - len(records),
                owner_reported_settings=draft,
                estimate_scope=("Factory A1 0.4, 0.20 mm Standard, textured PEI. One sample per plate. Missing estimates need a fresh slice."
                                if sample_costs else "Slice each sample on this setup before estimating cost and time."),
                scope="Local observations only. Verify the actual preset, plate and slice before sending. No calibration applied or print started.")


def record(a, entry, resolved):
    if not a.note.strip() or not 1 <= a.plate or (a.plate != 1 and (not a.slice or not zipfile.is_zipfile(a.slice))):
        raise ValueError("Supply an observation and a valid plate")
    fields = entry["setup"]
    if entry["context_id"] != resolved["context_id"]:
        raise ValueError("Setup or installed profile changed. Run onboard again before recording.")
    if a.result == "pass" and a.test in NATIVE and a.value is None:
        raise ValueError("Record the final setting for a passed native calibration")
    if a.value is not None:
        if a.test not in NATIVE or not math.isfinite(a.value) or a.value < 0 or (a.value == 0 and a.test != "dynamics"):
            raise ValueError("Use a valid final value for a native calibration")
        if a.test == "temperature" and not (fields["range"] and fields["range"][0] <= a.value <= fields["range"][1]):
            raise ValueError("Temperature must be within the recorded spool limits")
    row = dict(test=a.test, result=a.result, orientation=a.orientation, note=a.note.strip(), value=a.value,
               at=dt.datetime.now(dt.timezone.utc).isoformat(), context_id=entry["context_id"],
               evidence="owner observation")
    if a.slice:
        doc = slices.inspect(a.slice, a.plate)
        cfg = doc["settings"]
        if (doc["errors"] or len(doc["targets"]) != 1
                or cfg.get("printer_settings_id") != [resolved["reference"]["machine"]]
                or cfg.get("nozzle_diameter") != [f'{fields["nozzle"]:g}']):
            raise ValueError("Expected a matching single-spool plate with verified toolpaths")
        tool = int(next(iter(doc["targets"])))
        if (profiles.at(cfg.get("filament_type"), tool) != fields["material"].split("-")[0].upper()
                or profiles.colour(profiles.at(cfg.get("filament_colour"), tool) or "") != fields["colour"]
                or (resolved["selected"] and profiles.at(cfg.get("filament_settings_id"), tool) != resolved["selected"]["preset"])):
            raise ValueError("Slice filament does not match this passport")
        row.update(slice_sha256=doc["sha256"], slice_settings=cfg, targets=doc["targets"])
    if a.remember:
        if (not a.orientation or not a.slice or a.result!="pass" or resolved["holds"]
                or not resolved["selected"] or resolved["reference"].get("unresolved")):
            raise ValueError("Remember only a cooled pass with --orientation, --slice and a verified dry spool setup")
        row["reuse"] = finish_memory.evidence(a.test, doc, resolved["reference"])
    entry["history"].append(row)
    return row


def adapt_sample(name, step, process):
    """Map the exact Z stations in the bundled calibration solids to whole layers."""
    first = float(process["initial_layer_print_height"])
    h = float(process["layer_height"])
    if name == "first-layer":
        step["instructions"] = f"Use a {first:g} mm first layer. Confirm exactly one layer in Preview and check for lift."
        return {0:0, .2:first}
    if name == "swatch":
        step["instructions"] = f"Start at {first:g} mm then use {h:g} mm layers. Compare steps 1 to 5 over white and black."
        return {0:0, **{i/5:first+(i-1)*h for i in range(1,6)}}
    base = first+math.ceil(1.2/h)*h
    step["instructions"] = (f"Import both STLs together as parts of ONE object, preserving XYZ. Assign each filament. "
        f"Start at {first:g} mm then use {h:g} mm layers. Verify 2, 3 and 4 solid artwork layers from left to right "
        f"({2*h:g}, {3*h:g}, {4*h:g} mm). Check the backing and opacity after cooling.")
    return {0:0, 1.28:base, 1.4:base+h, 1.52:base+2*h, 1.76:base+4*h}


def write_sample(source, target, levels):
    data=bytearray(source.read_bytes())
    if len(data) != 84 + struct.unpack_from("<I",data,80)[0]*50:
        raise ValueError("Expected the original binary sample")
    for start in range(84,len(data),50):
        for offset in (20,32,44):
            z=round(struct.unpack_from("<f",data,start+offset)[0],5)
            if z not in levels:
                raise ValueError("Unexpected calibration step")
            struct.pack_into("<f",data,start+offset,levels[z])
    target.write_bytes(data)


def packet(out, result):
    if out.exists() or out.is_symlink():
        raise ValueError("Choose a new packet folder")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "kit"
        stage.mkdir()
        for step in result["steps"]:
            if step["method"] != "sample" or step["status"] == "observed-pass":
                continue
            name = step["test"]
            kit = workbench.run(argparse.Namespace(cmd="library", kind=name))
            folder = stage / name
            folder.mkdir()
            step["instructions"] = kit["instructions"]
            step["files"] = []
            ref=result["reference"]
            levels=None
            if ref["machine"] != finish_memory.MACHINE and name in ("first-layer","swatch","verified-colour"):
                if not ref.get("factory_process"):
                    step["instructions"]="Resolve a compatible initial and regular layer height in Studio before making this sample."
                    continue
                levels=adapt_sample(name,step,ref["factory_process"])
            for file in kit["files"]:
                f = Path(file)
                if levels:
                    if f.suffix != ".stl":
                        continue
                    write_sample(f,folder/f.name,levels)
                elif name=="verified-colour" and f.suffix != ".3mf":
                    continue
                else:
                    shutil.copyfile(f, folder / f.name)
                step["files"].append(str(Path(name) / f.name))
        (stage / "plan.json").write_text(json.dumps(result, indent=2))
        stage.rename(out)


def run(a):
    with printlog.locked():
        db = json.loads(FILE.read_text()) if FILE.exists() else {}
        if a.cmd == "filament" and a.action == "list":
            return dict(spools=sorted(db))
        name = a.spool.strip()
        if not name:
            raise ValueError("Supply a spool name")
        entry = db.get(name)
        if a.cmd == "onboard":
            fields = context(a)
            if entry and any(entry["setup"][k] != fields[k] for k in ("brand", "material", "colour")):
                raise ValueError("Use a new spool name when the brand, product or colour changes")
            entry = db.setdefault(name, dict(spool=name, history=[]))
            entry.update(setup=fields, mode=a.mode)
        elif not entry:
            raise ValueError("Unknown spool. Run onboard first.")
        resolved = resolve(entry["setup"])
        if a.cmd == "filament":
            if a.action == "show":
                return dict(**plan(entry, resolved), history=entry["history"])
            result = record(a, entry, resolved)
        else:
            entry["context_id"] = resolved["context_id"]
            result = plan(entry, resolved)
            if a.out:
                packet(a.out, result)
                result["packet"] = str(a.out)
        printlog.atomic(FILE, json.dumps(db, indent=2, allow_nan=False))
        return result
