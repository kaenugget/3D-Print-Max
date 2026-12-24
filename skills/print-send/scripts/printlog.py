#!/usr/bin/env python3
"""printlog.py: remember what was printed, and say which start-of-print calibrations a job needs.

Standard library only. The log is one JSON object per line in ~/.3d-print-max/printlog.jsonl.
"""
import argparse, json, os, sys, time
import tempfile
from contextlib import contextmanager

HOME = os.environ.get("PRINTMAX_HOME") or os.environ.get("PRINTPROOF_HOME") or os.path.expanduser("~/.3d-print-max")
LOG = os.path.join(HOME, "printlog.jsonl")
BED_TEMP_STEP = 15  # degrees C. A bed levelled this far from the job's temperature is treated as not levelled.
EVENTS = {"nozzle": "nozzle change", "moved": "printer move", "maintenance": "maintenance"}


def read():
    try:
        with open(LOG) as f:
            return [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return []


@contextmanager
def locked():
    os.makedirs(HOME, mode=0o700, exist_ok=True)
    with open(os.path.join(HOME, ".lock"), "a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        # Closing the handle releases the file lock on either platform.
        yield


def atomic(path, text):
    fd, tmp = tempfile.mkstemp(dir=HOME)
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def write(entries):
    atomic(LOG, ''.join(json.dumps(e) + "\n" for e in entries))


def now():
    return time.strftime("%Y-%m-%d %H:%M")


def count(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def advise(entries, printer, filaments, plate, bed_temp, plate_moved, new_spool):
    """Return [(option, 'ON' or 'OFF is reasonable', reason)]. ON whenever there is no evidence for skipping."""
    mine = [e for e in entries if e.get("printer") == printer]
    last_event = max((i for i, e in enumerate(mine) if "event" in e), default=-1)
    last_nozzle = max((i for i, e in enumerate(mine) if e.get("event") == "nozzle"), default=-1)
    prints = [e for e in mine if "job" in e]

    # A first layer that is known to have been right: the bed was levelled for it, or the print came out clean.
    since = [e for e in mine[last_event + 1:] if "job" in e]
    good = [e for e in since if e.get("leveling") in ("on", "auto") or e.get("outcome") == "ok"]
    if prints and prints[-1].get("outcome") == "unmatched":
        level = ("ON", "the last print used a different or unknown nozzle or setup")
    elif not good:
        if last_event >= 0:
            ev = mine[last_event]
            level = ("ON", f'no levelled or clean print on record since the {EVENTS[ev["event"]]} on {ev["time"]}')
        else:
            level = ("ON", "no levelled or clean print on record for this printer")
    elif plate_moved == "yes":
        level = ("ON", "the plate has been taken off or re-seated since the last print")
    elif plate_moved == "unknown":
        level = ("ON", "not known whether the plate has been taken off since the last print (ask the user)")
    elif good[-1].get("plate") != plate:
        level = ("ON", f'the last good first layer on record was on "{good[-1].get("plate")}", this job uses "{plate}"')
    elif abs(good[-1].get("bed_temp", bed_temp) - bed_temp) >= BED_TEMP_STEP:
        level = ("ON", f'the last good first layer on record was with the bed at {good[-1]["bed_temp"]} C, this job runs at {bed_temp} C')
    elif prints[-1].get("outcome") == "failed":
        level = ("ON", f'the last print ("{prints[-1]["job"]}") failed')
    else:
        ref = good[-1]
        how = "levelled" if ref.get("leveling") in ("on", "auto") else "printed cleanly without leveling"
        after = len(since) - 1 - since.index(ref)
        level = ("OFF is reasonable", f'{how} on {ref["time"]} on this plate at {ref.get("bed_temp", "?")} C, '
                                      f"{count(after, 'print')} since, plate not moved")

    reasons_on, reasons_off = [], []
    for fil in filaments:
        used = [e for e in mine[last_nozzle + 1:] if "job" in e and fil in e.get("filaments", [])]
        clean = [e for e in used if e.get("outcome") == "ok"]
        if new_spool:
            reasons_on.append(f'"{fil}" is on a new spool')
        elif used and used[-1].get("outcome") == "unmatched":
            reasons_on.append(f'last use of "{fil}" had a different or unknown setup')
        elif not clean:
            reasons_on.append(f'no clean print of "{fil}" on record' + (" since the nozzle change" if last_nozzle >= 0 else ""))
        elif used[-1].get("outcome") == "failed":
            reasons_on.append(f'the last print with "{fil}" failed')
        else:
            reasons_off.append(f'"{fil}" printed cleanly {count(len(clean), "time")}, last on {clean[-1]["time"]}')
    flow = ("ON", "; ".join(reasons_on)) if reasons_on else ("OFF is reasonable", "; ".join(reasons_off))
    if len(filaments) > 1:
        flow = (flow[0], flow[1] + ". Only the first filament is measured at the start of a print, so this matters less on a multi-filament job")
    return [("bed leveling", *level), ("flow dynamics calibration", *flow)]


def for_advice(nozzle=None, setup=None):
    """Overlay owner verdicts without rewriting the Device history."""
    path = os.path.join(HOME, "physical-reviews.json")
    book = {}
    if os.path.isfile(path):
        with open(path) as f:
            book = json.load(f)
    entries = read()
    for row in entries:
        events = book.get(row.get("job_id"), [])
        if row.get("outcome") not in ("ok","finished"):
            continue
        verdict = next((e["clean"] for e in reversed(events) if "clean" in e), None)
        checks = {k:v for event in events for k,v in event["checks"].items()}
        if verdict == "no" or any(v in ("fail","mixed") for v in checks.values()):
            row["outcome"] = "failed"
        elif verdict == "yes":
            row["outcome"] = "ok"
        elif verdict == "unknown":
            row["outcome"] = "finished"
        if ((nozzle is not None and row.get("nozzle") != nozzle)
                or (setup and row.get("setup") != setup)):
            row["outcome"] = "unmatched"
            row["leveling"] = "unknown"
    return entries


def cmd_advise(args):
    for option, verdict, reason in advise(for_advice(args.nozzle, args.setup), args.printer, args.filament, args.plate, args.bed_temp, args.plate_moved, args.new_spool):
        print(f"{option + ':':27}{verdict} - {reason}")
    print("If the send dialog offers Auto for an option, choose Auto instead. What the user says overrides this advice.")
    return 0


def cmd_record(args):
    entries = read()
    entries.append({"time": now(), "printer": args.printer, "job": args.job, "filaments": args.filament, "plate": args.plate,
                    "bed_temp": args.bed_temp, "leveling": args.leveling, "flow_cal": args.flow_cal,
                    "outcome": args.outcome, "note": args.note or ""})
    write(entries)
    print(f'recorded "{args.job}" on {args.printer} ({args.outcome})')
    return 0


def cmd_finish(args):
    entries = read()
    for e in reversed(entries):
        if e.get("printer") == args.printer and "job" in e:
            if e.get("job_id"):
                sys.exit(f"Use printmax finish {e['job_id']} {args.outcome} to close the matching send receipt")
            e["outcome"] = args.outcome
            if args.note:
                e["note"] = (e.get("note", "") + " " + args.note).strip()
            write(entries)
            print(f'"{e["job"]}" on {args.printer} marked {args.outcome}')
            return 0
    sys.exit(f"no print on record for {args.printer}")


def cmd_event(args):
    entries = read()
    entries.append({"time": now(), "printer": args.printer, "event": args.what, "note": args.note or ""})
    write(entries)
    print(f"recorded {EVENTS[args.what]} on {args.printer}")
    return 0


def cmd_history(args):
    entries = [e for e in read() if not args.printer or e.get("printer") == args.printer][-args.last:]
    if not entries:
        print("nothing on record yet")
    for e in entries:
        if "event" in e:
            print(f'{e["time"]}  {e["printer"]}  -- {EVENTS[e["event"]]} {e.get("note", "")}'.rstrip())
        else:
            print(f'{e["time"]}  {e["printer"]}  {e["outcome"]:8}"{e["job"]}"  {", ".join(e["filaments"])}  '
                  f'{e["plate"]} {e["bed_temp"]} C  leveling {e["leveling"]}, flow cal {e["flow_cal"]}  {e.get("note", "")}'.rstrip())
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def job_args(s):
        s.add_argument("--printer", required=True, help="the printer's name as Bambu Studio shows it")
        s.add_argument("--filament", action="append", required=True, help="filament preset name; repeat for each filament in the job")
        s.add_argument("--plate", required=True, help='plate type, e.g. "Textured PEI Plate"')
        s.add_argument("--bed-temp", type=int, required=True, help="bed temperature for the job, degrees C")

    s = sub.add_parser("advise", help="say whether bed leveling and flow dynamics calibration are needed for this job")
    job_args(s)
    s.add_argument("--plate-moved", choices=("yes", "no", "unknown"), default="unknown",
                   help="has the plate been taken off or re-seated since the last print? Ask the user; do not guess")
    s.add_argument("--nozzle", type=float)
    s.add_argument("--setup")
    s.add_argument("--new-spool", action="store_true", help="the filament is a spool that has not been printed before")
    s.set_defaults(fn=cmd_advise)

    s = sub.add_parser("record", help="add a print to the log when it is sent")
    job_args(s)
    s.add_argument("--job", required=True)
    s.add_argument("--leveling", choices=("on", "off", "auto"), required=True)
    s.add_argument("--flow-cal", choices=("on", "off", "auto", "none"), required=True, help="none: the printer has no such option")
    s.add_argument("--outcome", choices=("sent", "ok", "finished", "failed", "stopped"), default="sent")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_record)

    s = sub.add_parser("finish", help="set how the printer's most recent print ended")
    s.add_argument("--printer", required=True)
    s.add_argument("--outcome", choices=("ok", "finished", "failed", "stopped"), required=True)
    s.add_argument("--note")
    s.set_defaults(fn=cmd_finish)

    s = sub.add_parser("event", help="record something that makes old calibration stale")
    s.add_argument("--printer", required=True)
    s.add_argument("--what", choices=sorted(EVENTS), required=True)
    s.add_argument("--note")
    s.set_defaults(fn=cmd_event)

    s = sub.add_parser("history", help="show recent prints and events")
    s.add_argument("--printer")
    s.add_argument("--last", type=int, default=15)
    s.set_defaults(fn=cmd_history)

    args = ap.parse_args()
    with locked():
        sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
