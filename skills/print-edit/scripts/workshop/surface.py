"""Area-based finish trials for principal-axis mesh layouts."""
import numpy as np
from core import load, hash_file, require

FACES = ("+X", "+Y", "+Z", "-X", "-Y", "-Z")


def configure(tool):
    cmd = tool("surface", out=False)
    cmd.add_argument("model")
    cmd.add_argument("--show-face", choices=FACES)
    cmd.add_argument("--upright", action="store_true")
    cmd.add_argument("--bed", type=float, nargs=3, default=[256]*3)
    cmd.add_argument("--margin", type=float, default=5)
    cmd.add_argument("--angle", type=float, default=45)
    cmd.set_defaults(run=inspect)


def select(choices, face):
    if face:
        eligible = [r for r in choices if r["up"] == face]
        require(eligible, "Requested face cannot point up with this bed, assembly or upright constraint")
        return eligible[0]
    return choices[0]


def describe(m, up):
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
    single_layer = bool(m.extents[axis] <= .20001)
    notes = [
        "Test a contour scarf on curved walls." if curves else
        "Paint the seam along a hidden corner in Studio. Keep it off text, seals and sliding faces.",
        "Try adaptive layers on the sloping surfaces in Studio. Check the stair steps and colour depths again."
        if slopes >= .08 else "Keep constant layers for this trial.",
        "Iron only the topmost plane if it is decorative." if broad and not single_layer else
        "Skip automatic ironing. Check the highest flat region and layer count.",
        "Use fuzzy skin only on an approved exterior. Mask interfaces and lettering with Studio modifiers.",
    ]
    return dict(up=up, single_layer_trial=single_layer, top_mm2=round(cap, 2), top_fraction=round(cap/footprint, 4),
                sloping_fraction=round(slopes, 4), wall_directions=directions,
                curved_walls=bool(curves), broad_top=bool(broad), recommendations=notes)


def inspect(a, folder):
    from inspect_mesh import directions
    m = load(a.model)
    options = [r for r in directions(m, a) if r["fits"] and (m.body_count == 1 or r["up"] == "+Z")]
    require(options, "No permitted orientation fits")
    chosen = select(options, a.show_face)
    return dict(source_sha256=hash_file(a.model), orientation=chosen,
                surface=describe(m, chosen["up"]), components=m.body_count,
                alternatives=[dict(up=r["up"], stability_risk=r["stability_risk"],
                                   overhang_mm2=r["projected_overhang_mm2"]) for r in options],
                limits="Area heuristics in mm. Check logo, fit, strength and support scars. No face semantics inferred.")
