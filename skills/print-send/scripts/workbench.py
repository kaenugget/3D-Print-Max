"""Find local test models, compare support evidence and triage observed print failures."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EX = ROOT / "skills/print-guide/kits"
if not EX.is_dir():
    EX = ROOT / "examples/workshop"
MODELS = {
    "in-place-hinge": "Captive pivot with two flared ends and a split moving leaf",
    "captive-slider": "Sliding carriage with a bridged roof and end stops",
    "button-release": "Side-release spring button and windowed catch",
    "sliding-lock": "Sliding bolt with separate guide and keeper",
    "ratchet": "Hand-driven ratchet wheel with removable pawl",
    "gears": "18 and 24 tooth spur gears with a two-post jig",
    "adjustable-hinge": "Indexed arm with four angles and two removable pins",
    "gasket": "Open well and face seal for a 24 × 2 mm O-ring",
    "leak-cup": "Open vessel to separate wall seepage from lid leaks",
    "linework": "Raised strokes and engraved gaps from 0.20 to 1.00 mm",
    "contour": "Shallow ramps and a rounded crown for layer lines",
    "seam": "Round sleeve for seam placement and scarf trials",
    "support-channel": "Three-sided recess for support access and release",
    "dimensions": "Open frame for first-layer spread and dimensional checks",
    "keyhole": "Keyhole slot and a loose headed peg",
    "turn-button": "Quarter-turn crossbar and slotted plate",
    "nut-trap": "Three hex nut seats with screw access",
    "cable-clip": "Two flexible clip openings and a loose test rod",
    "first-layer": "Single-layer adhesion square",
    "flow-tile": "Flat top extrusion check",
    "stringing": "Two-post travel and stringing test",
    "bridge": "5–20 mm bridge ladder",
    "overhang": "Four slopes from 30 to 65 degrees from vertical",
    "texture": "Vertical texture comparison",
    "ironing": "Stepped finish tile",
    "flex": "Flexible recovery strip",
    "swatch": "Five-step translucency card",
    "corner": "Corner consistency check",
    "support": "Overhang ledge for support release and sag",
    "slide": "Dovetail rail with three sliding fits",
    "hooks": "Open J hooks for loose cable routing",
    "snap": "Spring arm with three catches",
    "fit": "Magnet and pin pocket gauge",
    "hinge": "Two leaves and a removable pin",
    "thread": "Screw and three threaded fits",
    "verified-colour": "Stepped artwork and backing for opacity",
    "insert": "Insert pocket sample",
    "screw": "Screw clearance sample",
    "split": "Dowel-aligned split part",
}


def configure(sub):
    p = sub.add_parser("library", help="List original printable test models and verify selected files")
    p.add_argument("kind", nargs="?", choices=MODELS)
    p = sub.add_parser("supports", help="Inspect measured slicer gaps on the reference ledge")
    p.add_argument("material", type=str.lower, choices=("pla", "petg", "tpu"))
    p.add_argument("--model", help="Use this Studio printer instead of the reference A1")
    p.add_argument("--nozzle", type=float)
    p = sub.add_parser("diagnose", help="Rank possible causes from visible symptoms")
    p.add_argument("symptom", nargs="+")


def run(a):
    if a.cmd == "diagnose":
        sys.path.insert(0, str(ROOT / "skills/print-guide/scripts"))
        import guide

        rows = guide.search(" ".join(a.symptom), ["problems"], 3)
        return {
            "hypotheses": [row for _, _, row in rows],
            "scope": "Text matches only. Compare the actual photo with Preview at the first affected layer. Test one change.",
        }
    if a.cmd == "supports":
        data = json.loads((EX / "support/trials.json").read_text())
        if data["model_sha256"] != digest(EX / "support/ledge.stl"):
            raise ValueError("Support test model differs from the sliced reference")
        if getattr(a, "model", None) is not None or getattr(a, "nozzle", None) is not None:
            import settings
            if not a.model or a.nozzle is None:
                raise ValueError("Supply --model and --nozzle together")
            ref=settings.reference(a.model,a.nozzle,a.material,settings.GOALS["everyday"][0])
            if ref.get("unresolved"):
                raise ValueError(ref["unresolved"])
            if ref["machine"] != data["machine"]:
                process=ref["factory_process"]
                return dict(material=a.material, machine=ref["machine"], process=process["name"],
                            layer_height_mm=float(process["layer_height"]),
                            factory_support={k:v for k,v in process.items() if k.startswith("support_")},
                            trials=[],sample=str(EX / "support/ledge.stl"),
                            evidence="Factory settings only. Slice the ledge with this hardware. Check the actual gap and support paths, then inspect removal and sag after cooling.")
        return {
            "material": a.material,
            "process": data["process"],
            "machine": data["machine"],
            "first_trial_mm": 0.24 if a.material == "tpu" else 0.20,
            "trials": [r for r in data["trials"] if r["filament"] == "Generic " + a.material.upper()],
            "evidence": "Factory CLI slices only. Owner reports easy PLA removal on a separate print. Verify actual Preview, cooling, removal and sag.",
        }
    if not a.kind:
        return {"models": MODELS}
    folder = EX / a.kind
    if not folder.is_dir():
        raise ValueError(
            "Missing sample files. Install the current release with its kits or use the full ZIP."
        )
    doc = json.loads((folder / "report.json").read_text())
    files = []
    for entry in doc.get("files", [doc]) + ([doc["project"]] if "project" in doc else []):
        p = folder / entry["file"]
        if p.resolve().parent != folder.resolve() or p.is_symlink() or digest(p) != entry["sha256"]:
            raise ValueError("Sample checksum mismatch")
        files.append(str(p))
    result = {
        "purpose": MODELS[a.kind],
        "files": files,
        "report": str(folder / "report.json"),
        "instructions": doc.get("instructions", doc.get("note")),
        "scope": "Millimetres. Inspect orientation and fit before use. Separate parts can overlap on import.",
    }

    if a.kind in ("in-place-hinge", "captive-slider"):
        result["scope"] = "Millimetres. Keep both shells in one file and preserve their orientation. Check for filled gaps."
    for name in ("detail-slices.json", "mechanism-slices.json"):
        evidence = EX / name
        if not evidence.is_file():
            continue
        reference = json.loads(evidence.read_text())
        sample = reference.pop("samples").get(a.kind)
        if sample:
            if sample["files"] != {entry["file"]: entry["sha256"] for entry in doc["files"]}:
                raise ValueError("Reference slices belong to a different sample")
            result["reference_slices"] = {**reference, **sample}
    return result


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
