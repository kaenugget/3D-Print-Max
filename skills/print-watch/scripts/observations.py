"""Interpret one explicitly observed Device reading. No printer commands or image inference."""

import datetime as dt
from pathlib import Path
import hashlib
import intervention
import watch_report


def configure(commands):
    p = commands.add_parser(
        "observe", help="Record Device evidence and calculate the next inspection"
    )
    p.add_argument("id")
    p.add_argument(
        "--state",
        required=True,
        choices=[
            "preparing",
            "printing",
            "paused",
            "warning",
            "unknown",
            "finished",
            "failed",
            "stopped",
        ],
    )
    p.add_argument(
        "--source", choices=["device", "dialog", "unavailable"], default="device"
    )
    p.add_argument(
        "--swap", help="Confirmed native unload prompt, e.g. External glow to AMS black"
    )
    for flag in ("printer", "device-job", "run"):
        p.add_argument("--" + flag)
    signs = p.add_mutually_exclusive_group()
    signs.add_argument("--sign", choices=intervention.SIGNS)
    signs.add_argument("--concern", choices=("corner-lift", "sway", "shift"),
                       help="Alert and inspect again. Never qualifies for Pause.")
    p.add_argument(
        "--live-motion",
        action="store_true",
        help="Studio only, directly verified continuous motion in live playback",
    )
    p.add_argument(
        "--stable",
        action="store_true",
        help="Adhesion seen stable relative to plate on fresh frames",
    )
    p.add_argument("--observe-only", action="store_true")
    p.add_argument("--layer", type=int)
    p.add_argument("--total", type=int)
    p.add_argument("--remaining", type=int, help="Estimated seconds remaining")
    p.add_argument(
        "--pause-layer",
        action="append",
        type=int,
        help="Known programmed pause. Repeat for multiple layers.",
    )
    p.add_argument(
        "--photo", type=Path, help="Latest inspection photo from watch check"
    )
    p.add_argument(
        "--clock", help="Camera overlay in local HH:MM:SS or ISO date and time"
    )
    p.add_argument(
        "--visibility", choices=["clear", "obstructed", "unknown"], default="unknown"
    )


def clock_status(clock, captured, now):
    if not clock:
        return "unverified"
    if not 0 <= (now - captured).total_seconds() <= 180:
        return "old-photo"
    local = captured.astimezone()
    if len(clock) == 8:
        stamp = dt.datetime.strptime(clock, "%H:%M:%S").time()
        when = dt.datetime.combine(local.date(), stamp, local.tzinfo)
        delta = abs((when - local).total_seconds())
        delta = min(delta, 86400 - delta)
    else:
        if "T" not in clock and " " not in clock:
            raise ValueError("Include the time shown on the overlay")
        when = dt.datetime.fromisoformat(clock).astimezone()
        delta = abs((when - local).total_seconds())
    return "consistent" if delta <= 90 else "clock-mismatch"


def photo_time(name):
    return dt.datetime.strptime(name.split("-")[0], "%Y%m%dT%H%M%S.%fZ").replace(
        tzinfo=dt.timezone.utc
    )


def evaluate(a, path, data, now):
    previous = data.get("last_observation", {})
    pauses = sorted(
        set(a.pause_layer or [])
        | set(previous.get("pause_layers", []))
        | set(data.get("planned", []))
    )
    total = a.total if a.total is not None else previous.get("total")
    layer = a.layer
    if (
        total is not None
        and total < 1
        or layer is not None
        and (layer < 0 or total and layer > total)
        or a.remaining is not None
        and a.remaining < 0
        or any(x < 1 or total and x > total for x in pauses)
    ):
        raise ValueError("Check layer counts, pause schedule and remaining seconds")
    if previous.get("total") and total != previous["total"]:
        raise ValueError("Layer total changed. Verify the same job before continuing.")
    if a.source == "unavailable" and a.state != "unknown":
        raise ValueError(
            "Missing Device evidence. Use unknown until the status is confirmed."
        )
    if a.photo is None and (a.clock or a.visibility != "unknown"):
        raise ValueError("Link the inspection photo with --photo")
    clock = "unverified"
    if a.photo:
        name = data.get("last_check")
        if (
            not name
            or a.photo.is_symlink()
            or not a.photo.is_file()
            or a.photo.resolve() != (path / name).resolve()
        ):
            raise ValueError("Use the latest watch check photo for this watch")
        if hashlib.sha256(a.photo.read_bytes()).hexdigest() != data["_check_digest"]:
            raise ValueError("Photo changed since capture. Take a fresh check.")
        captured = photo_time(name)
        clock = clock_status(a.clock or data.get("_overlay"), captured, now)
        if "possibly-frozen" in (data.get("last_check_health"), data.get("health")):
            clock = "possibly-frozen"
    if a.live_motion:
        if (
            data.get("source") != "studio"
            or not a.photo
            or clock != "unverified"
            or not 0 <= (now - captured).total_seconds() <= 10
        ):
            raise ValueError("Use live motion only for a fresh clockless Studio check")
        clock = "live-motion-attested"
    view = "limited" if a.visibility == "obstructed" else "unverified"
    if a.visibility == "clear" and clock in ("consistent", "live-motion-attested"):
        view = "visible"
    if a.swap is not None and (a.state != "paused" or not a.swap.strip()):
        raise ValueError("Record a visible filament swap only while paused")
    pending = (
        previous.get("pending_action")
        if a.state in ("warning", "unknown", "paused")
        else None
    )
    if a.swap:
        pending = dict(kind="native-swap", instruction=a.swap.strip(), layer=layer)
    paused_at = previous.get("paused_at") if pending else None
    if a.state in ("finished", "failed", "stopped"):
        reason, seconds = "terminal", None
    elif a.state == "paused":
        if a.swap or (
            pending and pending["layer"] == layer and previous.get("state") == "paused"
        ):
            paused_at = paused_at or now.timestamp()
            left = 3600 - int(now.timestamp() - paused_at)
            reason, seconds = (
                ("native-swap", min(180, left)) if left > 0 else ("pause-timeout", None)
            )
        elif pending:
            reason, seconds = "inspect-dialog", 60
        elif layer in pauses:
            paused_at = (
                previous.get("paused_at") if previous.get("layer") == layer else None
            )
            paused_at = paused_at or now.timestamp()
            left = 3600 - int(now.timestamp() - paused_at)
            reason, seconds = (
                ("planned-pause", min(180, left))
                if left > 0
                else ("pause-timeout", None)
            )
        else:
            reason, seconds = "unexpected-pause", 60
    elif a.state in ("warning", "unknown"):
        reason, seconds = "inspect-dialog", 60
    elif layer is not None and any(0 <= x - layer <= 5 for x in pauses):
        reason, seconds = "approaching-pause", 60
    elif a.state == "preparing" or layer is None or layer <= 15:
        reason, seconds = "startup", 60
    else:
        reason, seconds = "printing", 600
    if a.state == "printing":
        if layer is not None and total and total > layer and a.remaining is not None:
            # A fast print can pass many layers between ordinary inspections.
            if any(
                0 < x - layer and (x - layer) * a.remaining / (total - layer) <= 600
                for x in pauses
            ):
                reason, seconds = "approaching-pause", 60
        if layer is not None and total and layer >= total - 2 and seconds > 60:
            reason, seconds = "last-layers", 60
        if a.remaining is not None and a.remaining < seconds:
            reason, seconds = "near-finish", max(15, a.remaining)
    if a.observe_only:
        data["observe_only"] = True
    # Keep a pause latched through obscured dialogs. Re-establish adhesion after motion.
    resuming = a.state == "printing" and (previous.get("resume_pending") or previous.get("state") == "paused")
    resume_pending = a.state == "paused" or bool(previous.get("resume_pending") and a.state in ("unknown", "warning", "preparing"))
    concern = getattr(a, "concern", None)
    if concern and (a.state != "printing" or a.stable):
        raise ValueError("Report concerns during printing without --stable")
    stable = bool(
        (a.stable or (not resuming and previous.get("adhesion") == "observed-stable"))
        and view == "visible"
        and not a.sign and not concern
    )
    fresh = bool(
        a.photo and view == "visible" and 0 <= (now - captured).total_seconds() <= 10
    )
    if a.stable and not fresh:
        raise ValueError("Stable adhesion needs a fresh, clear camera check")
    if a.state == "printing" and not stable and seconds > 60:
        reason, seconds = "adhesion-unverified", 60
    if data.get("stability_watch") and a.state == "printing":
        # Layer fraction approximates progress, not height for adaptive slices.
        limit = 60 if not total or not layer or layer * 4 >= total * 3 else 120 if layer * 2 >= total else 300
        if seconds > limit:
            reason, seconds = "stability-watch", limit
    if concern:
        reason, seconds = "check-plate-relative", 5
    if resuming:
        reason, seconds = "post-resume", 5
    if a.sign and a.state == "printing":
        reason, seconds = "failure-recheck", 5
    identity = [a.printer, a.device_job, a.run]
    matched = bool(data.get("binding") and identity == data["binding"])
    if (
        a.sign
        and matched
        and fresh
        and a.state == "printing"
        and a.source == "device"
        and layer
        and layer not in pauses
    ):
        frame = dict(
            photo=name,
            time=captured.timestamp(),
            digest=data["_check_digest"],
            sign=a.sign,
            layer=layer,
            clock=a.clock or data.get("_overlay"),
            live_motion=a.live_motion,
        )
        data["_evidence"] = (data.get("_evidence", []) + [frame])[-2:]
    else:
        data["_evidence"] = []
    attempt = data.get("pause_attempt")
    if attempt and not attempt["verified"]:
        if (
            matched
            and a.state == "paused"
            and a.source == "device"
            and layer
            and layer not in pauses
        ):
            attempt["verified"] = True
            reason, seconds = "paused-after-attempt", 60
        elif a.state in ("printing", "warning", "unknown"):
            reason, seconds = "pause-unverified", 5
    row = dict(
        resume_pending=resume_pending,
        identity_matched=matched,
        sign=a.sign,
        concern=concern,
        physical_yield="unknown",
        at=now.isoformat(),
        state=a.state,
        source=a.source,
        layer=layer,
        total=total,
        pause_layers=pauses,
        paused_at=paused_at,
        pending_action=pending,
        duplicate_pause_possible=bool(pending and pending["layer"] in pauses),
        remaining=a.remaining,
        reason=reason,
        next_check_seconds=seconds,
        photo=a.photo.name if a.photo else None,
        camera_clock=clock,
        view=view,
        adhesion="observed-stable" if stable else "unassessed",
        physical_fit="unassessed",
        alert=bool(a.sign or concern)
        or reason
        in (
            "paused-after-attempt",
            "pause-unverified",
            "native-swap",
            "unexpected-pause",
            "inspect-dialog",
            "pause-timeout",
        )
        or a.state == "failed",
    )
    return watch_report.annotate(data, previous, row, now)
