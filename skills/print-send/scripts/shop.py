"""Local print-shop ledger. No device connections or implicit stock mutations."""

import json, re
from pathlib import Path
from datetime import datetime, timezone
import printlog, estimates, print_hours
from stock_plan import check_runs, plate_sources, printer_key, run_key
from stock_inputs import unique_fields, validate_history


def configure(sub):
    p = sub.add_parser("shop", help="Local spool inventory, quotes, printers and service history")
    actions = p.add_subparsers(dest="action", required=True)
    print_hours.configure(actions)
    actions.add_parser("status")
    p = actions.add_parser("runs", help="Find shared plates without recording more hours or stock use")
    p.add_argument("printer")
    p.add_argument("--run")
    s = actions.add_parser("spool", help="Register a unique spool")
    s.add_argument("id")
    for k in ("material", "colour"):
        s.add_argument("--" + k, required=True)
    s.add_argument("--grams", type=float, required=True)
    s.add_argument("--per-kg", type=float, required=True)
    p = actions.add_parser("printer", help="Register an individual machine")
    p.add_argument("id")
    p.add_argument("--model", required=True)
    p.add_argument("--bed", nargs=3, type=float, required=True)
    p.add_argument("--nozzle", type=float, required=True)
    p.add_argument(
        "--interval", type=float, required=True, help="Owner-specified service interval in printing hours"
    )
    p.add_argument("--since", type=float, required=True, help="Hours since last service")
    p.add_argument("--hourly", type=float, default=0, help="Machine cost per running hour")
    p = actions.add_parser("service", help="Record completed maintenance and reset this machine's counter")
    p.add_argument("id")
    p.add_argument("--note", required=True)
    p = actions.add_parser("weigh", help="Correct remaining net grams from a scale")
    p.add_argument("id")
    p.add_argument("--grams", type=float, required=True)
    p = actions.add_parser("log", help="Record actual usage once per unique job, including failures")
    p.add_argument("id")
    p.add_argument("--printer", required=True)
    p.add_argument("--run", help="Verified Device run ID or full start timestamp")
    p.add_argument("--source", action="append", default=[], help="Repeat for local project labels")
    p.add_argument("--used", action="append", required=True, metavar="SPOOL=GRAMS")
    p.add_argument("--hours", type=float, required=True)
    p.add_argument("--result", choices=("pass", "fail", "mixed"), required=True)
    p = actions.add_parser("quote", help="Compare a sliced plate with local stock and machine records")
    p.add_argument("file", type=Path)
    p.add_argument("--plate", type=int, default=1)
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--spools", nargs="+", required=True, help="In the exact order of slicer weight entries")
    p.add_argument("--density", type=float)
    p.add_argument("--diameter", type=float)
    p.add_argument("--size", nargs=3, type=float, help="Whole occupied XYZ span including brim and tower")
    p.add_argument("--extra-cost", type=float, default=0)


def checked(v, positive=False):
    v = float(v)
    if not 0 <= v <= 1e8 or (positive and not v):
        raise ValueError("Invalid quantity")
    return v


def distribute(machines, db, runs, seconds, warnings):
    """Identical plates on available, matching printers. Earliest finish then lowest hourly rate."""
    if warnings or seconds <= 0:
        return dict(status="hold", reason="Resolve stock, material and timing evidence before allocation.")
    available = {}
    for row in machines:
        if set(row["review"]) - {"Service due before or during run"}:
            continue
        name = row["printer"]
        p = db["printers"][name]
        available[name] = p
    counts = {name: 0 for name in available}
    if not available:
        return dict(status="hold", reason="No matching model, envelope and nozzle.")
    import heapq

    queue = [(0, p["hourly"], name) for name, p in available.items()]
    heapq.heapify(queue)
    assigned = 0
    while queue and assigned < runs:
        count, rate, name = heapq.heappop(queue)
        p = available[name]
        if p["since"] + (count + 1) * seconds / 3600 >= p["interval"]:
            continue
        assigned += 1
        counts[name] += 1
        heapq.heappush(queue, (count + 1, rate, name))
    if assigned != runs:
        return dict(status="hold", reason="Insufficient capacity before service.", unassigned=runs - assigned)
    return dict(
        status="scenario",
        plates={k: v for k, v in counts.items() if v},
        parallel_seconds=max(counts.values()) * seconds,
        machine_cost=round(sum(available[k]["hourly"] * v * seconds / 3600 for k, v in counts.items()), 2),
        assumptions="Matching machines start together. Verify availability, individual stock, handling, profiles and first article. No dispatch or stock reservation.",
    )


def quote(a, db):
    if not 1 <= a.runs <= 100000:
        raise ValueError("Invalid number of runs")
    receipt = estimates.read(a.file, a.plate, a.density, a.diameter)
    if receipt["status"] != "estimate":
        raise ValueError(str(receipt["reasons"]))
    if len(receipt["filament_grams"]) != len(a.spools):
        raise ValueError("Match every slicer weight to one spool")
    needs = {}
    warnings = []
    meta = receipt["metadata"]
    totals = 0
    for i, (spool, grams) in enumerate(zip(a.spools, receipt["filament_grams"])):
        s = db["spools"][spool]
        needs[spool] = needs.get(spool, 0) + grams * a.runs
        for key, field in [("filament_type", "material"), ("filament_colour", "colour")]:
            items = re.split(r"[,;]", meta.get(key, ""))
            if i >= len(items) or not items[i].strip():
                warnings.append(f"Confirm {field} of filament {i + 1}")
            elif s[field].casefold() != items[i].strip(' "').casefold():
                warnings.append(f"Check {field} mismatch for filament {i + 1}")
    for name, g in needs.items():
        s = db["spools"][name]
        totals += g * s["per_kg"] / 1000
        if g <= s["remaining_g"] and g+s.get("reserve_g",0)+a.runs*s.get("startup_g",0)>s["remaining_g"]:
            warnings.append(f"{name} insufficient after startup and reserve")
        if g > s["remaining_g"]:
            warnings.append(f"{name} short by {g - s['remaining_g']:.3f} g")
    hours = receipt["seconds"] * a.runs / 3600
    machines = []
    if a.size:
        size = [checked(v, True) for v in a.size]
    for name, p in db["printers"].items():
        flags = []
        if not a.size:
            flags.append("Occupied span unknown")
        elif any(x > y for x, y in zip(size, p["bed"])):
            flags.append("Too large")
        if meta.get("printer_model", "").casefold() != p["model"].casefold():
            flags.append("Slice model differs or unknown. Re-slice for this machine.")
        try:
            nozzles = [float(n) for n in re.split("[,;]", meta.get("nozzle_diameter", ""))]
        except ValueError:
            nozzles = []
        if set(nozzles) != {p["nozzle"]}:
            flags.append("Nozzle differs or unknown")
        if p["since"] + hours >= p["interval"]:
            flags.append("Service due before or during run")
        machines.append(
            dict(
                printer=name,
                review=flags,
                estimated_cost=round(totals + p["hourly"] * hours + checked(a.extra_cost), 2),
            )
        )
    return dict(
        allocation=distribute(machines, db, a.runs, receipt["seconds"], warnings),
        grams_by_spool=needs,
        hours=hours,
        stock_review=warnings,
        material_cost=round(totals, 2),
        machines=sorted(machines, key=lambda x: (len(x["review"]), x["estimated_cost"])),
        slice=receipt,
        note="Read-only comparison in your chosen currency. No availability or compatibility approval. Check physical slots, keep-outs and machine-specific settings. Tracked jobs also update stock.",
    )


def run(a):
    file = Path(printlog.HOME) / "shop.json"
    with printlog.locked():
        import inventory
        db = inventory.read()
        printers, spools = db["printers"], db["spools"]
        history_path = file.with_name("jobs.json")
        history = json.loads(history_path.read_text(), object_pairs_hook=unique_fields) if history_path.exists() else []
        validate_history(history)
        if a.action == "runs":
            printer = inventory.resolve_printer(db, history, a.printer)
            rows = []
            def include(ident, row, state):
                token = row.get("run")
                if printer_key(row["printer"]) != printer_key(printer):
                    return
                if a.run is not None and (token is None or run_key(token) != run_key(a.run)):
                    return
                rows.append(dict(job=ident, run=token, state=state, sources=row.get("sources", []),
                                 items=row.get("items", {})))
            for job in history:
                if job["state"] in ("reserved", "active", "finished", "ok", "failed", "stopped"):
                    include(job["id"], job, job["state"])
            for ident, event in db["jobs"].items():
                if event["action"] == "log":
                    include(ident, event, event["result"])
            return dict(printer=printer, runs=rows,
                        scope="Shared local history only. Missing run IDs cannot prove uniqueness.")
        inventory.reconcile(db, history)
        allocated = inventory.busy(history)
        if a.action == "hours":
            printer = inventory.resolve_printer(db, history, a.printer)
            changed = print_hours.change(a, db, history, printer)
            result = print_hours.summary(db, history, printer)
            if changed:
                inventory.save(db)
            return result
        if a.action == "status":
            return dict(
                printers={
                    k: dict(v, service_due_in_h=round(v["interval"] - v["since"], 4))
                    for k, v in printers.items()
                },
                spools=spools,
                job_count=len(db["jobs"]),
                recent_events=db["events"][-10:],
            )
        if a.action == "quote":
            if allocated.intersection(a.spools) or any(spools[k].get("confidence")=="uncertain" for k in a.spools):
                raise ValueError("Check active or uncertain rolls before quoting")
            return quote(a, db)
        key = a.id
        if a.action in ("printer", "service"):
            key = inventory.resolve_printer(db, history, key)
            pattern = r"[\w. -]{1,100}"
        else:
            pattern = r"[\w.-]{1,100}"
        if not re.fullmatch(pattern, key):
            raise ValueError("Use a short unique ID")
        event = dict(action=a.action, id=key, at=datetime.now(timezone.utc).isoformat())
        if a.action == "spool":
            if key in spools:
                raise ValueError("Spool exists. Use weigh to reconcile.")
            if not a.material.strip() or not a.colour.strip():
                raise ValueError("Provide both material and colour")
            spools[key] = dict(
                material=a.material, colour=a.colour, remaining_g=checked(a.grams), per_kg=checked(a.per_kg)
            )
        elif a.action == "printer":
            if key in printers:
                raise ValueError("Printer already registered")
            printers[key] = dict(
                model=a.model,
                bed=[checked(v, True) for v in a.bed],
                nozzle=checked(a.nozzle, True),
                interval=checked(a.interval, True),
                since=checked(a.since),
                hourly=checked(a.hourly),
            )
        elif a.action == "service":
            event.update(note=a.note, hours=printers[key]["since"])
            printers[key]["since"] = 0
        elif a.action == "weigh":
            if key in allocated:
                raise ValueError("Roll in use")
            spools[key].update(confidence="measured",latest=None)
            event.update(before_g=spools[key]["remaining_g"], after_g=checked(a.grams))
            spools[key]["remaining_g"] = a.grams
        else:
            if key in db["jobs"] or any(j["id"]==key for j in history):
                raise ValueError("Job ID already logged. No deduction.")
            a.printer = inventory.resolve_printer(db, history, a.printer)
            check_runs(db, history, a.printer, a.run)
            if any(j["printer"] == a.printer and j["state"] in ("reserved", "active") for j in history):
                raise ValueError("Resolve the existing send before logging a separate manual print")
            event.update(run=a.run, sources=plate_sources(a.source, a.run))
            used = {}
            for pair in a.used:
                k, g = pair.split("=")
                if k in used:
                    raise ValueError("Supply one total per spool")
                if k in allocated:
                    raise ValueError("Roll in use")
                spools[k]["latest"]=None
                used[k] = checked(g)
                if used[k] > spools[k]["remaining_g"]:
                    raise ValueError("Usage exceeds inventory. Reconcile net weight.")
                spools[k]["remaining_g"] = round(spools[k]["remaining_g"] - used[k], 6)
            printers[a.printer]["since"] += checked(a.hours)
            event.update(used=used, hours=a.hours, printer=a.printer, result=a.result)
            db["jobs"][key] = event
        db["events"].append(event)
        inventory.save(db)
        return event
