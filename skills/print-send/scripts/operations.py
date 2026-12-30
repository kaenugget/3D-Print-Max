"""Read-only analysis of actual sliced plates. No device connection."""

from pathlib import Path
import json
import math
import zipfile
import xml.etree.ElementTree as ET
import slices

COMMANDS = ("progress", "support-lock", "pockets", "production")


def configure(sub):
    for name, help_text in zip(
        COMMANDS,
        (
            "Map Bambu object labels to first and last depositing layers",
            "Record support settings from a verified slice",
            "Compare planned insert pauses to sampled cavity closure",
            "Compare sliced batch scenarios against deadlines and spool stock",
        ),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("file", type=Path)
        if name != "production":
            p.add_argument("--plate", type=int, default=1)
        if name == "progress":
            p.add_argument("--layer", required=True, type=int)
            p.add_argument("--expect-sha256")
        if name == "support-lock":
            p.add_argument("--out", type=Path, required=True)
        if name == "pockets":
            p.add_argument("--spec", type=Path, required=True)
            p.add_argument(
                "--require-smooth",
                action="store_true",
                help="Hold on enabled or unknown fuzzy skin anywhere on this plate",
            )


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plate(path, number, **kwargs):
    require(
        number > 0 and (number == 1 or zipfile.is_zipfile(path)),
        "Invalid plate selection",
    )
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            require(
                z.namelist().count(f"Metadata/plate_{number}.gcode") == 1,
                "Select one sliced plate. Export the requested plate from Studio first.",
            )
    return slices.inspect(path, number, **kwargs)


def labels(path, number):
    if not zipfile.is_zipfile(path):
        return {}
    with zipfile.ZipFile(path) as z:
        key = "Metadata/model_settings.config"
        if key not in z.namelist():
            return {}
        root = ET.fromstring(z.read(key))

    def fields(node):
        return {x.get("key"): x.get("value") for x in node.findall("metadata")}

    objects = {}
    for obj in root.findall("object"):
        require(obj.get("id") not in objects, "Ambiguous object IDs")
        objects[obj.get("id")] = dict(
            name=fields(obj).get("name"),
            parts=[fields(p).get("name") for p in obj.findall("part")],
        )
    result = {}
    for layer in root.findall("plate"):
        if fields(layer).get("plater_id") != str(number):
            continue
        for item in layer.findall("model_instance"):
            data = fields(item)
            key = data.get("identify_id")
            if not key:
                continue
            require(key not in result, "Duplicate instance identifiers")
            result[key] = dict(objects.get(data.get("object_id"), {}), **data)
    return result


def progress(a, info):
    require(0 < a.layer <= (info["layers"] or 0), "Layer outside plate")
    holds = list(info["errors"])
    if a.expect_sha256 and info["sha256"] != a.expect_sha256:
        holds.append("slice-changed")
    if info["settings"].get("print_sequence") != ["by layer"]:
        holds.append("unknown-or-sequential-order")
    if info["unmapped_deposition"] or not info["object_layers"]:
        holds.append("incomplete-object-markers")
    ids = labels(a.file, a.plate)
    enabled = None
    if zipfile.is_zipfile(a.file):
        with zipfile.ZipFile(a.file) as z:
            if "Metadata/slice_info.config" in z.namelist():
                for section in ET.fromstring(
                    z.read("Metadata/slice_info.config")
                ).findall("plate"):
                    meta = {
                        e.get("key"): e.get("value")
                        for e in section.findall("metadata")
                    }
                    if meta.get("index") != str(a.plate):
                        continue
                    enabled = meta.get("label_object_enabled") == "true"
                    for node in section.findall("object"):
                        marker = node.get("identify_id")
                        if marker not in ids or ids[marker].get("name") != node.get(
                            "name"
                        ):
                            holds.append("ambiguous-object-label")
    if a.layer and info["layer_steps"] is None and info["layers"] != 1:
        holds.append("ambiguous-layer-sequence")
    if ids and set(ids) != set(info["object_layers"]):
        holds.append("object-list-mismatch")
    rows = []
    for key, event in info["object_layers"].items():
        label = ids.get(key, {})
        phase = (
            "unknown"
            if holds
            else "past-last-deposition"
            if a.layer > event["last"]
            else "not-started"
            if a.layer < event["first"]
            else "within-layer-range"
        )
        rows.append(
            dict(
                marker=key,
                metadata=label,
                phase=phase,
                **event,
                skip_group=label.get("parts")
                if enabled and not holds and label.get("parts")
                else "unknown",
            )
        )
    for row in rows:
        row["sliced_colours"] = [
            info["settings"].get("filament_colour", [])[tool]
            if 0 <= tool < len(info["settings"].get("filament_colour", []))
            else None
            for tool in row["tools"]
        ]
        row["group_part_count"] = (
            len(row["skip_group"]) if isinstance(row["skip_group"], list) else None
        )
    return dict(
        object_labels_enabled=enabled,
        plate=a.plate,
        layer=a.layer,
        sha256=info["sha256"],
        objects=rows,
        holds=holds,
        limits="Sliced ranges only. Confirm the job, visible group and actual part condition in Device. Never skip automatically.",
    )


def verify_support(path, project, info, overrides):
    lock = json.loads(Path(path).read_text())
    require(
        lock["schema"] == "support-v1"
        and set(lock["settings"]) == set(slices.SUPPORT)
        and all(isinstance(v, list) and v for v in lock["settings"].values()),
        "Incomplete support lock",
    )
    rows, holds = {}, []
    for k, expected in lock["settings"].items():
        saved = project.get(k)
        saved = saved if isinstance(saved, list) else [saved]
        actual = info["settings"].get(k)
        changes = [
            r
            for items in (overrides, info.get("overrides"))
            for r in items or []
            if r[2] == k and [r[3]] != expected
        ]
        if expected != saved or expected != actual or changes:
            rows[k] = dict(
                requested=expected, saved=saved, emitted=actual, overrides=changes
            )
            holds.append("support-mismatch-" + k)
    if lock["support_layers"] and not info["support_layers"]:
        holds.append("support-paths-missing")
    return dict(
        differences=rows,
        holds=holds,
        layers=info["support_layers"],
        reference=lock["sha256"],
    )


def pockets(a):
    specs = json.loads(a.spec.read_text())
    require(1 <= len(specs) <= 30, "Specify 1–30 pockets")
    points, holds = [], []
    for item in specs:
        require(
            item["method"] in ("enclosed", "press-fit", "snap-fit")
            and 0 < item["floor"] < item["roof"]
            and math.isfinite(item["roof"])
            and 1 <= len(item["xy"]) <= 20,
            "Invalid pocket",
        )
        for xy in item["xy"]:
            require(
                len(xy) == 2 and all(math.isfinite(v) for v in xy),
                "Invalid plate coordinates",
            )
            points.append(dict(xy=xy, samples=[]))
    info = plate(a.file, a.plate, coverage=points)
    holds.extend(info["errors"])
    if info["settings"].get("print_sequence") != ["by layer"]:
        holds.append("unknown-or-sequential-order")
    if a.require_smooth and (
        info["settings"].get("fuzzy_skin") != ["none"]
        or info["overrides"] is None
        or any(r[2] == "fuzzy_skin" and r[3] != "none" for r in info["overrides"])
    ):
        holds.append("fuzzy-skin-or-unknown-overrides")
    rows, used = [], set()
    for item in specs:
        closed = item["method"] == "enclosed"
        hits = []
        for xy in item["xy"]:
            samples = points.pop(0)["samples"]
            zs = [0] + [s["z"] for s in samples]
            if (
                any(not math.isfinite(z) or z <= prev for prev, z in zip(zs, zs[1:]))
                or not any(
                    abs(s["z"] - item["floor"]) < 1e-5
                    and s["tools"]
                    and not s.get("unknown")
                    for s in samples
                )
                or not any(abs(s["z"] - item["roof"]) < 1e-5 for s in samples)
            ):
                holds.append("unverified-floor-or-roof-" + item["name"])
            usable = [
                (i + 1, s)
                for i, s in enumerate(samples)
                if s["z"] > item["floor"] + 1e-5
            ]
            first = next(((i, s["z"]) for i, s in usable if s["tools"]), None)
            if (
                not usable
                or any(s.get("unknown") for _, s in usable)
                or not any(
                    s["z"] <= item["roof"] + 1e-5 and not s["tools"] for _, s in usable
                )
                or (first and first[1] <= item["roof"] + 1e-5)
                or bool(first) != closed
            ):
                holds.append("check-pocket-" + item["name"])
            if first:
                hits.append(first[0])
        pause = item.get("pause_layer")
        if (
            "hardware_mm" in item
            and amount(item["hardware_mm"]) > item["roof"] - item["floor"] + 1e-5
        ):
            holds.append("hardware-too-tall-" + item["name"])
        if closed:
            if (
                not hits
                or type(pause) is not int
                or pause < 1
                or pause != min(hits) - 1
                or pause > len(samples)
                or samples[pause - 1]["z"] <= item["floor"]
                or sum(p["layer"] == pause for p in info["pause_commands"]) != 1
            ):
                holds.append("check-pause-" + item["name"])
            used.add(pause)
        elif pause is not None:
            holds.append("unexpected-pause-" + item["name"])
        rows.append(dict(name=item["name"], first_cover_layers=hits, planned=pause))
    if any(p["layer"] not in used for p in info["pause_commands"]):
        holds.append("unassigned-pause")
    return dict(
        sha256=info["sha256"],
        pockets=rows,
        holds=sorted(set(holds)),
        limits="Sampled XY bead coverage and layer markers only. Confirm pause timing, polarity and seating in Preview.",
    )


def run(a):
    if a.cmd == "production":
        return production(a.file)
    if a.cmd == "pockets":
        return pockets(a)
    info = plate(a.file, a.plate)
    if a.cmd == "progress":
        return progress(a, info)
    require(
        not info["errors"] and all(info["settings"].get(k) for k in slices.SUPPORT),
        "Support settings incomplete or slice has errors",
    )
    result = dict(
        schema="support-v1",
        sha256=info["sha256"],
        support_layers=info["support_layers"],
        settings={k: info["settings"][k] for k in slices.SUPPORT},
    )
    with a.out.open("x") as f:
        json.dump(result, f, indent=2)
    return result


def amount(value):
    require(
        type(value) in (int, float) and math.isfinite(value) and value >= 0,
        "Use finite nonnegative values",
    )
    return value


def count(value):
    require(
        type(value) is int and 0 <= value <= 1000000,
        "Expected nonnegative integer count",
    )
    return value


def production(path):
    """Compare alternative single-printer recipes, using whole repeats of each plate."""
    plan = json.loads(path.read_text())
    target = count(plan["sets"])
    from profiles import colour
    stock = plan["spools"]
    if plan.get("inventory") is True:
        import inventory, printlog
        from stock_inputs import unique_fields
        with printlog.locked():
            ledger = Path(printlog.HOME)/"jobs.json"
            history = json.loads(ledger.read_text(), object_pairs_hook=unique_fields) if ledger.exists() else []
            db = inventory.current(history)
            for key in stock:
                s = db["spools"][key]
                require(key not in inventory.busy(history) and s.get("confidence")!="uncertain", "Check roll "+key)
                stock[key] = dict(grams=s["remaining_g"], reserve=s.get("reserve_g",20),
                                  per_kg=s["per_kg"],material=s["material"],colour=s["colour"],
                                  extra=s.get("startup_g",0))
    per_set = plan["per_set"]
    good = plan.get("good", {})
    pending = plan.get("pending", {})
    require(set(pending) <= set(per_set), "Unexpected pending part")
    require(
        target
        and per_set
        and all(count(v) for v in per_set.values())
        and plan["options"],
        "Missing order",
    )
    require(set(good) <= set(per_set), "Unexpected finished part")
    change = amount(plan.get("change_minutes", 0)) * 60
    budget = amount(plan["hours"]) * 3600
    setup = amount(plan.get("setup_minutes", 0)) * 60
    results = []
    unverified = set()
    for name, rows in plan["options"].items():
        plates, seen = [], set()
        for row in rows:
            info = plate(path.parent / row["file"], row.get("plate", 1), budget=True)
            require(
                not info["errors"] and info.get("grams") and info["seconds"],
                "Unverified plate " + row["file"],
            )
            require(
                len(info["filament_grams"]) == len(row["spools"]),
                "Map every weight entry to a spool",
            )
            yields = row["output"]
            require(
                yields
                and not seen.intersection(yields)
                and all(count(n) for n in yields.values()),
                "Use one producing plate per part with positive counts",
            )
            seen.update(yields)
            for i, spool in enumerate(row["spools"]):
                source = stock[spool]
                for key, field in (
                    ("material", "filament_type"),
                    ("colour", "filament_colour"),
                ):
                    if key not in source:
                        unverified.add(spool + " " + key)
                    if key in source:
                        require(
                            (colour(info["settings"][field][i]) == colour(source[key]) if key == "colour"
                             else info["settings"][field][i].lower() == source[key].lower()),
                            "Spool mismatch " + spool,
                        )
            plates.append((row, info))
        require(seen == set(per_set), "All options must produce the same set of parts")

        def quote(n, credit_pending=False):
            needs, schedule, elapsed, run_time, cost, units = {}, [], setup, 0, 0, 0
            extras = {}
            for row, info in plates:
                deficit = {
                    k: max(
                        0,
                        n * per_set[k]
                        - count(good.get(k, 0))
                        - (count(pending.get(k, 0)) if credit_pending else 0),
                    )
                    for k in row["output"]
                }
                runs = max((deficit[k] + v - 1) // v for k, v in row["output"].items())
                if not runs:
                    continue
                duration = runs * info["seconds"]
                start = elapsed + (change if units else 0)
                elapsed = start + duration + change * (runs - 1)
                run_time += duration
                units += runs
                for key, qty in row["output"].items():
                    extras[key] = runs * qty - deficit[key]
                for spool, grams in zip(row["spools"], info["filament_grams"]):
                    needs[spool] = needs.get(spool, 0) + (grams + (amount(stock[spool].get("extra",0)) if grams else 0)) * runs
                schedule.append(
                    dict(
                        file=row["file"],
                        plate=row.get("plate", 1),
                        sha256=info["sha256"],
                        runs=runs,
                        start_seconds=start,
                        end_seconds=elapsed,
                        output_per_run=row["output"],
                        sample_review=dict(
                            stage="planning-only", approval=False,
                            required=["owner-tested first piece", "centre and edge copies from this plate"]
                            if target > 1 or runs > 1 else ["owner-tested first piece"],
                            next_step="Use preflight with --batch-size, --case and --setup. Start with --pilot, then supply --sample JOB_ID.",
                        ),
                        support_layers=info["support_layers"],
                        labelled_extrusion_mm_per_run=info["labelled_extrusion_mm"],
                        grams_per_run=info["grams"],
                        tool_changes_per_run=len(info["tool_changes"]),
                    )
                )
            if not units:
                elapsed = 0
            shortage = {}
            for spool, g in needs.items():
                cost += amount(stock[spool]["per_kg"]) * g / 1000
                short = (
                    g
                    - amount(stock[spool]["grams"])
                    + amount(stock[spool].get("reserve", 0))
                )
                if short > 1e-7:
                    shortage[spool] = round(short, 4)
            machine = run_time * amount(plan.get("hourly", 0)) / 3600
            other = amount(plan.get("setup_cost", 0)) if units else 0
            sunk = amount(plan.get("spent", 0))
            total = machine + cost + other + sunk
            return dict(
                sets=n,
                fits=not shortage and elapsed <= budget,
                seconds=elapsed,
                late_seconds=max(0, elapsed - budget),
                grams=needs,
                short_grams=shortage,
                material=round(cost, 3),
                machine=round(machine, 3),
                setup=other,
                already_spent=sunk,
                total=round(total, 3),
                cost_per_set=round(total / n, 3) if n else None,
                schedule=schedule,
                surplus=extras,
            )

        lo, hi = 0, target
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if quote(mid)["fits"]:
                lo = mid
            else:
                hi = mid - 1
        results.append(
            dict(
                option=name,
                requested=quote(target),
                achievable=quote(lo),
                if_pending_succeeds=quote(target, True) if pending else None,
            )
        )
    results.sort(
        key=lambda r: (
            -r["achievable"]["sets"],
            r["achievable"]["total"],
            r["achievable"]["seconds"],
        )
    )
    feasible = [r for r in results if r["requested"]["fits"]]
    return dict(
        unverified_spool_fields=sorted(unverified),
        options=results,
        cheapest=feasible[0]["option"] if feasible else None,
        fastest=min(feasible, key=lambda x: x["requested"]["seconds"])["option"]
        if feasible
        else None,
        holds=[] if results[0]["requested"]["fits"] else ["target-exceeds-budget"],
        limits="Single printer, complete plate repeats, owner-declared yields and usable stock. Includes sliced waste in totals. No automatic dispatch or inventory deduction.",
    )
