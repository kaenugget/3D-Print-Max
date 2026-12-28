"""Review an ordered assembly of axis-aligned box envelopes in millimetres."""
import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AXES = "xyz"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def number(x):
    return type(x) in (float, int) and math.isfinite(x) and abs(x) <= 1e6


def vector(v, n):
    check(isinstance(v, list) and len(v) == n and all(map(number, v)), "Expected finite mm coordinates")


def box(b):
    vector(b, 6)
    check(all(b[i] < b[i+3] for i in range(3)), "Box needs positive extents")
    return b


def intersects(a, b):
    return all(min(a[i+3], b[i+3]) > max(a[i], b[i]) for i in range(3))


def sweep(b, offset):
    return [x + (min if j < 3 else max)(0, offset[j % 3]) for j, x in enumerate(b)]


def review(spec):
    check(isinstance(spec, dict) and set(spec) <= {"title","parts","magnets","lighting"}, "Unknown plan field")
    parts = spec["parts"]
    check(isinstance(spec["title"], str) and 1 <= len(parts) <= 100, "Supply title and 1–100 steps")
    by_name, holds, notes, bom = {}, [], [], Counter()
    check(sum(len(p["boxes"]) for p in parts) <= 600, "Split into subassemblies")
    for step, p in enumerate(parts):
        check(set(p) <= {"name","kind","item","color","offset","boxes","pole","tool"}, "Unknown field or unsupported motion")
        name = p["name"]
        check(isinstance(name, str) and name.strip() and name not in by_name, "Use unique part names")
        check(p["kind"] in ("print", "buy") and isinstance(p["item"], str) and p["item"].strip(), "Check BOM")
        check(re.fullmatch("#[a-fA-F0-9]{6}", p["color"]), "Use #RRGGBB")
        offset = p["offset"]
        vector(offset, 3)
        check(sum(x != 0 for x in offset) == int(step > 0), "Fix first part, then insert along one axis")
        check(p["boxes"] and all(box(b) for b in p["boxes"]), "Missing envelope")
        if "pole" in p:
            check(p["pole"] in ("N", "S") and len(p["boxes"]) == 1, "Specify one magnet box and facing pole")
        if "tool" in p:
            box(p["tool"])
        elif re.search(r'screw|bolt', p["item"], re.I):
            holds.append(f"{name} · supply the full driver access envelope")
        for other, q in by_name.items():
            pairs = [(b, c) for b in p["boxes"] for c in q["boxes"]]
            if any(intersects(b, c) for b, c in pairs):
                holds.append(f"{name} overlaps {other} when seated")
            elif any(intersects(sweep(b, offset), c) for b, c in pairs):
                holds.append(f"{other} blocks insertion of {name} at step {step+1}")
            if "tool" in p and any(intersects(p["tool"], c) for c in q["boxes"]):
                holds.append(f"{other} blocks tool access to {name}")
        by_name[name] = p
        bom[p["kind"], p["item"]] += 1

    paired = set()
    for m in spec.get("magnets", []):
        a, b = m["a"], m["b"]
        check(a != b and not paired.intersection((a,b)), "Pair each magnet once")
        paired.update((a,b))
        pa, pb = by_name[a], by_name[b]
        if pa["pole"] == pb["pole"]:
            holds.append(f"{a} and {b} repel · reverse one facing pole")
        i = AXES.index(m["axis"])
        check(m["axis"] in tuple(AXES) and number(m["max_gap"]) and m["max_gap"] >= 0, "Check pair axis and gap")
        x, y = pa["boxes"][0], pb["boxes"][0]
        gap = y[i] - x[i+3]
        if not 0 <= gap <= m["max_gap"] or any(
            abs(x[j]+x[j+3]-y[j]-y[j+3]) > 1e-6 for j in range(3) if j != i
        ):
            holds.append(f"{a} / {b} · check centres and {gap:g} mm face gap")
        notes.append(f"{a} {pa['pole']} ↔ {pb['pole']} {b} · {gap:g} mm gap. Mark facing poles and dry-fit before securing.")
        check(m["mount"] in ("surface","pocket"), "Specify magnet mounting")
        if m["mount"] == "pocket":
            for name in (a,b):
                pocket = box(m["pockets"][name])
                target = by_name[name]["boxes"][0]
                margin = min(min(target[k]-pocket[k],pocket[k+3]-target[k+3]) for k in range(3))
                notes.append(f"{name} · smallest pocket margin {margin:g} mm")
                if margin <= 0:
                    holds.append(f"{name} · tight or interfering pocket, test a coupon")
    for name,p in by_name.items():
        if ("pole" in p or re.search(r'\bmagnet\b',p["item"],re.I)) and name not in paired:
            holds.append(f"{name} · magnet pair unverified")
    if "lighting" in spec:
        light = spec["lighting"]
        check(light["diffuser"] in by_name and light["cable"] in by_name, "Model diffuser and cable route")
        wall = light["wall_mm"]
        trials = light["coupon_mm"]
        check(number(wall) and wall > 0 and trials and all(number(t) and t>0 for t in trials), "Check diffuser thicknesses")
        notes.append(f"{light['diffuser']} · declared {wall:g} mm. Compare {', '.join(map(str,trials))} mm coupons for light bleed and hotspots. Check cable bend and strain relief.")
        for key,label in (("optical_test","Diffusion"),("thermal_test","Operating temperature")):
            if light.get(key) is not True:
                holds.append(label+" needs physical verification")
    return dict(assembly=spec, holds=holds, notes=notes,
                bom=[dict(kind=k,item=i,count=n) for (k,i),n in bom.items()],
                scope="Straight box sweeps from declared starts. Touching is allowed. No retention, electrical or heat certification.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true")
    group.add_argument("--spec", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = review(json.loads((args.spec or ROOT / "lamp.json").read_text(encoding="utf8")))
    data = json.dumps(result, indent=2, allow_nan=False)
    html = Path(__file__).with_name("report.html").read_text(encoding="utf8")
    args.out.mkdir(parents=True)
    (args.out / "report.html").write_text(html.replace("ASSEMBLY_DATA", data.replace("<", "\\u003c")), encoding="utf8")
    (args.out / "results.json").write_text(data, encoding="utf8")
    print(args.out / "report.html")
    for issue in result["holds"]:
        print("Review:", issue)
    return 2 if result["holds"] else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, TypeError, KeyError, OSError, IndexError, OverflowError) as error:
        raise SystemExit(f"Unassessed. Check assembly input. {error}")
