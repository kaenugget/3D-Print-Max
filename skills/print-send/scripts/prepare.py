"""Prepare an offline review packet. No live printer, overwrite or approval."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET

import hardware
import finish_memory
import finishing
import profiles
import settings
import slices
from support_review import summary as support_summary

CLI = Path(__file__).with_name("printmax.py")
ROOT = Path(__file__).resolve().parents[3]
EDIT = ROOT / "skills/print-edit/scripts/printedit.py"
STUDIO = Path(os.environ.get("BAMBU_STUDIO_BIN", "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"))


def configure(sub):
    p = sub.add_parser("prepare", help="Prepare a model for Studio review without sending")
    p.add_argument("model", type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--material", type=str.lower, choices=settings.FILAMENTS)
    p.add_argument("--model", dest="printer_model", help="Installed Studio printer model for a new mesh project")
    p.add_argument("--nozzle", type=float, help="Installed nozzle in mm. Supply with --model.")
    p.add_argument("--spool", help="Use a specific local spool's approved cosmetic trials for this mesh")
    p.add_argument("--printer", help="Owner printer label for local preset lookup")
    p.add_argument("--colour")
    p.add_argument("--slot")
    p.add_argument("--confirm", help="Exact owner-confirmed filament preset")
    p.add_argument("--wall-generator", choices=("arachne", "classic"))
    p.add_argument("--seam", choices=slices.SEAMS, help="Set a mesh trial or require a final project seam policy")
    p.add_argument("--supports", choices=("auto", "off", "tree", "normal"), default="auto")
    p.add_argument("--finish", choices=("auto", "smooth", "iron", "textured"))
    p.add_argument("--show-face", choices=("+X", "+Y", "+Z", "-X", "-Y", "-Z"))
    p.add_argument("--upright", action="store_true", help="Preserve the supplied vertical axis")
    p.add_argument("--correct", action="store_true", help="Run Studio joint trials on private project copies")
    p.add_argument("--in-place-spec", type=Path, help="Joint requirements for moving shells printed together")
    p.add_argument("--share", action="store_true", help="Also make and audit a generic 3MF")
    p.add_argument("--final", type=Path, help="Actual matching Studio plate export for a supplied project")
    p.add_argument("--plate", type=int, default=1)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def call(script, *args, codes=(0,)):
    r = subprocess.run([sys.executable, "-B", script, *args], capture_output=True, text=True, timeout=1200 if "--correct" in args else 300)
    if r.returncode not in codes:
        raise ValueError((r.stderr or r.stdout or "Model processing failed")[-500:])
    return r.stdout


def audit_archive(path):
    metadata, parts, palette = set(), [], set()
    with zipfile.ZipFile(path) as z:
        configs = [n for n in z.namelist() if n.lower().startswith("metadata/")]
        for n in z.namelist():
            if not n.lower().endswith(".model"):
                continue
            for node in ET.fromstring(z.read(n)).iter():
                tag = node.tag.split("}")[-1]
                if tag == "metadata" and (node.text or "").strip():
                    metadata.add(node.get("name", "unknown"))
                if tag == "object":
                    parts.append(node.get("name"))
                if tag == "base":
                    palette.add(node.get("displaycolor", "unknown"))
        cfg = json.loads(z.read("Metadata/project_settings.config")) if "Metadata/project_settings.config" in configs else {}
        setup=None
        try:
            d=hardware.single(cfg)
            first=hardware.number(cfg["initial_layer_print_height"])
            if first > d:
                raise ValueError("Invalid first layer")
            setup=dict(name=cfg["printer_settings_id"],nozzle_mm=d,build_volume_mm=hardware.dimensions(cfg),
                       excluded_area=cfg.get("bed_exclude_area",[]),first_layer_mm=first)
        except hardware.INVALID:
            pass
        return dict(hardware=setup,metadata_fields=sorted(metadata), parts=parts, palette=sorted(palette),
                    config_entries=configs, printer=cfg.get("printer_settings_id"),
                    process=cfg.get("print_settings_id"), filament_entries=cfg.get("filament_settings_id", []),
                    scripts=[k for k, v in cfg.items() if "gcode" in k and v],
                    overrides=slices.overrides(z))


def mesh_reference(a):
    if (a.printer_model is None) != (a.nozzle is None):
        raise ValueError("Supply --model and --nozzle together for a mesh")
    if a.spool is not None and a.printer_model is None:
        import onboarding
        db=json.loads(onboarding.FILE.read_text()) if onboarding.FILE.exists() else {}
        if a.spool.strip() not in db:
            raise ValueError("Unknown spool. Run onboard first.")
        fields=db[a.spool.strip()]["setup"]
        a.printer_model, a.nozzle=fields["model"],fields["nozzle"]
    a.printer_model=a.printer_model or hardware.DEFAULT_MODEL
    if a.nozzle is None:
        a.nozzle=hardware.DEFAULT_NOZZLE
    ref=settings.reference(a.printer_model,a.nozzle,a.material,settings.GOALS["everyday"][0])
    if "unresolved" in ref:
        raise ValueError(ref["machine"] + " - " + ref["unresolved"])
    return ref


def recipe(a, stl, stage, support, finish=None, learned=None):
    learned = learned or {}
    ref = a.reference
    cat = profiles.Catalog(factory_only=True)
    machine=hardware.select(cat,a.printer_model,a.nozzle)
    if machine["name"] != ref["machine"]:
        raise ValueError("Machine changed during preparation")
    names = dict(machine=ref["machine"], process=ref["factory_process"]["name"],
                 filament=ref["factory_filament"]["name"])
    wall = a.wall_generator or "arachne"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        for kind, name in names.items():
            cfg, _ = cat.resolve(kind, name, True)
            for k in ("inherits", "include"):
                cfg.pop(k, None)
            if kind == "process":
                cfg.update(wall_generator=wall, curr_bed_type=ref["bed_type"],
                           enable_support="0" if support == "off" else "1")
                cfg.update(learned)
                cfg.update(finish["settings"] if finish else slices.SEAMS.get(a.seam, {}))
                if support != "off":
                    cfg["support_type"] = support + "(auto)"
            if kind != "machine" and names["machine"] not in cfg.get("compatible_printers", []):
                raise ValueError("The factory profile no longer matches this printer")
            (root / (kind + ".json")).write_text(json.dumps(cfg))
        project = stage / (support + ".3mf")
        r = subprocess.run([STUDIO, "--datadir", root / "data", "--debug", "1",
                            "--load-settings", f"{root}/machine.json;{root}/process.json",
                            "--load-filaments", root / "filament.json",
                            "--slice", "0", "--outputdir", root, "--arrange", "1", "--orient", "0",
                            "--export-3mf", "trial.3mf", stl.resolve()], cwd=root,
                            env=dict(os.environ, HOME=tmp, CFFIXED_USER_HOME=tmp), capture_output=True, timeout=120)
        result = root / "result.json"
        if r.returncode or not result.exists() or json.loads(result.read_text()).get("return_code") != 0:
            raise ValueError("Studio rejected the reference slice. Check the process and material.")
        export = root / "trial.3mf"
        with zipfile.ZipFile(export) as src, zipfile.ZipFile(project, "x", zipfile.ZIP_DEFLATED) as dest:
            for n in src.namelist():
                if ".gcode" in n.lower() or "slice_info" in n.lower() or n in (
                    "Metadata/_rels/model_settings.config.rels", "Metadata/filament_sequence.json"
                ):
                    continue
                payload = src.read(n)
                if n == "Metadata/model_settings.config":
                    xml = ET.fromstring(payload)
                    for plate in xml.findall("plate"):
                        for e in plate.findall("metadata[@key='gcode_file']"):
                            plate.remove(e)
                    payload = ET.tostring(xml)
                dest.writestr(n, payload)
        info = slices.inspect(export, 1, budget=True, foundations=True)
        info["foundations"] = support_summary(info["foundations"])
        requested = dict(printer_settings_id=names["machine"], filament_settings_id=names["filament"],
                         wall_generator=wall, enable_support="0" if support == "off" else "1",
                         nozzle_diameter=f"{a.nozzle:g}", print_settings_id=names["process"],
                         layer_height=str(ref["factory_process"]["layer_height"]),
                         initial_layer_print_height=str(ref["factory_process"]["initial_layer_print_height"]),
                         curr_bed_type=ref["bed_type"])
        requested.update(learned)
        requested.update(slices.SEAMS.get(a.seam, {}))
        if support != "off":
            requested["support_type"] = support + "(auto)"
        with zipfile.ZipFile(project) as saved:
            cfg = json.loads(saved.read("Metadata/project_settings.config"))
        faults = [k for k, v in requested.items() if info["settings"].get(k) != [v]]
        faults.extend("project-" + k for k,v in requested.items() if cfg.get(k) not in ([v],v))
        if finish:
            faults.extend(finishing.check(finish, cfg, info, info["overrides"]))
        if faults or info["errors"] or not info["grams"] or not info["seconds"]:
            raise ValueError("Unverified Studio slice: " + str(faults + info["errors"]))
        with tempfile.TemporaryDirectory() as other:
            check = Path(other)
            subprocess.run([STUDIO, "--datadir", check / "data", "--debug", "1",
                            "--slice", "0", "--outputdir", check, project.resolve()], cwd=check,
                           env=dict(os.environ, HOME=other, CFFIXED_USER_HOME=other),
                           capture_output=True, timeout=120, check=True)
            fresh = slices.inspect(check / "plate_1.gcode", foundations=True)
            fresh["foundations"] = support_summary(fresh["foundations"])
            if fresh["foundations"]["holds"] or info["foundations"]["holds"]:
                raise ValueError("Check local backing in Studio: " + ", ".join(sorted(set(
                    fresh["foundations"]["holds"] + info["foundations"]["holds"]))))
            if finish and finishing.check(finish, cfg, fresh, info["overrides"]):
                raise ValueError("Finish evidence changed on Studio reopen")
            delta = slices.compare(info, fresh)
            if fresh["errors"] or delta["differences"] or set(delta["unassessed"]) - {"overrides"}:
                raise ValueError("Studio reopen mismatch: " + str(delta["differences"] + fresh["errors"]))
        for doc in (info, fresh):
            for key,value in requested.items():
                if doc["settings"].get(key) != [value]:
                    raise ValueError("Hardware or settings changed on reopen: "+key)
            for key, value in learned.items():
                if doc["settings"].get(key) != [value] or any(row[2]==key and row[3]!=value for row in doc["overrides"] or []):
                    raise ValueError("Owner trial setting changed on reopen: " + key)
            if "support_type" in learned and not doc["support_layers"]:
                raise ValueError("No support paths for the remembered release test")
            if learned:
                steps = doc["object_layer_steps"]
                if not steps or any(abs(steps[k]-float(requested["layer_height"])) > .0001 for k in ("min_mm", "max_mm")):
                    raise ValueError("Owner layer steps unverified")
        if (a.seam == "scarf" or learned.get("seam_slope_type") == "external") and not (info["rising_outer_wall_layers"] and fresh["rising_outer_wall_layers"]):
            raise ValueError("No rising outer-wall extrusion confirmed in both slices. Inspect Preview.")
        return dict(project=project.name, project_sha256=digest(project), support=support, slice=info,
                    reopened_slice=fresh)


def support_advice(review):
    review["kits"] = [*review["kits"], "support", "support-channel"]
    review["recommendations"] = [
        "Check how you can reach the supports. Compare release and sag on a small ledge first.",
        *review["recommendations"],
    ]


def run(a):
    import intent
    src = a.model.resolve(strict=True)
    project = src.suffix.lower() == ".3mf"
    if src.suffix.lower() not in (".3mf", ".stl", ".obj") or a.out.exists() or a.out.is_symlink():
        raise ValueError("Use STL, OBJ or 3MF and a new output directory")
    if a.plate < 1 or (not project and (a.final or a.plate != 1 or a.share or not a.material)):
        raise ValueError("Mesh preparation requires --material. Use --final, --plate or --share with a 3MF.")
    if a.correct and (not project or not a.final or not a.in_place_spec or a.share):
        raise ValueError("Use --correct with a private aligned project, --final and --in-place-spec")
    if a.final and a.plate != 1 and not zipfile.is_zipfile(a.final):
        raise ValueError("Use a sliced 3MF to select a numbered plate")
    if project and (a.printer_model is not None or a.nozzle is not None or a.spool is not None or a.finish or a.show_face or a.upright or a.material or a.supports != "auto"):
        raise ValueError("Keep the project settings. Inspect or edit a copy before preparing it.")
    if any((a.printer, a.slot, a.colour, a.confirm)) and (project or not all((a.printer, a.slot, a.colour))):
        raise ValueError("For mesh preset lookup provide --printer, --colour and --slot together")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=a.out.parent) as tmp:
        stage = Path(tmp) / "packet"
        stage.mkdir()
        holds, notes = [], []
        report = dict(source_sha256=digest(src), holds=holds, review=notes,
                      scope="Offline review only. Confirm the actual Studio Preview, routing, settings and preflight before any send.")
        if a.seam or a.finish:
            notes.append("Inspect Preview and the cooled outside wall. Settings alone cannot prove seam placement or finish.")
        source = stage / ("input" + src.suffix.lower())
        shutil.copyfile(src, source)
        label = src.stem
        if project:
            with zipfile.ZipFile(source) as z:
                label += " " + intent.labels(z)
            audit = report["project"] = audit_archive(source)
            setup = audit["hardware"]
            if not setup:
                holds.append("Project hardware unverified. Confirm the nozzle, first layer and bed in Studio. Only use the mesh check for topology.")
        else:
            if a.printer_model is None and a.nozzle is None and a.spool is None:
                notes.append("Using the A1 0.4 mm reference. Set --model and --nozzle for your printer.")
            a.reference=report["factory_reference"]=mesh_reference(a)
            ref=a.reference
            setup=dict(**ref["factory_machine"],first_layer_mm=float(ref["factory_process"]["initial_layer_print_height"]))
            if ref["bed_type"] != "Textured PEI Plate":
                notes.append("Check the selected build plate before printing: "+ref["bed_type"])
        moving = bool(a.in_place_spec or intent.plan.in_place(label))
        if moving:
            notes.append("Keep the model aligned. Inspect first-layer spread, moving gaps and the underside of every bridge.")
        report["hardware"]=setup
        if setup and setup["excluded_area"] not in ([],["0x0"]):
            notes.append("Confirm excluded zones, brim and tower in Studio after arranging.")
        mesh_args, surface_args=[],[]
        if setup:
            bed=[str(v) for v in setup["build_volume_mm"]]
            nozzle_args=["--nozzle",str(setup["nozzle_mm"])]
            mesh_args=[*nozzle_args,"--build-volume",",".join(bed)]
            surface_args=[*nozzle_args,"--bed",*bed,"--first-layer",str(setup["first_layer_mm"])]
        def check(path):
            return json.loads(call(EDIT, "check", path, "--json", *mesh_args, codes=(0, 2)))
        diag = report["input_check"] = check(source)
        s = diag["summary"]
        if not project and not moving and s["inverted_shells"] and s["shells"] == 1 and s["manifold"] and not s["nested_shells"] and not s["uncertain_nesting"]:
            fixed = stage / "corrected.stl"
            report["repair"] = call(EDIT, "repair", source, fixed, "--fix-normals", *nozzle_args)
            diag = report["corrected_check"] = check(fixed)
            if diag["summary"]["size_mm"] != s["size_mm"]:
                holds.append("Repair changed bounds")
            source, s = fixed, diag["summary"]
            notes.append("Compare the repaired winding with the original")
        if not s["manifold"] or s["degenerate_faces"] or s["inverted_shells"] or s["uncertain_nesting"]:
            holds.append("Review mesh defects before repair. Preserve intentional holes and cavities.")
        if s["shells"] > 1:
            notes.append("Inspect separate shells, loose artwork and mating surfaces before assembly.")
            try:
                report["pieces"] = json.loads(call(CLI, "pieces", source, "--out", stage / "pieces"))
                report["pieces"].pop("command", None)
            except (ValueError, subprocess.TimeoutExpired):
                notes.append("Component map unavailable. Inspect individual parts in Studio.")
        if s["overhang_area_mm2"]:
            notes.append("Check unsupported spans and islands even if Studio reports no warnings.")
        report["cosmetic_review"] = {"state":"unassessed", "reason":"Resolve mesh defects before checking cosmetic details."}
        if project:
            try:
                if not setup:
                    raise ValueError("Missing project hardware")
                inspected = json.loads(call(CLI, "surface", source, "--upright", *surface_args))
                report["cosmetic_review"] = dict(state="sampled", scope="Whole 3MF geometry, not plate specific. Check each placement in Studio.", **inspected["surface"])
            except (ValueError, OSError, subprocess.SubprocessError):
                report["cosmetic_review"] = {"state":"unassessed", "reason":"Could not inspect the project geometry. Review each plate in Studio."}
            report["working_copy"] = source.name
            if a.share:
                share = stage / "share.3mf"
                report["export"] = call(EDIT, "export-generic", source, share)
                clean = report["share"] = audit_archive(share)
                report["share_check"] = check(share)
                if any(report["share_check"]["summary"].get(k) != s.get(k)
                       for k in ("triangles", "size_mm", "shells")):
                    holds.append("Share geometry summary changed. Inspect the copy.")
                if clean["config_entries"] or set(clean["metadata_fields"]) - {"Application"}:
                    holds.append("Review residual metadata in the share copy")
                if not clean["palette"]:
                    notes.append("No standard base colours in this copy. Confirm colour assignments separately.")
                notes.append("Verify part labels and colours. Painted faces may lose assignments.")
            if not a.final:
                holds.append("Studio export required to verify actual settings, tools and bridges")
            else:
                original_final = digest(a.final)
                info = slices.inspect(a.final, a.plate, foundations=True)
                info["foundations"] = support_summary(info["foundations"])
                holds.extend(info["foundations"]["holds"])
                if digest(a.final) != original_final:
                    raise ValueError("Studio export changed during verification")
                report["final"] = info
                report["final_export_sha256"] = original_final
                holds.extend(info["errors"])
                if not audit["printer"] or not info["targets"]:
                    holds.append("Missing project profile or depositing tools")
                if setup and (info["settings"].get("printer_settings_id") != [setup["name"]]
                              or info["settings"].get("nozzle_diameter") != [f'{setup["nozzle_mm"]:g}']):
                    holds.append("Final printer or nozzle differs from the project")
                report["changes"] = slices.sequence(info, {})
                with zipfile.ZipFile(source) as z:
                    cfg = json.loads(z.read("Metadata/project_settings.config")) if "Metadata/project_settings.config" in z.namelist() else {}
                report["settings_review"] = slices.review_settings(cfg, info, a.wall_generator, audit["overrides"], a.seam)
                holds.extend(report["settings_review"]["issues"])
                notes.append("Confirm the final export belongs to this project and plate before preflight.")
        elif not holds:
            if a.printer_model:
                surface_args.extend(["--model",a.printer_model])
            layout = json.loads(call(CLI, "layout", source, "--out", stage / "layout",
                                     "--surface", *surface_args,
                                     *(["--show-face=" + a.show_face] if a.show_face else []),
                                     *(["--upright"] if a.upright or moving else [])))
            placed = report["orientation"] = layout["plates"][0]["placements"][0]["orientation"]
            report["cosmetic_review"] = dict(state="sampled", **placed["surface"])
            if placed["projected_overhang_mm2"] > 1:
                support_advice(report["cosmetic_review"])
            if placed["stability_risk"] or s["shells"] > 1:
                holds.append("Confirm stability and component placement before printing")
            finish = None
            if a.finish:
                report["material"] = a.material
                finish = report["finish"] = finishing.make_plan(a.finish, placed["surface"], a.material, a.seam, setup["name"])
                notes.append("Check the join in Preview. Seam painting and adaptive layers remain manual.")
                if a.finish == "textured":
                    notes.append("Texture applies to the exterior. Exclude threads, logos and mating surfaces before use.")
            choices = [a.supports]
            if a.supports == "auto":
                choices = ["normal", "tree"] if not moving and placed["projected_overhang_mm2"] > 1 and s["shells"] == 1 else ["off"]
                if s["shells"] > 1:
                    notes.append("Auto supports withheld for multiple shells. Inspect moving gaps and bridges before choosing supports.")
            learned = {}
            if a.spool is not None:
                memory = report["finish_memory"] = finish_memory.lookup(a, placed["surface"], choices)
                choices, learned = memory["supports"], memory["settings"]
                notes.extend(memory["notes"])
                if learned:
                    notes.append("Compare the remembered trial settings with your final Studio slice and check a cooled sample.")
            trials = report["trials"] = []
            for support in choices:
                try:
                    trials.append(recipe(a, stage / "layout/plate-1.stl", stage, support, finish, learned))
                except (ValueError, OSError, subprocess.SubprocessError) as exc:
                    trials.append(dict(support=support, error=str(exc)))
            valid = [t for t in trials if "slice" in t]
            if not valid:
                holds.append("No verified reference slice")
                holds.extend(t["error"] for t in trials if "error" in t)
            else:
                best = min(valid, key=lambda t: (t["slice"]["grams"], t["slice"]["seconds"]))
                report["working_copy"] = best["project"]
                report["reference"] = best["slice"]
                if a.printer:
                    machine = best["slice"]["settings"]["printer_settings_id"][0]
                    material = best["slice"]["settings"]["filament_type"][0]
                    pick = report["owner_profile"] = hardware.catalog_for(machine).choose(
                        a.printer, machine, material, a.colour, a.slot, a.confirm)
                    if not pick["selected"]:
                        holds.append("Confirm a single matching owner preset")
                    else:
                        notes.append("Select " + pick["selected"]["preset"] + " in Studio and repeat preflight.")
                notes.append("Factory colour is a placeholder. Match your actual spool and reslice in Studio.")
                notes.append(f"Factory {setup['name']} reference, lowest estimated grams among verified trials. Check finish, spool, strength and release.")
        if moving:
            joint = json.loads(call(CLI, "in-place", source, "--out", stage / "joint",
                                    *(["--correct"] if a.correct else []),
                                    *(["--spec", a.in_place_spec] if a.in_place_spec else []),
                                    *(["--slice", a.final, "--plate", str(a.plate)] if a.in_place_spec and a.final else []),
                                    codes=(0, 2)))
            report["in_place"] = joint
            holds.extend(joint["holds"])
            notes.append(joint["next_step"])
            if a.final and a.in_place_spec and digest(a.final) != report["final_export_sha256"]:
                raise ValueError("Studio export changed during joint checks")
        if digest(src) != report["source_sha256"] or digest(stage / ("input" + src.suffix.lower())) != report["source_sha256"]:
            raise ValueError("Input changed during preparation")
        cosmetic = report["cosmetic_review"]
        if cosmetic["state"] == "unassessed":
            notes.append(cosmetic["reason"])
        elif project and s["overhang_area_mm2"]:
            support_advice(cosmetic)
        report["state"] = "hold" if holds else "review"
        (stage / "review.json").write_text(json.dumps(report, indent=2, allow_nan=False))
        stage.rename(a.out)
    info = report.get("reference", report.get("final", {}))
    return dict(state=report["state"], hardware=setup, holds=holds, review=notes, project=report.get("working_copy"),
                packet=str(a.out.resolve()), report=str((a.out / "review.json").resolve()),
                cosmetic_review=cosmetic, finish_memory=report.get("finish_memory"),
                layer_steps=info.get("layer_steps"), finish=report.get("finish"), ironing_layers=info.get("ironing_layers"),
                settings=info.get("settings"), bridge_layers=info.get("bridge_layers"),
                rising_outer_wall_layers=info.get("rising_outer_wall_layers"),
                seconds=info.get("seconds"), grams=info.get("grams"))
