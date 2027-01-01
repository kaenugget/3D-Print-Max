"""Check independent mating landmarks against labelled final-slice beads."""

import math
import re
from typing import Any

Point = tuple[float, float, float]
Record = dict[str, Any]


def required(text: str) -> bool:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return bool(
        re.search(
            r"(?<![a-z])rail|retainer|handedness|asymmetric|mirrored|left.hand|right.hand|"
            r"locating.lip|replacement.slider|directional.fit|\bnubs?\b",
            text,
            re.IGNORECASE,
        )
    )


def point(value: Any) -> Point:
    if (
        not isinstance(value, list)
        or len(value) != 3
        or not all(
            type(x) in (int, float) and math.isfinite(x) and abs(x) <= 1e6
            for x in value
        )
    ):
        raise ValueError("Expected three finite coordinates in mm")
    return value[0], value[1], value[2]


def rotation(value: Any) -> list[Point]:
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("Expected three rotation rows")
    rows = [point(row) for row in value]
    a, b, c = rows
    cross = [a[i - 2] * b[i - 1] - a[i - 1] * b[i - 2] for i in range(3)]
    if (
        any(abs(math.hypot(*row) - 1) > 1e-6 for row in rows)
        or math.dist(cross, c) > 1e-6
        or abs(sum(x * y for x, y in zip(a, b))) > 1e-6
    ):
        raise ValueError("Reflected or distorted assembly. Require a proper rotation")
    return rows


def prepare(spec: Record, reference: str) -> list[Record]:
    """Map three seating landmarks, a feature and its forbidden counterpart to the bed."""
    parts = spec.get("parts")
    if (
        spec.get("reference_sha256") != reference
        or not isinstance(parts, list)
        or not 1 <= len(parts) <= 32
    ):
        raise ValueError("Check original mating file hash and part list")
    reference_rotation = rotation(spec.get("reference_rotation"))
    probes: list[Record] = []
    names: set[str] = set()
    targets: set[Point] = set()
    for part in parts:
        if not isinstance(part, dict):
            raise ValueError("Invalid directional part")
        name = part.get("name")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("Give each physical part a distinct name")
        names.add(name)
        rows = rotation(part.get("to_bed"))
        offset = point(part.get("offset"))
        pins = part.get("anchors")
        if not isinstance(pins, list) or len(pins) != 3:
            raise ValueError("Supply three ordered seating landmarks")
        a, b, c = map(point, pins)
        u, v = [x - y for x, y in zip(b, a)], [x - y for x, y in zip(c, a)]
        normal = [u[i - 2] * v[i - 1] - u[i - 1] * v[i - 2] for i in range(3)]
        length = math.hypot(*normal)
        if length < 1e-6:
            raise ValueError("Seating landmarks must span a plane")
        wanted, forbidden = point(part.get("wanted")), point(part.get("forbidden"))
        if min(math.dist(wanted, p) for p in (a, b, c, forbidden)) < 1e-5:
            raise ValueError("Specify distinct feature and clearance locations")
        for role, p in zip(
            ("anchor1", "anchor2", "anchor3", "wanted", "forbidden"),
            (a, b, c, wanted, forbidden),
        ):
            seated = [sum(i * j for i, j in zip(row, p)) for row in reference_rotation]
            x, y, z = [
                round(d + sum(i * j for i, j in zip(row, seated)), 6)
                for d, row in zip(offset, rows)
            ]
            if role == "wanted":
                if (x, y, z) in targets:
                    raise ValueError("Repeated feature location")
                targets.add((x, y, z))
            if z <= 0:
                raise ValueError("Use positive layer-top heights")
            probes.append(
                dict(part=name, role=role, axis="x", centre=x, at=y, z=z, hits=[])
            )
    return probes


def check(probes: list[Record]) -> list[Record]:
    results = []
    for p in probes:
        hit = any(lo <= p["centre"] <= hi for lo, hi in p["hits"])
        known = bool(p.get("layer_seen")) and not p.get("unknown")
        results.append(
            dict(
                part=p["part"],
                role=p["role"],
                xyz=[p["centre"], p["at"], p["z"]],
                observed=("material" if hit else "clear") if known else "unknown",
                passed=known and hit == (p["role"] != "forbidden"),
            )
        )
    return results
