"""Local decision receipts for an operator with Device access. No printer I/O."""

import datetime as dt
import hashlib
import json
import secrets

SIGNS = ("spaghetti", "detachment", "nozzle-blob")
OPT_IN = "pause-confirmed"
DEFAULT = "observe-only"


def policy(home, choice=None):
    # Each owner has a private Print Max home. New profiles have no permission.
    path = home / "watch-policy"
    if choice:
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = home / (".policy-" + secrets.token_hex(8))
        tmp.write_text(choice)
        tmp.replace(path)
    return OPT_IN if path.is_file() and path.read_text() == OPT_IN else DEFAULT


def configure(commands, start):
    commands.add_parser("policy").add_argument(
        "choice", nargs="?", choices=(DEFAULT, OPT_IN)
    )
    start.add_argument("--observe-only", action="store_true")
    for flag in ("printer", "device-job", "run"):
        start.add_argument("--" + flag)
    commands.add_parser("prompt").add_argument("id")
    p = commands.add_parser(
        "pause-check",
        help="Consume one Pause opportunity after a fresh Device check. No printer I/O.",
    )
    p.add_argument("id")
    for flag in ("printer", "device-job", "run", "device-state"):
        p.add_argument("--" + flag, required=True)
    p.add_argument("--layer", type=int, required=True)
    p.add_argument("--plate-relative", action="store_true")
    p.add_argument("--control-visible", action="store_true")


def effective(home, data):
    return DEFAULT if data.get("observe_only", True) else policy(home)


def prompt(home, data, key):
    mode = effective(home, data)
    return dict(
        policy=mode, updates=data.get("updates","smart"),
        prompt=f"""Use print-watch with the existing watch {key}. Run watch status {key} and re-read watch policy each check. Mode at handoff {mode}. Honour observe-only and revocation. Verify Device identity and compare fresh camera frames relative to the moving bed. Record watch observe with verified --printer, --device-job and --run. Read the bound fields locally, never infer a match from stored values alone. Through layer 15 and until stable check every minute. On stability_watch follow the shorter cadence even after adhesion looks stable. Check corners and sway against fixed plate features. Record --concern corner-lift, sway or shift for alert and fresh comparison only. Never pause for a concern alone. Recheck suspected spaghetti, detachment or nozzle blob within 5 seconds. Alert immediately. Only after an eligible pause-check receipt and unchanged live Device may you press Pause once. Verify Paused and alert. Conflicting Resume and Printing indicators mean unknown. Keep checking without clicking again. Never retry, resume, cancel or dismiss a dialog. Respect planned pauses. Alert on missing or overdue coverage, three obscured checks or a pause. Recheck 5 seconds after observed resume. Follow notify and photo_to_show for chat cadence, never suppress an alert or send the whole camera archive. Keep monitoring when blocked or observe-only. For a new printer warning alert first, then follow print-send warning guidance for current official help without delaying monitoring. Follow next_check_seconds. Finished alone leaves physical yield unknown.""",
    )


def clock_delta(frame):
    text = frame["clock"]
    capture = dt.datetime.fromtimestamp(frame["time"]).astimezone()
    if len(text) == 8:
        overlay = dt.datetime.combine(
            capture.date(), dt.time.fromisoformat(text), capture.tzinfo
        )
        return ((overlay - capture).total_seconds() + 43200) % 86400 - 43200
    return (dt.datetime.fromisoformat(text).astimezone() - capture).total_seconds()


def decide(home, path, data, a, now, expired):
    def blocked(reason):
        return dict(
            eligible=False, reason=reason, alert=True, keep_watching=not data["stopped"]
        )

    if data["stopped"] or expired or effective(home, data) != OPT_IN:
        return blocked("inactive-or-observe-only")
    identity = [a.printer, a.device_job, a.run]
    if identity != data.get("binding") or not all(x.strip() for x in identity):
        return blocked("verify-printer-job-run")
    # A fresh untracked watch cannot bypass a tracked run's override.
    jobs_path = home / "jobs.json"
    if not data.get("_tracked") and jobs_path.exists():
        if any(
            j.get("printer") == a.printer and j.get("state") in ("reserved", "active")
            for j in json.loads(jobs_path.read_text())
        ):
            return blocked("use-tracked-watch")
    if data.get("_tracked"):
        jobs = json.loads((home / "jobs.json").read_text())
        active = [
            j for j in jobs if j["printer"] == a.printer and j["state"] == "active"
        ]
        if (
            len(active) != 1
            or active[0]["id"] != path.name
            or active[0]["name"] != a.device_job
            or active[0].get("observe_only")
            or (active[0].get("run") and active[0]["run"] != a.run)
        ):
            return blocked("tracked-job-mismatch")
    row = data.get("last_observation", {})
    if (
        not a.control_visible
        or not a.plate_relative
        or a.device_state != "printing"
        or row.get("state") != "printing"
        or row.get("layer") != a.layer
        or a.layer < 1
        or a.layer in row.get("pause_layers", [])
        or data.get("pause_attempt")
    ):
        return blocked("check-device-planned-pause-or-prior-attempt")
    frames = data.get("_evidence", [])
    if (
        len(frames) != 2
        or frames[-1]["photo"] != data.get("last_check")
        or data.get("health") == "possibly-frozen"
    ):
        return blocked("need-two-fresh-checks")
    first, last = frames
    if (
        not 2 <= last["time"] - first["time"] <= 15
        or not 0 <= now.timestamp() - last["time"] <= 10
        or first["digest"] == last["digest"]
        or first["sign"] != last["sign"]
        or first["layer"] > last["layer"]
        or any(
            first["layer"] <= pause <= last["layer"]
            for pause in row.get("pause_layers", [])
        )
        or first.get("live_motion") != last.get("live_motion")
    ):
        return blocked("stale-or-inconsistent-evidence")
    if not first.get("live_motion") and (
        any(abs(clock_delta(frame)) > 5 for frame in frames)
        or abs(clock_delta(first) - clock_delta(last)) > 1.5
    ):
        return blocked("overlay-not-advancing-with-capture")
    for frame in frames:
        photo = path / frame["photo"]
        if (
            photo.is_symlink()
            or not photo.is_file()
            or hashlib.sha256(photo.read_bytes()).hexdigest() != frame["digest"]
        ):
            return blocked("photo-changed")
    # Exclusive across watch restarts and concurrent checks, even for an untracked run.
    receipt = home / (
        "pause-" + hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    )
    try:
        with receipt.open("x") as f:
            f.write(path.name)
    except FileExistsError:
        return blocked("already-claimed")
    data["pause_attempt"] = dict(at=now.isoformat(), sign=last["sign"], verified=False)
    return dict(
        eligible=True,
        action="If live identity, printing and Pause are still unchanged, press once now. Verify Paused and alert. Conflicting Resume and Printing indicators mean unknown. Keep checking without clicking again. Never retry.",
        alert=True,
        keep_watching=True,
    )
