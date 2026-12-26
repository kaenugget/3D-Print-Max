"""Independent rigid-joint sweeps on the aligned, saved assembly."""

import itertools
import json
import math
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import manifold3d as md
import numpy as np
import trimesh as tm
from core import check, hash_file, load, require

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "print-send/scripts"))
import geometry


def configure(tool):
    p = tool("in-place")
    p.add_argument("model", type=Path, help="Aligned millimetre mesh or saved single-plate 3MF")
    p.add_argument("--spec", type=Path, help="Joint JSON. Omit for a numbered shell inventory")
    p.add_argument(
        "--slice", type=Path, help="Studio G-code or sliced 3MF in matching bed coordinates"
    )
    p.add_argument("--plate", type=int, default=1)
    p.add_argument("--correct", action="store_true", help="Try isolated Studio copies for a held joint")
    p.set_defaults(run=run)


def meshes(path):
    if path.suffix.lower() != ".3mf":
        yield "mesh", load(path)
        return
    with zipfile.ZipFile(path) as archive:
        key = "Metadata/model_settings.config"
        if key in archive.namelist():
            require(archive.namelist().count(key) == 1, "Ambiguous model settings")
            root = ET.fromstring(archive.read(key))
            require(len(root.findall(".//plate")) <= 1, "Save this assembly alone on one plate")
            require(
                all(p.get("subtype", "normal_part") == "normal_part" for p in root.iter("part")),
                "Bake modifiers and negative volumes before checking motion",
            )
    for part, points, faces in geometry.parts(path):
        yield part, tm.Trimesh(points, faces, process=False)


def assembly(path):
    items = []
    for part, mesh in meshes(path):
        mesh.merge_vertices()
        for shell in mesh.split(only_watertight=False, repair=False):
            check(shell)
            body = md.Manifold(
                md.Mesh(np.asarray(shell.vertices, np.float32), np.asarray(shell.faces, np.uint32))
            )
            require(
                body.status() == md.Error.NoError and body.volume() > 0,
                "Cannot resolve a closed shell. Inspect geometry before testing travel",
            )
            items.append(
                (
                    body,
                    {
                        "source": part,
                        "bounds_mm": shell.bounds.tolist(),
                        "triangles": len(shell.faces),
                    },
                )
            )
            require(len(items) <= 64, "Check a representative assembly of at most 64 shells")
    require(items, "No solids found")
    items.sort(key=lambda item: item[1]["bounds_mm"])
    return (
        {i: pair[0] for i, pair in enumerate(items, 1)},
        [dict(id=i, **pair[1]) for i, pair in enumerate(items, 1)],
    )


def number(n):
    return type(n) in (int, float) and -10000 <= n <= 10000


def vector(x, n):
    require(
        isinstance(x, list) and len(x) == n and all(map(number, x)),
        f"Expected a list of {n} finite numbers",
    )
    return np.array(x, float)


def parse(spec):
    require(
        isinstance(spec, dict)
        and set(spec) <= {"bodies", "min_gap_mm", "first_layer_spread_mm", "joints"},
        "Unknown joint spec field",
    )
    count, gap, spread = (
        spec.get("bodies"),
        spec.get("min_gap_mm"),
        spec.get("first_layer_spread_mm", 0),
    )
    require(type(count) is int and 2 <= count <= 64, "Specify 2 to 64 expected bodies")
    require(
        number(gap) and 0 < gap <= 5 and number(spread) and 0 <= spread <= 2,
        "Specify a positive min_gap_mm and nonnegative first_layer_spread_mm per side",
    )
    rows = spec.get("joints")
    require(isinstance(rows, list) and 1 <= len(rows) <= 64, "Specify the intended joint motions")
    names = set()
    total = 0
    for row in rows:
        require(isinstance(row, dict), "Expected a joint object")
        rotation = "swing_deg" in row
        allowed = {"swing_deg", "pivot_from_center_mm"} if rotation else {"slide_mm"}
        require(
            set(row) <= allowed | {"name", "moving", "axis", "blocked_at", "capture"},
            "Use one rotation or translation and only documented joint fields",
        )
        name, idx = row.get("name"), row.get("moving")
        require(
            isinstance(name, str) and name.strip() and name not in names, "Name each joint uniquely"
        )
        names.add(name)
        require(type(idx) is int and 1 <= idx <= count, "Use a moving shell ID from the inventory")
        require(np.linalg.norm(vector(row.get("axis"), 3)) > 1e-8, "Provide a nonzero axis")
        if rotation:
            vector(row.get("pivot_from_center_mm"), 3)
        low, high = vector(row.get("swing_deg" if rotation else "slide_mm"), 2)
        require(
            low <= 0 <= high and low < high, "Travel must include rest at zero and a second pose"
        )
        stops = row.get("blocked_at", [])
        probes = row.get("capture", [])
        require(isinstance(probes, list) and len(probes) <= 8, "Use at most eight capture probes")
        for probe in probes:
            require(
                isinstance(probe, dict)
                and set(probe) == {"against", "offset_mm"}
                and type(probe["against"]) is int
                and 1 <= probe["against"] <= count
                and probe["against"] != idx
                and np.linalg.norm(vector(probe["offset_mm"], 3)) > 0,
                "Each capture probe needs a distinct fixed shell and a nonzero offset",
            )
        require(
            isinstance(stops, list)
            and len(stops) <= 8
            and all(number(v) and (v < low or v > high) for v in stops),
            "Place optional stop probes beyond intended travel",
        )
        total += (math.ceil((high - low) / (1 if rotation else 0.25)) + 3 + len(stops)) * (
            count - 1
        )
    require(total <= 50000, "Reduce the number of poses or check one subassembly at a time")
    return count, gap, spread, rows


def measure(body, other, cap):
    gap = body.min_gap(other, cap)
    require(math.isfinite(gap) and gap >= 0, "Unassessed surface distance")
    volume = 0.0
    # A completely enclosed solid can have positive surface distance.
    a, b = body.bounding_box(), other.bounding_box()
    if all(a[k] < b[k + 3] and b[k] < a[k + 3] for k in range(3)):
        overlap = body ^ other
        volume = overlap.volume()
        require(
            overlap.status() == md.Error.NoError and math.isfinite(volume) and volume >= -1e-8,
            "Invalid intersection result",
        )
    return {"gap_mm": 0 if volume > 1e-8 else gap, "overlap_mm3": max(volume, 0)}


def sweep(row, bodies, center, gap, cap, holds):
    moving = row["moving"]
    axis = np.array(row["axis"], float)
    axis /= np.linalg.norm(axis)
    rotation = "swing_deg" in row
    low, high = row["swing_deg" if rotation else "slide_mm"]
    step = 1 if rotation else 0.25

    def at(value):
        if rotation:
            pivot = center + row["pivot_from_center_mm"]
            mat = tm.transformations.rotation_matrix(math.radians(value), axis, pivot)
            body = bodies[moving].transform(mat[:3])
        else:
            body = bodies[moving].translate(axis * value)
        results = [
            dict(at=value, other=i, **measure(body, fixed, cap))
            for i, fixed in bodies.items()
            if i != moving
        ]
        return min(results, key=lambda r: (r["gap_mm"], -r["overlap_mm3"]))

    poses = sorted({0.0, *np.linspace(low, high, math.ceil((high - low) / step) + 1)})
    measured = [at(v) for v in poses]
    failures = [r for r in measured if r["gap_mm"] < gap]
    if failures:
        holds.add("in-place-travel")
    stops = [at(v) for v in row.get("blocked_at", [])]
    if any(s["overlap_mm3"] <= 1e-8 for s in stops):
        holds.add("in-place-stop-unverified")
    capture = []
    for probe in row.get("capture", []):
        moved = bodies[moving].translate(probe["offset_mm"])
        tested = measure(moved, bodies[probe["against"]], cap)
        capture.append({**probe, **tested})
        if tested["overlap_mm3"] <= 1e-8:
            holds.add("in-place-capture-unverified")
    return dict(
        **row,
        samples=len(poses),
        failing_samples=len(failures),
        worst=min(measured, key=lambda r: (r["gap_mm"], -r["overlap_mm3"])),
        stops=stops,
        capture_checks=capture,
    )


def unique_fields(fields):
    require(len(dict(fields)) == len(fields), "Duplicate joint spec key")
    return dict(fields)


def run(a, folder):
    require(a.plate == 1, "Save one assembly on plate 1")
    require(not a.slice or a.spec, "Supply the joint spec to verify the slice")
    require(
        not a.slice or a.model.suffix.lower() == ".3mf", "Use the aligned saved 3MF with a slice"
    )
    model_sha = hash_file(a.model)
    bodies, inventory = assembly(a.model)
    holds = set()
    report = {
        "model_sha256": model_sha,
        "shells": inventory,
        "joints": [],
        "deposited": None,
        "physical_fit": "unverified",
        "scope": "Independent sampled rigid travel with other shells at rest",
    }
    if len(bodies) < 2:
        holds.add("in-place-no-separate-shells")
    if not a.spec:
        holds.add("in-place-spec-required")
    else:
        spec_sha = hash_file(a.spec)
        count, gap, spread, rows = parse(
            json.loads(a.spec.read_text(), object_pairs_hook=unique_fields)
        )
        cap = gap + 1
        report.update(
            spec_sha256=spec_sha, min_gap_mm=gap, first_layer_spread_mm=spread, distance_cap_mm=cap
        )
        if count != len(bodies):
            holds.add("in-place-shell-count")
        else:
            bounds = np.array([v["bounds_mm"] for v in inventory])
            center = (bounds[:, 0].min(axis=0) + bounds[:, 1].max(axis=0)) / 2
            rest = [
                dict(pair=[i, j], **measure(bodies[i], bodies[j], cap))
                for i, j in itertools.combinations(bodies, 2)
            ]
            report["closest_at_rest"] = min(rest, key=lambda r: (r["gap_mm"], -r["overlap_mm3"]))
            if report["closest_at_rest"]["gap_mm"] < gap:
                holds.add("in-place-rest-gap")
            report["joints"] = [sweep(row, bodies, center, gap, cap, holds) for row in rows]
            if a.slice:
                from joint_paths import audit

                report["deposited"] = audit(a.slice, bodies, gap, spread, folder)
                holds.update(report["deposited"]["holds"])
        require(spec_sha == hash_file(a.spec), "Joint requirements changed during review")
    if not a.slice:
        holds.add("in-place-slice-required")
    require(model_sha == hash_file(a.model), "Assembly changed during review")
    report.update(
        holds=sorted(holds),
        next_step=(
            "Use shell IDs in --spec and verify the final Studio --slice."
            if not a.spec
            else "Resolve holds, then check the same assembly and final slice again."
            if holds
            else "Inspect seams and bridge sag in Preview. Cool one test print and check full travel, play and retention."
        ),
    )
    if getattr(a, "correct", False):
        require(a.slice and a.spec, "Correction needs a saved assembly, joint spec and final slice")
        if report["deposited"] and (holds or report["deposited"]["stability"]):
            if report["deposited"]["stability"]:
                report["holds"] = sorted(holds | {"stability-review-required"})
            from joint_trials import compare
            report["correction"] = compare(a, folder, report)
            report["next_step"] = report["correction"]["next_step"]
    return report
