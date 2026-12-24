"""Area-based finish trials for principal-axis mesh layouts."""
import numpy as np
from core import load, hash_file, require

FACES = ("+X", "+Y", "+Z", "-X", "-Y", "-Z")


def hardware_options(cmd,benchmark=False):
    import printer_options
    printer_options.configure(cmd,benchmark=benchmark)
    cmd.add_argument("--first-layer", type=float, help="Actual initial layer height, mm")


def configure(tool):
    cmd = tool("surface", out=False)
    cmd.add_argument("model")
    cmd.add_argument("--show-face", choices=FACES)
    cmd.add_argument("--upright", action="store_true")
    cmd.add_argument("--bed", type=float, nargs=3)
    cmd.add_argument("--margin", type=float, default=5)
    cmd.add_argument("--angle", type=float, default=45)
    hardware_options(cmd)
    cmd.set_defaults(run=inspect)


def select(choices, face):
    if face:
        eligible = [r for r in choices if r["up"] == face]
        require(eligible, "Requested face cannot point up with this bed, assembly or upright constraint")
        return eligible[0]
    return choices[0]


def details(m, axis, nozzle):
    from inspect_mesh import sample

    if not m.is_volume or m.area_faces.min() <= 1.e-10:
        return {"state": "unassessed", "reason": "Inspect mesh defects first."}
    if len(m.faces) > 250000:
        return {"state": "unassessed", "reason": "Use a smaller representative section for detailed checks."}
    solid = sample(m, -1, nozzle, horizontal_axis=axis)
    gaps = sample(m, 1, nozzle, horizontal_axis=axis)
    return dict(state="sampled" if solid["sampled_faces"] else "unassessed",
                narrow_solids=solid, narrow_gaps=gaps,
                nozzle_mm=nozzle, scope=f"Rays from near-vertical faces in source coordinates, mm. The {nozzle:g} mm screen uses the nozzle diameter as a guide. It can miss strokes and cannot establish printability, colour depth or opacity.")


def describe(m, up, nozzle=0.4, first_layer=0.2):
    require(.1 <= nozzle <= 2 and 0 < first_layer <= nozzle, "Check nozzle and first layer in mm")
    axis = "XYZ".index(up[1])
    side = 1 if up[0] == "+" else -1
    z = side * m.vertices[:, axis]
    nz = side * m.face_normals[:, axis]
    area = m.area_faces
    top = (nz > .9999) & (z[m.faces].min(axis=1) >= z.max() - .01)
    walls = abs(nz) < .05
    oblique = (nz > .05) & (nz < .995)
    # Count occupied directions weighted by area. Tiny corner fillets should
    # not turn an otherwise planar box into a cylinder.
    x, y = np.delete(m.face_normals, axis, axis=1).T
    bins = np.floor((np.arctan2(y, x) / (2*np.pi) * 24) + .5).astype(int) % 24
    weights = np.bincount(bins[walls], weights=area[walls], minlength=24)
    directions = int((weights > weights.sum() * .015).sum())
    footprint = float(np.prod(np.delete(m.extents, axis)))
    cap = float(area[top].sum())
    curves = directions >= 10 and area[walls].sum() > .2 * area.sum()
    slopes = float(area[oblique].sum() / area.sum())
    broad = cap >= 100 and cap >= .45 * footprint
    single_layer = bool(m.extents[axis] <= first_layer + 1e-5)
    notes = [
        "Test a contour scarf on curved walls." if curves else
        "Paint the seam along a hidden corner in Studio. Keep it off text, seals and sliding faces.",
        "Try adaptive layers on the sloping surfaces in Studio. Check the stair steps and colour depths again."
        if slopes >= .08 else "Keep constant layers for this trial.",
        "Iron only the topmost plane if it is decorative." if broad and not single_layer else
        "Skip automatic ironing. Check the highest flat region and layer count.",
        "Use fuzzy skin only on an approved exterior. Mask interfaces and lettering with Studio modifiers.",
    ]
    detail = details(m, axis, nozzle)
    kits = []
    if detail["state"] != "sampled":
        notes.insert(0, "Fine detail unassessed. Check the thinnest solid strokes and open gaps in Preview.")
    elif detail["narrow_solids"]["below_threshold"] or detail["narrow_gaps"]["below_threshold"]:
        kits.append("linework")
        notes.insert(0, "Inspect the marked solids and openings. Compare Classic and Arachne in Preview. A wider line can close a letter. Check spool assignment and solid colour depth separately.")
    if slopes >= .08:
        kits.append("contour")
    if curves:
        kits.append("seam")
    if broad and not single_layer:
        kits.append("flow-tile")
    if m.body_count > 1:
        notes.insert(0, "Keep intended moving gaps free of supports, brim and texture. Verify shell placement.")
    return dict(detail=detail, nozzle_mm=nozzle, first_layer_mm=first_layer, kits=kits, up=up, single_layer_trial=single_layer, top_mm2=round(cap, 2), top_fraction=round(cap/footprint, 4),
                sloping_fraction=round(slopes, 4), wall_directions=directions,
                curved_walls=bool(curves), broad_top=bool(broad), recommendations=notes)


def inspect(a, folder):
    from inspect_mesh import directions
    m = load(a.model)
    options = [r for r in directions(m, a) if r["fits"] and (m.body_count == 1 or r["up"] == "+Z")]
    require(options, "No permitted orientation fits")
    chosen = select(options, a.show_face)
    return dict(source_sha256=hash_file(a.model), orientation=chosen,
                surface=describe(m, chosen["up"], a.nozzle, a.first_layer), components=m.body_count,
                alternatives=[dict(up=r["up"], stability_risk=r["stability_risk"],
                                   overhang_mm2=r["projected_overhang_mm2"]) for r in options],
                limits="Area heuristics in mm. Check logo, fit, strength and support scars. No face semantics inferred.")
