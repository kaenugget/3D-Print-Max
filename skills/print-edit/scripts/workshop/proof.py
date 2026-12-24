"""Top-down sampled proof of exposed artwork on a Bambu plate."""

import json
import math
import re
import sys
from array import array
from pathlib import Path

import cv2
import numpy as np
from core import bounded, hash_file, require

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "print-send/scripts"))
import geometry
import operations
import profiles
import slices


def configure(tool):
    p = tool("proof")
    p.add_argument("file", type=Path)
    p.add_argument("--plate", type=int, default=1)
    p.add_argument(
        "--reference", type=Path, help="Original 3MF to project named parts in assembly coordinates"
    )
    p.add_argument("--design", type=Path, help="Independent face-up regions in bed mm")
    p.add_argument("--step", type=float, default=0.1)
    p.add_argument("--min-mm", type=float, default=0.24)
    p.set_defaults(run=run)


class Drawing:
    def __init__(self):
        self.heights = [0.0]
        self.lines = array("d")
        self.invalid = 0

    def layer(self, z):
        require(
            math.isfinite(z) and z > self.heights[-1], "Need increasing layer heights on one by-layer plate"
        )
        self.heights.append(z)

    def move(self, feature, tool, chords, width, z):
        kind = feature.lower()
        if kind in ("skirt", "brim", "skirt/brim", "ironing") or "support" in kind:
            return
        if not chords or z is None or tool >= 254:
            self.invalid += 1
            return
        for a, b in chords:
            require(len(self.lines) < 7 * 1500000, "Plate exceeds 1.5M segments. Use a smaller plate")
            self.lines.extend((*a, *b, width, len(self.heights) - 1, tool + 1))

    def raster(self, step, extra):
        require(self.lines, "No model paths found")
        lines = np.frombuffer(self.lines, dtype=float).reshape(-1, 7)
        ends = lines[:, :4].reshape(-1, 2)
        extent = np.vstack((ends.min(0) - lines[:, 4].max(), ends.max(0) + lines[:, 4].max(), *extra))
        require(np.isfinite(extent).all() and abs(extent).max() < 10000, "Bad plate coordinates")
        origin = np.floor(extent.min(0) / step) * step - step
        size = np.ceil((extent.max(0) - origin) / step).astype(int) + 2
        require(size.prod() <= 10000000 and size.max() < 16000, "Choose a coarser grid or smaller plate")
        shape = tuple(size[::-1])
        face = np.zeros(shape, np.uint8)
        last = np.zeros(shape, np.int32)
        depth = np.zeros(shape, np.float32)
        # Rasterize round-ended segments. A mixed cell on a layer stays ambiguous.
        work = 0
        for x, y, u, v, w, k, tool in lines:
            k = int(k)
            r = w / 2
            lo = np.ceil((np.minimum((x, y), (u, v)) - r - origin) / step - 1e-7).astype(int)
            hi = np.floor((np.maximum((x, y), (u, v)) + r - origin) / step + 1e-7).astype(int)
            work += int(np.prod(hi - lo + 1))
            require(work < 800000000, "Dense raster. Use a coarser grid or smaller plate")
            if w < step * math.sqrt(2):
                self.invalid += 1
            for row in range(lo[1], hi[1] + 1):
                sample = dict(axis="x", at=origin[1] + row * step, hits=[])
                slices.segment_hit((x, y), (u, v), r + 1e-9, sample)
                if not sample["hits"]:
                    continue
                l, h = sample["hits"][0]
                start = math.ceil((l - origin[0]) / step - 1e-7)
                stop = math.floor((h - origin[0]) / step + 1e-7) + 1
                if stop <= start:
                    continue
                idx = (row, slice(start, stop))
                prev, colour, d = last[idx], face[idx], depth[idx]
                fresh = prev != k
                conflict = ~fresh & (colour != tool)
                d[fresh & ((prev != k - 1) | (colour != tool))] = 0
                d[fresh] += self.heights[k] - self.heights[k - 1]
                colour[fresh] = tool
                colour[conflict] = 255
                d[conflict] = 0
                prev[:] = k
        return origin, face, depth, last


def rgb(code):
    code = {"black": "#000000", "white": "#ffffff"}.get(code.lower(), code)
    require(re.fullmatch("#[0-9a-fA-F]{6}", code), "Expected #RRGGBB")
    return list(bytes.fromhex(code[1:]))[::-1]


def run(a, folder):
    step = bounded(a.step, 0.025, 0.25)
    minimum = bounded(a.min_mm, 0.01, 5000)
    design_hash = hash_file(a.design) if a.design else None
    regions = json.loads(a.design.read_text())["regions"] if a.design else []
    require(
        isinstance(regions, list) and (not a.design or 0 < len(regions) <= 500),
        "Supply 1–500 ordered regions",
    )
    shapes = {}
    reference_sha = hash_file(a.reference) if a.reference else None
    if a.reference:
        for key, vertices, triangles in geometry.parts(a.reference):
            require(key not in shapes, "Duplicate part path. Use explicit regions.")
            shapes[key] = (np.asarray(vertices)[:, :2], np.asarray(triangles))
    polygons = []
    references = set()
    for r in regions:
        if "part" in r:
            require(
                r["part"] in shapes and r["part"] not in references, "Unknown or duplicate reference part"
            )
            references.add(r["part"])
            p = shapes[r["part"]][0]
        else:
            p = np.asarray(r["polygon"], float)
        require(
            p.ndim == 2
            and p.shape[1] == 2
            and 3 <= len(p) <= 500000
            and isinstance(r["role"], str)
            and r["role"].strip()
            and isinstance(r["slot"], str)
            and r["slot"].strip(),
            "Expected a named polygon, colour, slot and minimum",
        )
        rgb(r["colour"])
        bounded(r["min_mm"], 0.01, 5000)
        polygons.append(p)
    drawing = Drawing()
    doc = operations.plate(a.file, a.plate, drawing=drawing)
    require(not doc["errors"], "Slice incomplete: " + ", ".join(doc["errors"]))
    origin, face, depth, last = drawing.raster(step, polygons)
    holds = []
    if drawing.invalid:
        holds.append("unassessed-paths")
    palette = doc["settings"].get("filament_colour", [])
    top = np.full((*face.shape, 3), 238, np.uint8)
    heat = top.copy()
    verdict = top.copy()
    centres = []
    counts = {}
    for t in np.unique(face):
        if t == 0:
            continue
        mask = face == t
        if t == 255 or int(t) > len(palette):
            top[mask] = (170, 45, 190)
            holds.append("ambiguous-tool" if t == 255 else "missing-palette")
            continue
        top[mask] = rgb(palette[int(t) - 1])
        n, ids, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
        require(n <= 20001, "Too many islands to inspect")
        counts[str(int(t) - 1)] = n - 1
        dist = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 3)
        for i, (x, y, w, h, area) in enumerate(stats[1:], 1):
            sub = np.s_[y : y + h, x : x + w]
            local = ids[sub] == i
            peak = np.unravel_index(np.argmax(dist[sub] * local), local.shape)
            centre = origin + np.array([x + peak[1], y + peak[0]]) * step
            centres.append(
                dict(
                    tool=int(t) - 1,
                    colour=palette[int(t) - 1],
                    xy=centre.round(5),
                    top_z_mm=drawing.heights[int(last[sub][peak])],
                    area_mm2=round(area * step**2, 5),
                    minimum_mm=float(depth[sub][local].min()),
                )
            )
    expected = np.zeros(face.shape, np.uint16)
    for i, p in enumerate(polygons, 1):
        projected = np.rint((p - origin) / step * 256).astype(np.int32)
        part = regions[i - 1].get("part")
        if part:
            for tri in projected[shapes[part][1]]:
                cv2.fillConvexPoly(expected, tri, i, shift=8)
        else:
            cv2.fillPoly(expected, [projected], i, shift=8)
    if references and references != set(shapes):
        holds.append("unassigned-reference-part")
    checks = []
    thin = (face > 0) & (depth + 1e-6 < minimum)
    mismatch = np.zeros_like(thin)
    for i, r in enumerate(regions, 1):
        zone = expected == i
        tool = int(r["tool"])
        require(0 <= tool < 254 and r["tool"] == tool, "Expected zero-based tool number")
        colour = profiles.colour(r["colour"])
        if not zone.any():
            holds.append("empty-design-region")
        if tool >= len(palette) or profiles.colour(palette[tool]) != colour:
            holds.append("design-palette")
        wrong = zone & (face != tool + 1)
        shallow = zone & ~wrong & (depth + 1e-6 < float(r["min_mm"]))
        mismatch |= wrong
        thin[zone] = shallow[zone]
        aliases = r.get("names", [])
        require(
            isinstance(aliases, list) and all(isinstance(x, str) and x.strip() for x in aliases),
            "Use colour names as a list",
        )
        checks.append(
            dict(
                role=r["role"],
                names=aliases,
                slot=r["slot"],
                tool=tool,
                colour=colour,
                min_mm=r["min_mm"],
                cells=int(zone.sum()),
                wrong_or_missing=int(wrong.sum()),
                wrong_tool=int((wrong & (face != 0) & (face != 255)).sum()),
                no_path=int((zone & (face == 0)).sum()),
                ambiguous=int((zone & (face == 255)).sum()),
                thin=int(shallow.sum()),
            )
        )
    if regions and ((expected == 0) & (face > 0)).any():
        holds.append("unassigned-design-area")
    if mismatch.any():
        holds.append("wrong-or-missing-artwork")
    if thin.any():
        holds.append("thin-colour")
    if not regions:
        holds.append("design-unverified")
    if not centres:
        holds.append("no-visible-tool")
    scale = max(float(depth.max()), minimum)
    heat[face > 0] = cv2.applyColorMap(
        np.clip(depth / scale * 255, 0, 255).astype(np.uint8), cv2.COLORMAP_VIRIDIS
    )[face > 0]
    verdict[face > 0] = (99, 146, 16)
    verdict[(expected == 0) & (face > 0)] = (137, 117, 103)
    verdict[thin] = (10, 168, 255)
    verdict[mismatch] = (39, 30, 215)
    verdict[face == 255] = (170, 45, 190)
    for name, img in (("surface", top), ("depth", heat), ("checks", verdict)):
        require(cv2.imwrite(str(folder / (name + ".png")), np.flipud(img)), "Image export failed")
    # One shareable sheet without the command line, local paths or job identifiers.
    width = 940
    ratio = min((width - 80) / face.shape[1], 500 / face.shape[0])
    ww, hh = max(1, round(face.shape[1] * ratio)), max(1, round(face.shape[0] * ratio))
    sheet = np.full((222 + 3 * (hh + 54), width, 3), 255, np.uint8)

    def label(text, x, y, scale=0.58, heavy=False):
        cv2.putText(
            sheet,
            text,
            (x, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            scale,
            (58, 42, 26),
            2 if heavy else 1,
            cv2.LINE_AA,
        )

    label("3D PRINT MAX     /     FACE-UP COLOUR CHECK", 40, 42, 0.59, True)
    label("Review needed" if holds else "Sampled targets met", 40, 90, 1.08, True)
    label(
        f"{step:g} mm grid   /   {len(centres)} visible regions   /   plate {a.plate}   /   top view",
        40,
        121,
    )
    y = 164
    for title, values in (
        ("SLICED COLOURS", top),
        (f"CONTINUOUS DEPTH    /    dark to light, 0 to {scale:.2f} mm", heat),
        ("DESIGN CHECK", verdict),
    ):
        label(title, 40, y, 0.52, True)
        x = (width - ww) // 2
        sheet[y + 14 : y + 14 + hh, x : x + ww] = cv2.resize(
            np.flipud(values), (ww, hh), interpolation=cv2.INTER_NEAREST
        )
        y += hh + 54
    for x, c, label_text in [
        (40, (99, 146, 16), "Meets target"),
        (220, (10, 168, 255), "Thin"),
        (330, (39, 30, 215), "Wrong / absent"),
        (540, (170, 45, 190), "Ambiguous"),
        (710, (137, 117, 103), "Unspecified"),
    ]:
        cv2.rectangle(sheet, (x, y - 13), (x + 14, y + 1), c, -1)
        label(label_text, x + 22, y, 0.54)
    label("Nominal paths only. Check actual spool colours and a cooled sample.", 40, y + 36, 0.53)
    require(cv2.imwrite(str(folder / "proof.png"), sheet), "Proof sheet save failed")
    require(not a.design or hash_file(a.design) == design_hash, "Design changed")
    require(not a.reference or hash_file(a.reference) == reference_sha, "Reference changed")
    return dict(
        reference_sha256=reference_sha,
        parts=list(shapes),
        gcode_sha256=doc["sha256"],
        design_sha256=design_hash,
        origin_lower_left_mm=origin,
        step_mm=step,
        depth_scale_max_mm=round(scale, 5),
        tools=counts,
        regions=centres,
        checks=checks,
        unassessed_segments=drawing.invalid,
        holds=sorted(set(holds)),
        thin_cells=int(thin.sum()),
        legend="Checks: green meets target, red wrong/missing, orange thin, purple ambiguous, grey unspecified.",
        limits="Top XY grid of nominal model beads. Supports, brim and ironing excluded. No opacity or sub-grid guarantee.",
    )
