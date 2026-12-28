"""Linear, rigid-joint plane frames. mm, N, MPa. No printer access."""

import argparse
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def require(ok, why):
    if not ok:
        raise ValueError(why)


def scalar(x):
    require(
        type(x) in (float, int) and math.isfinite(x) and abs(x) <= 1e7, "Invalid number"
    )
    return float(x)


def positive(x):
    require(scalar(x) >= 1e-5, "Positive dimension or property required")
    return float(x)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def multiply(a, b):
    cols = list(zip(*b))
    return [[dot(row, col) for col in cols] for row in a]


def solve(k, rhs):
    """Diagonal scaling followed by Cholesky. Reject mechanisms and near-zero pivots."""
    n = len(rhs)
    d = [math.sqrt(k[i][i]) for i in range(n)]
    require(all(d), "Unrestrained or unused node")
    l = [[0.0] * n for _ in d]
    for i in range(n):
        for j in range(i + 1):
            v = k[i][j] / d[i] / d[j] - dot(l[i][:j], l[j][:j])
            if i == j:
                require(v > 1e-11, "Unstable or ill-conditioned frame")
                l[i][j] = math.sqrt(v)
            else:
                l[i][j] = v / l[j][j]
    y = []
    for i in range(n):
        y.append((rhs[i] / d[i] - dot(l[i], y)) / l[i][i])
    for i in reversed(range(n)):
        y[i] = (y[i] - sum(l[j][i] * y[j] for j in range(i + 1, n))) / l[i][i]
    return [a / b for a, b in zip(y, d)]


def analyse(model, case):
    pts = case["nodes"]
    require(
        2 <= len(pts) <= 60 and 1 <= len(case["members"]) <= 100,
        "Use 2–60 nodes and 1–100 members",
    )
    for x, y in pts:
        scalar(x)
        scalar(y)

    def index(i):
        require(type(i) is int and 0 <= i < len(pts), "Unknown node")
        return i

    fixed = {3 * index(i) + j for i in model["clamped"] for j in range(3)}
    load = model["load"]
    target = 3 * index(load["node"]) + {"x": 0, "y": 1}[load["axis"]]
    require(
        fixed
        and target not in fixed
        and set(load) in ({"node", "axis", "mm"}, {"node", "axis", "N"}),
        "Specify one free push-in or force and a clamp",
    )
    push = "mm" in load
    value = scalar(load["mm" if push else "N"])
    require(value != 0, "Zero load")
    n = 3 * len(pts)
    k = [[0.0] * n for _ in range(n)]
    members, warnings, pairs = [], set(), set()
    for a, b, w, h in case["members"]:
        pair = tuple(sorted([index(a), index(b)]))
        require(pair not in pairs, "Duplicate member")
        pairs.add(pair)
        w, h = positive(w), positive(h)
        dx, dy = (x - y for x, y in zip(pts[b], pts[a]))
        length = positive(math.hypot(dx, dy))
        c, s = dx / length, dy / length
        normal = case["build_normal"]
        projection = abs({"x": c, "y": s, "z": 0}[normal])
        direction = (
            "in_layer"
            if projection < 1e-8
            else "across_layers"
            if projection > 1 - 1e-8
            else "oblique"
        )
        require(
            direction != "oblique",
            "Oblique layer angle needs measured directional properties. Use axis-aligned members or print flat.",
        )
        e, limit = map(positive, model["material"][direction])
        if length / h < 8:
            warnings.add("Short member relative to thickness. Shear may matter.")
        r = [[c, s, 0], [-s, c, 0], [0, 0, 1]]
        t = [row + [0] * 3 for row in r] + [[0] * 3 + row for row in r]
        axial = e * w * h / length
        q = e * w * h**3 / 12 / length**3
        u, v, f = 12 * q, 6 * q * length, 2 * q * length**2
        local = [
            [axial, 0, 0, -axial, 0, 0],
            [0, u, v, 0, -u, v],
            [0, v, 2 * f, 0, -v, f],
            [-axial, 0, 0, axial, 0, 0],
            [0, -u, -v, 0, u, -v],
            [0, v, f, 0, -v, 2 * f],
        ]
        ids = [3 * i + j for i in (a, b) for j in range(3)]
        glob = multiply(list(zip(*t)), multiply(local, t))
        for i, I in enumerate(ids):
            for j, J in enumerate(ids):
                k[I][J] += glob[i][j]
        members.append((a, b, w, h, limit, direction, length, c, s, t, local, ids))
    d = [0.0] * n
    if push:
        fixed.add(target)
        d[target] = value
    free = [i for i in range(n) if i not in fixed]
    rhs = [(value if i == target else 0) - dot(k[i], d) for i in free]
    for i, x in zip(free, solve([[k[i][j] for j in free] for i in free], rhs)):
        d[i] = x
    force = dot(k[target], d)
    residual = max(
        [abs(dot(k[i], d) - (force if i == target else 0)) for i in free], default=0
    )
    require(residual < 1e-6 * max(abs(force), 1e-9), "Equilibrium residual too large")
    samples, ends = [], []
    for a, b, w, h, limit, direction, L, c, s, t, local, ids in members:
        disp = [dot(row, [d[i] for i in ids]) for row in t]
        axial, _, m0, _, _, m1 = [dot(row, disp) for row in local]
        x, y = pts[a]
        u, v, r, U, V, R = disp
        if max(abs(r), abs(R), abs(V - v) / L, abs(U - u) / L) > 0.1:
            warnings.add("Large motion. Linear approximation may be unreliable.")
        curve = []
        for i in range(25):
            z = i / 24
            along = u * (1 - z) + U * z
            across = (
                v * (1 - 3 * z * z + 2 * z**3)
                + V * (3 * z * z - 2 * z**3)
                + L * z * (1 - z) * ((1 - z) * r - z * R)
            )
            stress = abs(axial) / (w * h) + 6 * abs((1 - z) * m0 - z * m1) / (w * h * h)
            curve.append(
                [
                    x + c * L * z,
                    y + s * L * z,
                    c * along - s * across,
                    s * along + c * across,
                    stress,
                ]
            )
            if i in (0, 24):
                ends.append(
                    dict(
                        member=[a, b],
                        node=b if i else a,
                        stress_MPa=stress,
                        direction=direction,
                        limit_MPa=limit,
                        utilization=stress / limit,
                    )
                )
        samples.append(dict(thickness=h, curve=curve))
    hot = max(ends, key=lambda row: row["utilization"])
    require(hot["utilization"] > 0, "No measurable response")
    return dict(
        name=case["name"],
        push_mm=d[target],
        force_N=force,
        peak_MPa=max(r["stress_MPa"] for r in ends),
        critical=hot,
        nominal_ratio=1 / hot["utilization"],
        members=samples,
        warnings=sorted(warnings),
        free_residual=residual,
    )


def compare(model):
    require(
        set(model) == {"load", "clamped", "material", "source", "cases"}
        and isinstance(model["source"], str)
        and model["source"].strip(),
        "Provide material source, cases, clamps and one load",
    )
    require(1 <= len(model["cases"]) <= 2, "Supply one or two designs")
    for case in model["cases"]:
        require(
            set(case) == {"name", "nodes", "members", "build_normal"}
            and isinstance(case["name"], str),
            "Check case fields",
        )
    if len(model["cases"]) == 2:
        a, b = model["cases"]
        for idx in [*model["clamped"], model["load"]["node"]]:
            require(
                a["nodes"][idx] == b["nodes"][idx],
                "Keep load and clamp locations fixed",
            )
    results = [analyse(model, c) for c in model["cases"]]
    return dict(
        input=model,
        results=results,
        scope="Static linear frame estimate. No physical or load rating.",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--demo", action="store_true")
    g.add_argument("--spec", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    result = compare(
        json.loads((a.spec or ROOT / "clip.json").read_text(encoding="utf8"))
    )
    data = json.dumps(result, allow_nan=False, indent=2)
    html = (
        (ROOT / "scripts/report.html")
        .read_text(encoding="utf8")
        .replace("MODEL_DATA", data.replace("<", "\\u003c"))
    )
    a.out.mkdir(parents=True, exist_ok=False)
    (a.out / "report.html").write_text(html, encoding="utf8")
    (a.out / "results.json").write_text(data, encoding="utf8")
    print(
        json.dumps(
            dict(
                report=str(a.out / "report.html"),
                scope=result["scope"],
                results=[
                    {k: v for k, v in r.items() if k != "members"}
                    for r in result["results"]
                ],
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        OverflowError,
        OSError,
        ZeroDivisionError,
    ) as exc:
        sys.exit(f"Unassessed. Check the frame specification. {exc}")
