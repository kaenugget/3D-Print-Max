"""Physical roll tracking. All writes share printlog's lock and the shop ledger."""

from collections import Counter
import json
import re
from pathlib import Path
from statistics import median

import printlog
import profiles
import shop
from stock_inputs import (ENDED, LIVE, Ledger, read_ledger, slot_key, valid_weights,
                          validate_history, validate_ledger)


def configure(sub):
    actions = sub.add_parser(
        "inventory", help="Track rolls, check runway and reconcile usage"
    ).add_subparsers(dest="action", required=True)
    actions.add_parser("status")
    actions.add_parser("detail").add_argument("job")
    p = actions.add_parser("load")
    p.add_argument("printer")
    p.add_argument("slot")
    p.add_argument("roll")
    p.add_argument("--reserve", type=float, help="Keep current reserve, initially 20 g")
    p.add_argument(
        "--startup",
        type=float,
        help="Additional uncounted grams on first tool only",
    )
    p = actions.add_parser("weigh")
    p.add_argument("roll")
    p.add_argument("--gross", required=True, type=float)
    p.add_argument("--tare", type=float)
    p = actions.add_parser("usage")
    p.add_argument("--month", default=printlog.now()[:7])
    for name in ("measure", "manual"):
        p = actions.add_parser(name)
        p.add_argument("job")
        p.add_argument("roll")
        p.add_argument("grams", type=float)


def save(db: Ledger) -> None:
    validate_ledger(db)
    printlog.atomic(
        Path(printlog.HOME) / "shop.json",
        json.dumps(db, allow_nan=False, indent=2) + "\n",
    )


def read() -> Ledger:
    return read_ledger(Path(printlog.HOME) / "shop.json")


def printer_key(name: str) -> str:
    key = " ".join(name.split()).casefold()
    if not key:
        raise ValueError("Printer name cannot be blank")
    return key


def resolve_printer(db: Ledger, history: list[dict], name: str) -> str:
    """Keep the unique stored spelling, never merge conflicting device records."""
    key = printer_key(name)
    labels = set(db.get("printers", {})) | set(db.get("slots", {}))
    labels.update(job["printer"] for job in history)
    matches = [label for label in labels if printer_key(label) == key]
    if len(matches) > 1:
        raise ValueError("Ambiguous printer names. Check registered printers, roll slots and job history "
                         "and resolve duplicate labels before proceeding.")
    return matches[0] if matches else " ".join(name.split())


def busy(history: list[dict]) -> set[str]:
    return {
        row["roll"]
        for job in history
        if job["state"] in ("reserved", "active")
        for row in job.get("inventory", {}).get("rolls", [])
    }


def plan(db, printer, nozzle, routes, gui, flow, history):
    printer = resolve_printer(db, history, printer)
    slots = db.get("slots", {}).get(printer)
    if slots is None:
        return dict(tracked=False, rolls=[], holds=[])
    holds, rows = [], []
    weights = gui.get("filament_grams") or []
    if not valid_weights(weights, set(routes)):
        return dict(
            tracked=True, rolls=[], holds=["Unresolved per-tool sliced weights"]
        )
    first = str((gui.get("first_tool") or {}).get("tool"))
    if first not in routes:
        if len(routes) == 1:
            first = next(iter(routes))
        else:
            holds.append("Unknown starting tool")
    allocated = busy(history)
    routed = {slots.get(slot_key(r["slot"])) for r in routes.values()}
    for t, route in routes.items():
        slot = slot_key(route["slot"])
        key = slots.get(slot)
        if not key:
            holds.append(f"{slot} has no assigned roll")
            continue
        s = db["spools"][key]
        grams = weights[int(t)]
        if key in allocated or any(row["roll"] == key for row in rows):
            holds.append(f"{key} already allocated")
        if s.get("confidence") == "uncertain":
            holds.append(f"Weigh {key} after interrupted or untracked use")
        if s["material"].casefold() != route["material"].casefold() or profiles.colour(
            s["colour"]
        ) != profiles.colour(route["colour"]):
            holds.append(f"{key} material or colour mismatch")
        context = [
            printer,
            str(nozzle),
            s["material"].casefold(),
            s["colour"].casefold(),
            flow,
        ]
        # Only single-tool receipts identify how much extra that first roll used.
        samples = []
        if len(routes) == 1:
            for event in reversed(db["jobs"].values()):
                if (event.get("context") == context and key in event.get("actual", {})
                        and event["result"] in ("ok", "finished")):
                    samples.append(event["actual"][key] - event["slice"][key])
                    if len(samples) == 10:
                        break
        learned = max(0, median(samples)) if len(samples) >= 3 else 0
        extra = max(
            s["startup_g"] if t == first else 0, learned
        )
        left = round(s["remaining_g"] - grams - extra, 6)
        margin = round(left - s["reserve_g"], 6)
        if margin < 0:
            holds.append(f"{key} short by {-margin:g} g including reserve")
        backups = [
            k
            for k, b in db["spools"].items()
            if k != key
            and k not in routed
            and k not in allocated
            and b.get("confidence") != "uncertain"
            and b["material"].casefold() == s["material"].casefold()
            and profiles.colour(b["colour"]) == profiles.colour(s["colour"])
            and b["remaining_g"]
            >= grams + max(extra, b.get("startup_g", 0)) + b.get("reserve_g", 20)
        ]
        rows.append(
            dict(
                roll=key,
                slot=slot,
                tool=t,
                remaining_g=s["remaining_g"],
                slice_g=grams,
                extra_g=extra,
                reserve_g=s["reserve_g"],
                after_g=left,
                margin_g=margin,
                confidence=s.get("confidence", "declared"),
                samples=len(samples),
                context=context,
                backup_candidates=backups,
            )
        )
    return dict(
        tracked=True,
        rolls=rows,
        holds=holds,
        notice="Reserve stays on the roll. Extra is a supplied or learned allowance. Verify actual rolls and backup settings.",
    )


def check_rolls(db: Ledger, history: list[dict]) -> None:
    """Every sent job must account for its rolls before any balance changes or roll is offered."""
    validate_history(history)
    tracked = {printer_key(name) for name in db.get("slots", {})}
    for index, job in enumerate(history):
        stock, live = job.get("inventory", {}), job["state"] in LIVE
        rows = stock.get("rolls", [])
        if live and not rows and stock.get("tracked") is not False and printer_key(job["printer"]) in tracked:
            raise ValueError(f"Missing inventory for the {job['state']} job at history index {index}. "
                             "Verify the printer and finish that job before using its rolls.")
        if not live and (job["state"] not in ENDED or job["id"] in db["jobs"]):
            continue
        if any(row["roll"] not in db["spools"] for row in rows):
            raise ValueError(f"Unknown roll for the job at history index {index}. Recover its stock record.")
        if rows and not live and "finished_at" not in job:
            raise ValueError(f"Missing finished_at for the job at history index {index}.")


def reconcile(db, history):
    check_rolls(db, history)
    changed = False
    for job in history:
        rows = job.get("inventory", {}).get("rolls", [])
        key = job["id"]
        if (
            not rows
            or key in db["jobs"]
            or job["state"] not in ("ok", "finished", "failed", "stopped")
        ):
            continue
        complete = job["state"] in ("ok", "finished")
        event = dict(
            id=key,
            printer=job["printer"],
            action="tracked",
            result=job["state"],
            at=job["finished_at"],
            used={},
            actual={},
            slice={},
            rates={},
            before={},
            context=rows[0]["context"] if len(rows) == 1 else None,
            evidence=job.get("extrusion", {}),
        )
        for row in rows:
            k = row["roll"]
            s = db["spools"][k]
            event["before"][k] = s["remaining_g"]
            event["slice"][k] = row["slice_g"]
            event["rates"][k] = s["per_kg"]
            layers = job.get("layer_e", {}).get(row["tool"], {})
            partial = (
                not complete and "through_layer" in job and sum(layers.values()) > 0
            )
            if complete or partial:
                fraction = (
                    1
                    if complete
                    else sum(
                        v for i, v in layers.items() if int(i) <= job["through_layer"]
                    )
                    / sum(layers.values())
                )
                g = round(row["slice_g"] * fraction + row["extra_g"], 6)
                if partial:
                    event["through_layer"] = job["through_layer"]
                    event["partial_estimate"] = (
                        "Weighted by positive XY extrusion. Verify by scale."
                    )
                event["used"][k] = g
                s["remaining_g"] = round(max(0, s["remaining_g"] - g), 6)
            if (
                not complete
                or event["before"][k] != row["remaining_g"]
                or row["after_g"] < 0
            ):
                s["confidence"] = "uncertain"
            else:
                s["confidence"] = "estimated"
            s["latest"] = key
        db["jobs"][key] = event
        db["events"].append(dict(action="tracked", id=key, at=event["at"]))
        changed = True
    if changed:
        save(db)
    return db


def usage(db, month):
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[012])", month):
        raise ValueError("Use YYYY-MM")
    totals = {}
    pending = []
    labelled = {}
    startup = 0
    for key, event in db["jobs"].items():
        if not event["at"].startswith(month):
            continue
        if event["result"] in ("failed", "stopped") and set(
            event.get("slice", {})
        ) - set(event["actual"]):
            pending.append(key)
        if event["result"] in ("ok", "finished"):
            evidence = event.get("evidence", {})
            startup += sum(evidence.get("startup_positive_e_mm", {}).values())
            for features in evidence.get("labelled_mm", {}).values():
                for name, length in features.items():
                    labelled[name] = round(labelled.get(name, 0) + length, 4)
        for k, g in event["used"].items():
            row = totals.setdefault(
                k, dict(used_g=0, cost=0, failed_or_stopped_g=0, estimated_g=0)
            )
            row["used_g"] += g
            row["cost"] += (
                g * event.get("rates", {}).get(k, db["spools"][k]["per_kg"]) / 1000
            )
            if event["result"] in ("failed", "stopped", "fail"):
                row["failed_or_stopped_g"] += g
            if event["action"] == "tracked" and k not in event["actual"]:
                row["estimated_g"] += g
    return dict(
        month=month,
        rolls=totals,
        unknown_usage=pending,
        completed_slice_evidence=dict(
            labelled_mm=labelled,
            startup_positive_e_mm=round(startup, 4) if labelled else None,
            scope="Planned positive E in mm only. Not actual purge mass. Never add to the total.",
        ),
        used_g=round(sum(x["used_g"] for x in totals.values()), 4),
        cost=round(sum(x["cost"] for x in totals.values()), 4),
    )


def run(a, history):
    db = reconcile(read(), history)
    if a.action == "detail":
        return db["jobs"][a.job]
    if a.action == "usage":
        return usage(db, a.month)
    if a.action == "status":
        totals = Counter()
        for event in db["jobs"].values():
            totals.update(event["used"])
        for name, roll in db["spools"].items():
            roll.setdefault("confidence", "declared")
            roll["logged_usage_g"] = round(totals[name], 6)
        return dict(
            rolls=db["spools"],
            slots=db.get("slots", {}),
            in_use=sorted(busy(history)),
            month=usage(db, printlog.now()[:7]),
        )
    k = a.roll
    s = db["spools"][k]
    allocated = busy(history)
    if k in allocated:
        raise ValueError(
            "Roll in use. Resolve the active job before adjusting inventory."
        )
    now = printlog.now()
    if a.action == "load":
        slots = db.setdefault("slots", {})
        dest = slots.setdefault(resolve_printer(db, history, a.printer), {})
        target = slot_key(a.slot)
        if dest.get(target) in allocated:
            raise ValueError("Check printer and slot availability")
        for mapping in slots.values():
            for slot in list(mapping):
                if mapping[slot] == k:
                    del mapping[slot]
        dest[target] = k
        s.update(
            reserve_g=shop.checked(s.get("reserve_g", 20) if a.reserve is None else a.reserve),
            startup_g=shop.checked(s.get("startup_g", 0) if a.startup is None else a.startup),
        )
    elif a.action == "weigh":
        if a.tare is None and "tare_g" not in s:
            raise ValueError("Provide --tare for this physical spool")
        tare = shop.checked(a.tare if a.tare is not None else s["tare_g"])
        s.update(
            tare_g=tare,
            remaining_g=shop.checked(shop.checked(a.gross) - tare),
            confidence="measured",
            latest=None,
        )
    elif a.action == "manual":
        grams = shop.checked(a.grams, True)
        if a.job in db["jobs"] or any(j["id"] == a.job for j in history):
            raise ValueError("Duplicate job ID")
        s.update(remaining_g=shop.checked(s["remaining_g"] - grams), latest=None)
        db["jobs"][a.job] = dict(
            action="manual", at=now, used={k: grams}, result="manual"
        )
    else:
        event = db["jobs"][a.job]
        if (
            event["action"] != "tracked"
            or s.get("latest") != a.job
            or k in event["actual"]
        ):
            raise ValueError(
                "Only correct the latest tracked use once, before other adjustments"
            )
        grams = shop.checked(a.grams)
        s.update(
            remaining_g=shop.checked(event["before"][k] - grams), confidence="estimated"
        )
        event["actual"][k] = event["used"][k] = grams
    db["events"].append(dict(action=a.action, id=k, at=now, after_g=s["remaining_g"]))
    save(db)
    return dict(roll=k, stock=s, slots=db.get("slots", {}))


def current(history):
    return reconcile(read(), history)


def card_html(card):
    from html import escape

    report = card.get("inventory", {})
    if not report.get("tracked"):
        return "<p>Roll stock untracked. Verify net grams before sending.</p>"
    lines = [
        '<div style="border:1px solid #cedddc;padding:12px;border-radius:12px;margin:12px 0"><b>Filament remaining</b>'
    ]
    for r in report["rolls"]:
        need = r["slice_g"] + r["extra_g"]
        total = max(r["remaining_g"], need + r["reserve_g"])
        colour = "#953e0e" if r["margin_g"] < 0 else "#11685c"
        label = "short of target" if r["margin_g"] < 0 else "above reserve"
        lines.append(
            f'<div style="margin-top:6px">{escape(r["slot"])} · {escape(r["roll"])} · {r["remaining_g"]:g} g {escape(r["confidence"])}</div>'
            f'<div style="display:flex;overflow:hidden;background:#d6e8e4;height:8px;border-radius:8px;margin:7px 0">'
            f'<div style="background:#167c74;width:{need * 100 / total}%"></div>'
            f'<div style="background:#e7b05f;width:{r["reserve_g"] * 100 / total}%"></div></div>'
            f"<div>{r['slice_g']:g} g slice + {r['extra_g']:g} g extra · {r['reserve_g']:g} g reserve</div>"
            f'<b style="color:{colour}">{abs(r["margin_g"]):g} g {label}</b> · '
            + (
                f"{r['after_g']:g} g expected left"
                if r["after_g"] >= 0
                else f"{-r['after_g']:g} g more needed to finish"
            )
        )
    lines.append(
        "<div><small>Extra is a declared or learned estimate. Startup waste can vary.</small></div></div>"
    )
    return "".join(lines)
