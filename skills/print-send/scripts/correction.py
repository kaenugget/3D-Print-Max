"""One bounded correction on a new Studio project, with a fresh offline slice."""

import json
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile

import operations
import slices

CONFIG = "Metadata/project_settings.config"


def configure(sub):
    p = sub.add_parser(
        "correct", help="Reapply an approved recipe to a new copy and check one fresh CLI slice"
    )
    p.add_argument("--project", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--plate", type=int, default=1)
    p.add_argument("--wall-generator", choices=("arachne", "classic"))
    p.add_argument("--seam", choices=slices.SEAMS)
    p.add_argument("--support-report", type=Path)


def patch(source, target, requested, *, support_trial=False):
    with zipfile.ZipFile(source) as src:
        if len(set(src.namelist())) != len(src.namelist()):
            raise ValueError("Ambiguous archive entries")
        cfg = json.loads(src.read(CONFIG))
        overrides = slices.overrides(src)
        if support_trial and not requested.keys() <= {"bridge_no_support", "support_on_build_plate_only", "enable_support", "support_threshold_angle", "support_type", "support_style"}:
            raise ValueError("Only support settings may change in a trial")
        if overrides is None or (not support_trial and any(k in requested and requested[k] != v for _, _, k, v in overrides)):
            raise ValueError("Review missing or conflicting object settings in Studio")
        changes = {k: dict(before=cfg.get(k), after=v) for k, v in requested.items() if cfg.get(k) != v}
        if support_trial:
            for oid, part, key, value in overrides:
                if key in requested and value != requested[key]:
                    changes[f"object/{oid}/{part}/{key}"] = dict(before=value, after=requested[key])
        if not changes:
            raise ValueError("Requested settings already saved. Inspect overrides and the GUI slice.")
        cfg.update(requested)
        with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as dst:
            for name in src.namelist():
                if name.lower().endswith((".gcode", ".gcode.md5")) or name in (
                    "Metadata/slice_info.config",
                    "Metadata/filament_sequence.json",
                ):
                    continue
                data = src.read(name)
                if name == CONFIG:
                    data = json.dumps(cfg, allow_nan=False).encode()
                elif name == "Metadata/model_settings.config":
                    if support_trial:
                        root = ET.fromstring(data)
                        for element in root.findall("./object//metadata"):
                            key = element.get("key")
                            if key in requested:
                                element.set("value", requested[key])
                        data = ET.tostring(root)
                    data = re.sub(rb'<metadata\s+key="gcode_file"[^>]*/>', b"", data)
                    if b"gcode_file" in data:
                        raise ValueError("Unsupported G-code binding")
                elif name.endswith(".rels") and b".gcode" in data:
                    root = ET.fromstring(data)
                    for child in list(root):
                        if child.get("Target", "").endswith(".gcode"):
                            root.remove(child)
                    if not len(root):
                        continue
                    data = ET.tostring(root)
                dst.writestr(name, data)
    return cfg, changes, overrides


def run(a, catalog, headless, checksum):
    if a.plate < 1 or a.out.suffix.lower() != ".3mf" or a.out.exists():
        raise ValueError("Choose a positive plate and unused .3mf output")
    requested = dict(slices.SEAMS.get(a.seam, {}))
    if a.wall_generator:
        requested["wall_generator"] = a.wall_generator
    before = checksum(a.project)
    if a.support_report:
        lock_sha = checksum(a.support_report)
        lock = json.loads(a.support_report.read_text())
        if lock["schema"] != "support-v1" or set(lock["settings"]) != set(slices.SUPPORT):
            raise ValueError("Expected an approved support-lock")
        for k, values in lock["settings"].items():
            if (
                not isinstance(values, list)
                or len(values) != 1
                or not re.fullmatch(r"[A-Za-z0-9_.% +()/\-]+", values[0])
            ):
                raise ValueError("Unsupported support value")
            requested[k] = values[0]
    if not requested or catalog.audit(a.project)["status"] != "match":
        raise ValueError("Require explicit settings and a matching factory script audit")
    with tempfile.TemporaryDirectory(dir=a.out.parent) as tmp:
        candidate = Path(tmp) / "candidate.3mf"
        cfg, changes, overrides = patch(a.project, candidate, requested)
        digest = checksum(candidate)
        if catalog.audit(candidate)["status"] != "match":
            raise ValueError("Candidate script audit failed")
        info = headless(candidate, a.plate)
        checks = slices.review_settings(cfg, info, a.wall_generator, overrides, a.seam)
        holds = info["errors"] + checks["issues"]
        if a.support_report:
            holds.extend(operations.verify_support(a.support_report, cfg, info, overrides)["holds"])
            if checksum(a.support_report) != lock_sha:
                raise ValueError("Support lock changed")
        if checksum(candidate) != digest or checksum(a.project) != before:
            raise ValueError("Project changed during correction")
        if not holds:
            a.out.hardlink_to(candidate)
        return dict(
            source_sha256=before,
            changes=changes,
            holds=holds,
            candidate_sha256=digest,
            gcode_sha256=info["sha256"],
            output=str(a.out) if not holds else None,
            next_step="Review held checks in Studio"
            if holds
            else "Open copy, slice in Studio and repeat full preflight",
        )
