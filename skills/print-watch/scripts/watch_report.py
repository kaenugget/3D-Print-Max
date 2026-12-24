"""Private, evidence-based watch reports. No image inference or printer access."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

MODES = ("quiet", "smart", "detailed")
ENDS = ("finished", "failed", "stopped")
TIMEOUTS = ("watch-limit", "inspection-timeout", "pause-timeout")
NOTICES = {
    "overdue": "A print inspection is overdue. Check the printer now.",
    "interrupted": "Print monitoring ended. Check the printer and restart monitoring if required.",
    "camera": "Camera coverage is limited. Check the print directly.",
    "action": "Check the print now. An observation requires attention.",
    "capture": "Repeated camera failures. Check the feed and printer.",
}


def desktop(kind):
    """Fixed messages only. A successful OS call cannot establish that anyone saw it."""
    if os.environ.get("PRINTMAX_NO_DESKTOP") == "1":
        return "disabled"
    if sys.platform == "darwin" and shutil.which("osascript"):
        cmd = [
            "osascript",
            "-e",
            f'display notification "{NOTICES[kind]}" with title "3D Print Max"',
        ]
    elif shutil.which("notify-send"):
        cmd = ["notify-send", "3D Print Max", NOTICES[kind]]
    else:
        return "unavailable"
    try:
        result = subprocess.run(cmd, timeout=3, capture_output=True, check=False)
        return "requested" if result.returncode == 0 else "failed"
    except (OSError, subprocess.TimeoutExpired):
        return "failed"


def alert(path, data, kind):
    item = {
        "at": time.time(),
        "reason": kind,
        "message": NOTICES[kind],
        "desktop": desktop(kind) if data.get("mode") == "timer" else "agent-only",
    }
    data["last_alert"] = item
    with (path / "alerts.jsonl").open("a") as out:
        out.write(json.dumps(item) + "\n")


def health(data, now, running):
    due = data.get("due_at", data["heartbeat"] + 60)
    stopped = bool(data.get("stopped"))
    late = max(0, int(now - due)) if not stopped else 0
    lost = data["mode"] == "timer" and not running and not stopped
    return {
        "next_due": None if stopped else due,
        "overdue_seconds": late,
        "overdue": late > 0,
        "recorder_missing": lost,
        "alert": lost
        or late > 0
        or (stopped and data.get("last_observation", {}).get("state") not in ENDS)
        or data.get("health") == "possibly-frozen"
        or data.get("reason") in TIMEOUTS
        or data.get("last_observation", {}).get("alert", False)
        or data.get("failed_captures", 0) >= 3,
        "automatic_watchdog": data["mode"] == "timer" and running,
    }


def watchdog(path, data, now):
    # A timer capture, including a successful one, never counts as an observation.
    health_now = health(data, now, True)
    changed = False
    # Give the agent a brief delivery margin before raising a desktop alarm.
    if health_now["overdue_seconds"] >= 5 and not data.get("_sent_overdue"):
        alert(path, data, "overdue")
        data["_sent_overdue"] = True
        changed = True
    if (
        data.get("failed_captures", 0) >= 3 or data.get("health") == "possibly-frozen"
    ) and not data.get("_sent_capture"):
        alert(path, data, "capture")
        data["_sent_capture"] = True
        changed = True
    return changed


def annotate(data, previous, row, now):
    """Notification frequency is independent of the required inspection schedule."""
    state = row["state"]
    layer, total = row["layer"], row["total"]
    old_state = previous.get("state")
    visible = row["view"] == "visible"
    unseen = 0 if visible or state in ENDS else previous.get("unseen", 0) + 1
    events = []
    if state in ENDS:
        events.append("end")
    if state == "paused" and (old_state != state or layer != previous.get("layer")):
        events.append("pause")
    if row["reason"] == "post-resume":
        events.append("resumed")
    if visible and not data.get("first_visible"):
        data["first_visible"] = row["at"]
        events.append("first-visible")
    if (
        row["adhesion"] == "observed-stable"
        and previous.get("adhesion") != row["adhesion"]
    ):
        events.append("adhesion-observed")
    if state == "printing" and layer and total:
        for level in (25, 50, 75, 95):
            if layer * 100 >= total * level and level > data.get("milestone", 0):
                data["milestone"] = level
        if data.get("milestone", 0) > previous.get("milestone", 0):
            events.append("milestone")
    if unseen == 3:
        events.append("camera-limited")
    if previous.get("unseen", 0) >= 3 and visible:
        events.append("visibility-restored")
    if data.get("due_at") and now.timestamp() > data["due_at"]:
        row["late_seconds"] = round(now.timestamp() - data["due_at"], 1)
    if row["reason"] == "planned-pause":
        row["alert"] = True
    if unseen >= 3:
        row["alert"] = True
    mode = data.get("updates", "smart")
    important = row["alert"] or state in ENDS or "resumed" in events
    notify = important or mode == "detailed" or (mode == "smart" and bool(events))
    row.update(
        unseen=unseen,
        events=events,
        milestone=data.get("milestone", 0),
        updates=mode,
        notify=notify,
        photo_to_show=row["photo"] if notify else None,
        frame_sha256=data.get("_check_digest") if row["photo"] else None,
    )
    return row


def summary(path, data):
    """Separate archived captures from recorded inspections and physical yield."""
    log = path / "observations.jsonl"
    rows = (
        [json.loads(line) for line in log.read_text().splitlines()]
        if log.exists()
        else []
    )
    seen = [r for r in rows if r["view"] == "visible"]
    concerns = [r for r in rows if r.get("sign")]
    last = rows[-1] if rows else {}
    selected = []
    photos = [x for x in rows if x.get("photo")]
    for r in (
        seen[:1]
        + concerns[:1]
        + [x for x in photos if x["state"] == "paused"][:1]
        + [x for x in photos if x["reason"] == "post-resume"][:1]
        + seen[-1:]
        + photos[-1:]
    ):
        name = r.get("photo")
        if not name or not re.fullmatch(
            r"\d{8}T\d{6}\.\d{6}Z-check-[0-9a-f]{6}\.(jpg|png)", name
        ):
            continue
        f = path / name
        if any(p["file"] == str(f) for p in selected):
            continue
        valid = (
            f.is_file()
            and not f.is_symlink()
            and hashlib.sha256(f.read_bytes()).hexdigest() == r.get("frame_sha256")
        )
        selected.append(
            {
                "file": str(f) if valid else None,
                "frame_verified": valid,
                "at": r["at"],
                "layer": r["layer"],
                "view": r["view"],
                "sign": r.get("sign"),
            }
        )
    selected.sort(key=lambda s: s["at"])
    return {
        "device": last.get("state", "unknown"),
        "last_observation": last.get("at"),
        "stop_reason": data.get("reason"),
        "physical_yield": "unknown",
        "recorded_frames": data["photos"],
        "missed_captures": data["missed"],
        "observations": len(rows),
        "visible": len(seen),
        "limited_or_unverified": len(rows) - len(seen),
        "last_visible_layer": seen[-1].get("layer") if seen else None,
        "archive_only_frames": max(
            0, data["photos"] - len({x["photo"] for x in photos})
        ),
        "overdue_checks": sum(bool(r.get("late_seconds")) for r in rows),
        "coverage_interruptions": data.get("interruptions", 0),
        "last_visible": {k: seen[-1][k] for k in ("layer", "at")} if seen else None,
        "suspected_failures": [
            {"layer": r["layer"], "sign": r["sign"], "at": r["at"]} for r in concerns
        ],
        "selected_frames": selected,
        "pending_action": last.get("pending_action"),
        "next_step": "Confirm usable quantity and feature checks after cooling."
        if last.get("state") in ENDS
        else "Verify Device. The printer may still be running.",
    }
