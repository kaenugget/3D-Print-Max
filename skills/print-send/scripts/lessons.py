"""Local owner observations, kept separate from machine outcomes and send approvals."""

import json
import math
from collections import Counter
from pathlib import Path

import printlog
import profiles

QUESTIONS = {
    "travel": "After cooling, how far does the joint move freely in each direction? Does it stay captive?",
    "insertion": "Does it seat fully without catching? Record orientation and force.",
    "release": "How much force is needed for intentional release after repeated use?",
    "load": "What load, duration and residual sag did you measure?",
    "plate": "How did centre and edge copies compare on this full plate?",
    "slow-pull": "After cooling, does the connector hold during a slow pull?",
    "fast-pull": "How does the cooled connector behave on a quick pull?",
    "play": "What side play did you measure after repeated insertion?",
    "grip": "Does the chosen grip still hold securely after repeated use?",
    "magnet": "Does the connector stay seated, and how much wobble remains?",
    "exposure": "Is enough of the fitted component exposed?",
    "texture": "How does the surface feel where you hold it?",
    "supports": "Did supports release cleanly without damaging the part?",
    "opacity": "Can you see the base colour through the design under normal light?",
    "snap": "Does the snap engage and release without cracking or loosening?",
    "fit": "What clearance or interference did you measure on the cooled part?",
    "finish": "Which surface defects remain on the cooled print?",
    "adhesion": "Did the first layer stay flat across the footprint?",
    "calibration": "What setting did you test and what did you measure?",
    "function": "Does the cooled part work as intended?",
}
RULES = {
    "sleeve": ["grip", "magnet", "exposure", "texture", "supports"],
    "magnet": ["magnet"],
    "snap": ["snap"],
    "grip": ["grip"],
    "bookmark": ["opacity"],
    "coaster": ["opacity"],
    "logo": ["opacity"],
    "fuzzy": ["texture"],
    "calibration": ["calibration"],
    "support": ["supports"],
}
TERMINAL = ("ok", "finished", "failed", "stopped")
RESULTS = ("pass", "mixed", "fail", "unknown")


def configure(sub):
    p = sub.add_parser("review", help="Inspect a finished job or save owner checks after cooling")
    p.add_argument("id", help="Job ID or legacy ID from learn")
    p.add_argument(
        "--check",
        action="append",
        default=[],
        metavar="FEATURE=RESULT",
        help="Repeat with pass, mixed, fail or unknown. Features include " + ", ".join(QUESTIONS),
    )
    p.add_argument("--usable", type=int, help="Owner-confirmed usable pieces after cooling")
    p.add_argument("--used-g", type=float, help="Optional measured total consumption in grams, including waste")
    p.add_argument("--clean", choices=("yes","no","unknown"), help="Owner confirmation for setup advice")
    p.add_argument("--note", help="Local observation or measurement for these checks")
    p = sub.add_parser("learn", help="Recall physical outcomes and unanswered questions")
    p.add_argument("--printer")
    p.add_argument("--case", help="Exact reusable case or job name")
    p.add_argument("--feature", choices=QUESTIONS)


def prompts(job):
    if job.get("features"):
        return job["features"]
    label = (job.get("case", "") + " " + job.get("name", "Unnamed job")).casefold()
    found = [q for word, checks in RULES.items() if word in label for q in checks]
    return list(dict.fromkeys(found)) or ["function"]


def context(job, gui, args):
    case = (args.case or job.get("case") or job.get("name", "Unnamed job")).strip().casefold()
    setup = (args.setup or job.get("setup", "")).strip()
    if not case or len(case) > 160 or len(setup) > 300:
        raise ValueError("Use a case up to 160 characters and a setup up to 300 characters")
    job.update(case=case, setup=setup, features=list(dict.fromkeys(args.feature or job.get("features", []))))
    job["process"] = (
        profiles.fingerprint(
            [
                job["printer"],
                [(m["key"], m["digest"]) for m in job["mappings"]],
                gui["settings"],
                gui["targets"],
                gui.get("bed_targets"),
                gui["overrides"],
            ]
        )
        if not job["issues"]
        else None
    )


def completed(history):
    records = {j["id"]: j for j in history if j["state"] in TERMINAL}
    for e in printlog.read():
        if e.get("job_id") or e.get("outcome") not in TERMINAL or not e.get("job"):
            continue
        key = (
            "log-"
            + profiles.fingerprint([e.get(k) for k in ("time", "printer", "job", "plate", "filaments")])[:16]
        )
        if key in records:
            records[key] = None  # indistinguishable legacy entries cannot receive observations
        else:
            records[key] = dict(
                id=key, printer=e.get("printer"), name=e["job"], state=e["outcome"], time=e.get("time")
            )
    return [j for j in records.values() if j]


def latest(events):
    return {
        feature: dict(result=value, note=e["note"], at=e["at"])
        for e in events
        for feature, value in e["checks"].items()
    }


def snapshot_results(events):
    return {k:v["result"] for k,v in latest(events).items()}


def record(job, events):
    seen = latest(events)
    pending = {k: QUESTIONS[k] for k in prompts(job) if seen.get(k, {}).get("result", "unknown") == "unknown"}
    return dict(
        id=job["id"],
        job=job.get("name", "Unnamed job"),
        printer=job["printer"],
        printer_outcome=job["state"],
        case=job.get("case", job.get("name", "Unnamed job").strip().casefold()),
        setup=job.get("setup"),
        completed_at=job.get("finished_at", job.get("time")),
        checks=seen,
        clean=next((e["clean"] for e in reversed(events) if "clean" in e), "unknown"),
        usable=next((e["usable"] for e in reversed(events) if "usable" in e), None),
        used_g=next((e["used_g"] for e in reversed(events) if "used_g" in e), None),
        criteria=job.get("constraints", {}),
        pending=pending,
        slice_bound=bool(job.get("process")),
        revisions=len(events),
    )


def notebook():
    path = Path(printlog.HOME) / "physical-reviews.json"
    return path, json.loads(path.read_text()) if path.exists() else {}


def run(args, history):
    path, book = notebook()
    records = completed(history)
    if args.cmd == "learn":
        out = []
        for job in records:
            if args.printer and args.printer != job["printer"]:
                continue
            row = record(job, book.get(job["id"], []))
            if args.case and row["case"] != args.case.strip().casefold():
                continue
            if args.feature and args.feature not in row["checks"] and args.feature not in row["pending"]:
                continue
            out.append(row)
        return dict(jobs=out, notice="Local owner observations. Unbound history needs a new test.")
    job = next((j for j in records if j["id"] == args.id), None)
    if not job:
        raise ValueError("Expected one finished job. Use learn to find its ID.")
    events = book.setdefault(job["id"], [])
    extra = {k: getattr(args, k) for k in ("usable", "clean", "used_g") if getattr(args, k, None) is not None}
    if "used_g" in extra and (not math.isfinite(extra["used_g"]) or extra["used_g"] < 0):
        raise ValueError("Use measured, nonnegative material consumption in grams")
    if args.check or args.note is not None or extra:
        note = (args.note or "").strip()
        if not (args.check or extra) or not note or len(note) > 1000:
            raise ValueError("Supply owner results and a local --note of 1 to 1000 characters")
        changes = {}
        for pair in args.check:
            key, _, result = pair.partition("=")
            if key not in QUESTIONS or key in changes or result not in RESULTS:
                raise ValueError("Use one FEATURE=pass|mixed|fail|unknown per check")
            if result == "pass" and job["state"] not in ("ok","finished"):
                raise ValueError("A failed or stopped print cannot establish a physical pass")
            changes[key] = result
        prev = latest(events)
        row = record(job, events)
        usable = extra.get("usable",row["usable"])
        count = sum(job.get("items", {}).values())
        if "usable" in extra and (not count or not 0 <= usable <= count):
            raise ValueError("Usable count must match the range on the reviewed plate")
        if extra.get("clean") == "yes":
            combined = dict(snapshot_results(events), **changes)
            if (job["state"] not in ("finished","ok") or not job.get("process") or not count
                or usable != count or not all(combined.get(k) == "pass" for k in set(prompts(job)) | set(combined))):
                raise ValueError("A clean result needs a finished tracked plate, full usable count and all checks passed")
        elif row["clean"] == "yes" and (usable != count or any(v != "pass" for v in changes.values())):
            extra.setdefault("clean", "unknown")
        if any(row[k] != v for k,v in extra.items()) or any(
            (prev.get(k, {}).get("result"), prev.get(k, {}).get("note")) != (v, note)
            for k, v in changes.items()
        ):
            events.append(dict(at=printlog.now(), checks=changes, note=note, **extra))
            printlog.atomic(path, json.dumps(book, indent=2) + "\n")
    return dict(**record(job, events), history=events)


def completion(key, history):
    """Read current physical feedback, even for jobs superseded on this printer."""
    job = next((j for j in history if j["id"] == key and j["state"] in TERMINAL), None)
    if not job:
        raise ValueError("Choose a completed tracked job. Use learn for previous IDs.")
    _, notes = notebook()
    observed = record(job, notes.get(key, []))
    receipt = job.get("approval") or {}
    count = observed["usable"]
    return {
        "id": key,
        "job": job.get("name", "Unnamed job"),
        "printer": job["printer"],
        "outcome": job["state"],
        "finished_at": job.get("finished_at"),
        "items": job.get("items", {}),
        "studio_estimate": job.get("metrics", {}).get("gui"),
        "estimated_grams_by_tool": receipt.get("filament_grams"),
        "estimated_material_cost": receipt.get("cost"),
        "measured_grams": observed["used_g"],
        "physical_yield": "unknown" if count is None else count,
        "physical_review": observed,
        "monitoring": "No local watch record",
    }


def recall(job, history):
    """Count one current observation per distinct job. Never infer fit from completion."""
    _, book = notebook()
    counts = {}
    features = set(prompts(job))
    for prior in completed(history):
        if prior["printer"] != job["printer"]:
            continue
        same_case = prior.get("case", prior.get("name", "").strip().casefold()) == job["case"]
        same = (
            same_case
            and job.get("process")
            and job["process"] == prior.get("process")
            and job["sha"] == prior.get("sha")
            and job.get("setup")
            and job["setup"] == prior.get("setup")
        )
        seen = latest(book.get(prior["id"], []))
        for k in set(prompts(prior)) | set(seen):
            if not same_case and (k not in features or k not in seen or k == "function"):
                continue
            group = counts.setdefault(k, {"repeat": Counter(), "other": Counter(), "prior_issues": []})
            if seen.get(k, {}).get("result") in ("mixed", "fail"):
                group["prior_issues"].append(prior["id"])
            group["repeat" if same else "other"][seen.get(k, {}).get("result", "unknown")] += 1
    for k, g in counts.items():
        exact = g["repeat"]
        if exact["fail"] or exact["mixed"]:
            g["advice"] = "Review physical failures and test the feature before repeating."
        elif exact["pass"] >= 2:
            g["advice"] = "Repeated owner passes. Consider the same setup and verify again."
        elif g["other"]["fail"] or g["other"]["mixed"]:
            g["advice"] = "Earlier issue under different or incomplete conditions. Run a small test."
        else:
            g["advice"] = "Verify on a cooled sample."
        g["question"] = QUESTIONS[k]
    return dict(
        checks=dict(sorted(counts.items())),
        pending_checks=prompts(job),
        notice="Repeat requires identical sliced G-code, setup and mapped process. Advice never authorizes a send.",
    )


def previous_feature_issue(printer, case, history, feature="adhesion"):
    """Only explicit owner outcomes count. A failed job alone has no known cause."""
    _, book = notebook()
    for prior in reversed(history):
        if prior.get("printer") != printer or prior.get("state") not in TERMINAL:
            continue
        if prior.get("case", prior.get("name", "").strip().casefold()) != case:
            continue
        result = latest(book.get(prior["id"], [])).get(feature, {}).get("result")
        if result in ("pass", "mixed", "fail"):
            return prior["id"] if result != "pass" else None
    return None
