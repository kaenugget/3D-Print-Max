"""Compare one calibrated overhead photograph with model and sliced footprints."""

import sys
from pathlib import Path

import cv2
import numpy as np
import proof
from core import bounded, hash_file, load, require


def configure(tool):
    p = tool("photo")
    p.add_argument("photo", type=Path)
    p.add_argument("--slice", dest="file", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--plate", type=int, default=1)
    p.add_argument("--layer", type=int, required=True, help="Last completed layer")
    p.add_argument(
        "--bounds", type=float, nargs=4, required=True, metavar=("MIN_X", "MIN_Y", "MAX_X", "MAX_Y")
    )
    p.add_argument(
        "--corners", type=float, nargs=8, help="Photo pixels TL TR BR BL corresponding to bed bounds"
    )
    p.add_argument(
        "--model-offset",
        type=float,
        nargs=2,
        required=True,
        help="Bed XY translation of the already oriented model",
    )
    p.add_argument("--light-part", action="store_true")
    p.add_argument("--step", type=float, default=0.2)
    p.add_argument("--symptom", default="")
    p.set_defaults(run=run)


class Progress(proof.Drawing):
    def move(self, *args):
        if len(self.heights) - 1 <= self.limit:
            super().move(*args)


def run(a, out):
    image = cv2.imread(str(a.photo), cv2.IMREAD_COLOR)
    require(image is not None, "Use a readable overhead photo")
    h, w = image.shape[:2]
    step = bounded(a.step, 0.05, 0.5)
    lo, hi = np.array(a.bounds).reshape(2, 2)
    require(
        np.isfinite([lo, hi]).all() and np.all(hi > lo) and np.max(abs(np.array(a.bounds))) < 2000,
        "Check plate bounds",
    )
    pix = np.rint((hi - lo) / step).astype(int) + 1
    require(pix.min() >= 16 and pix.prod() <= 6000000, "Use a smaller field or adjust grid spacing")
    W, H = map(int, pix)
    target = np.array([[0, 0], [W - 1, 0], [W - 1, H - 1], [0, H - 1]], np.float32)
    source = np.array(a.corners or [0, 0, w - 1, 0, w - 1, h - 1, 0, h - 1], np.float32).reshape(4, 2)
    require(
        np.all(source >= 0)
        and np.all(source <= [w - 1, h - 1])
        and cv2.isContourConvex(source)
        and cv2.contourArea(source, oriented=True) > 200,
        "Check clockwise photo corners starting at top left",
    )
    view = cv2.warpPerspective(image, cv2.getPerspectiveTransform(source, target), (W, H))
    gray = cv2.cvtColor(view, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(
        gray, 0, 255, (cv2.THRESH_BINARY if a.light_part else cv2.THRESH_BINARY_INV) | cv2.THRESH_OTSU
    )
    photo = binary > 0
    measured = Progress()
    measured.limit = a.layer
    doc = proof.operations.plate(a.file, a.plate, drawing=measured)
    require(
        not doc["errors"] and 1 <= a.layer <= doc["layers"] and not measured.invalid,
        "Need complete by-layer G-code and a valid completed layer",
    )
    origin, face, _, _ = measured.raster(step, [np.array([lo, hi])])
    y, x = np.nonzero(face)
    pos = np.column_stack((x, y)) * step + origin
    require(
        np.all(pos >= lo - step / 2) and np.all(pos <= hi + step / 2),
        "Crop must include all model paths on this plate",
    )
    at = np.rint((pos - lo) / (hi - lo) * (pix - 1)).astype(int)
    expected = np.zeros((H, W), bool)
    expected[H - 1 - at[:, 1], at[:, 0]] = True
    mesh = load(a.model)
    xy = mesh.vertices[:, :2] + np.array(a.model_offset)
    require(np.all(xy >= lo) and np.all(xy <= hi), "Check model placement and bounds")
    xy = np.rint((xy - lo) / (hi - lo) * (pix - 1)).astype(np.int32)
    xy[:, 1] = H - 1 - xy[:, 1]
    model = np.zeros_like(binary)
    for tri in xy[mesh.faces]:
        cv2.fillConvexPoly(model, tri, 255)
    model = model > 0
    holds = []
    if not expected.any():
        raise ValueError("No model coverage at this resolution")
    if not 0.002 < photo.mean() < 0.95 or abs(float(gray[photo].mean()) - float(gray[~photo].mean())) < 28:
        holds.append("insufficient-contrast")
    if np.any(photo[[0, -1]]) or np.any(photo[:, [0, -1]]):
        holds.append("clipped-or-occluded")
    # Exclude one grid cell of edge registration noise in either direction.
    kernel = np.ones((3, 3), np.uint8)

    def outside(first, second):
        return first & (cv2.dilate(second.astype(np.uint8), kernel) == 0)

    missing = outside(expected, photo)
    extra = outside(photo, expected)
    off = outside(expected, model)
    if off.sum() > expected.sum() * 0.05:
        holds.append("check-model-registration")
    if (missing.sum() + extra.sum()) > 0.05 * expected.sum():
        holds.append("inspect-discrepancy")
    overlay = (view * 0.65).astype(np.uint8)
    overlay[missing] = (0, 56, 235)
    overlay[extra] = (0, 190, 255)
    contours, _ = cv2.findContours(model.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(overlay, contours, -1, (255, 185, 20), 1)
    require(cv2.imwrite(str(out / "comparison.png"), overlay), "Overlay save failed")
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "print-guide/scripts"))
    import guide as reference

    symptoms = a.symptom
    if holds == ["inspect-discrepancy"]:
        if missing.sum() > 0.05 * expected.sum():
            symptoms += " detached missing layers" if a.layer > 1 else " first layer not sticking"
        if extra.sum() > 0.05 * expected.sum():
            symptoms += " stringing"
    guesses = reference.search(symptoms, ["problems"], 3) if symptoms else []
    return dict(
        layer=a.layer,
        z_mm=measured.heights[a.layer],
        photo_sha256=hash_file(a.photo),
        model_sha256=hash_file(a.model),
        gcode_sha256=doc["sha256"],
        holds=holds,
        missing_fraction=missing.sum() / expected.sum(),
        extra_relative_to_paths=extra.sum() / expected.sum(),
        paths_outside_model_fraction=off.sum() / expected.sum(),
        hypotheses=[r for _, _, r in guesses],
        legend="Red missing, amber additional, blue complete model outline.",
        limits="Overhead high-contrast silhouette only. Cumulative paths exclude supports. Perspective, shadows and occlusion can mimic failure. Confirm in fresh frames. No automatic intervention or adhesion verdict.",
    )
