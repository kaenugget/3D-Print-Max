#!/usr/bin/env python3
"""Keep timestamped camera checks and a local, independent print timelapse."""

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import camera
import tapo
import observations
import watch_report
import intervention

HOME = Path(camera.HOME).expanduser().resolve()
ROOT = HOME / "watches"
KEEP_FREE = 512 * 1024**2
INSPECTION_TIMEOUT = 20 * 60
FPS = 24


def timestamp():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")


def folder(key):
    if not re.fullmatch("[0-9a-f]{16}", key):
        raise ValueError("Use the watch ID returned by start.")
    path = ROOT / key
    if path.is_symlink():
        raise ValueError("Invalid watch directory.")
    return path


@contextmanager
def locked(path):
    with (path / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def save(path, data):
    tmp = path / ".state.tmp"
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path / "state.json")


def state(path):
    if not (path / "state.json").exists():
        raise ValueError("No recording for this ID.")
    return json.loads((path / "state.json").read_text())


def timer_lock(path):
    """A lock inherited by the child avoids PID reuse and duplicate timers."""
    handle = (path / ".timer").open("a")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def running(path):
    handle = timer_lock(path)
    if handle is None:
        return True
    handle.close()
    return False


def describe(path, data):
    video = path / "timelapse.mp4"
    timer_active = not data["stopped"] and running(path)
    return dict(
        coverage=watch_report.health(data, time.time(), timer_active),
        completion=watch_report.summary(path, data) if data["stopped"] else None,
        id=path.name,
        policy=intervention.effective(HOME,data),
        continue_command=(f"watch continue {path.name} --same-job" if data.get("reason") in
                          ("pause-timeout", "inspection-timeout", "watch-limit") else None),
        directory=str(path),
        timer_running=timer_active,
        movie=str(video) if data.get("encoded") and video.is_file() else None,
        **{k: v for k, v in data.items() if not k.startswith("_")},
    )


def check_job(key):
    jobs = HOME / "jobs.json"
    if not jobs.is_file() or not any(
        j["id"] == key and j["state"] == "active" for j in json.loads(jobs.read_text())
    ):
        raise ValueError("Expected an active Print Max job. Omit --job for an untracked print.")


def preference(choice=None):
    path = HOME / "watch-source"
    if choice:
        HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
        if choice == "reset":
            path.unlink(missing_ok=True)
        else:
            tmp = HOME / (".source-" + secrets.token_hex(8))
            tmp.write_text(choice)
            tmp.replace(path)
    saved = path.read_text().strip() if path.exists() else None
    if saved not in (None, "studio", "tapo"):
        raise ValueError("Reset the camera choice with watch preference reset")
    return dict(source=saved or "studio", saved=bool(saved), offer_tapo=not saved)


def update_mode(choice=None):
    f = HOME / "watch-updates"
    if choice:
        f.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
        tmp = f.with_suffix("." + secrets.token_hex(6))
        tmp.write_text(choice)
        tmp.replace(f)
    value = f.read_text().strip() if f.exists() else "smart"
    if value not in watch_report.MODES:
        raise ValueError("Choose quiet, smart or detailed with watch updates")
    return value


def start(job=None, interval=30, checks_only=False, minutes=None, window=None, crop=None, observe_only=False, binding=None, updates=None):
    path = folder(job or secrets.token_hex(8))
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    with locked(path):
        pauses=[]
        stability_watch = False
        if job:
            check_job(job)
            row=next(j for j in json.loads((HOME/"jobs.json").read_text()) if j["id"]==job)
            observe_only=observe_only or row.get("observe_only",False)
            pauses=row.get("pause_layers",[])
            brief = row.get("brief") or {}
            stability_watch = bool(brief.get("stability") or brief.get("previous_adhesion_issue"))
            updates = updates or row.get("updates")
            if row.get("run"):
                tracked=[row["printer"],row["name"],row["run"]]
                if binding and binding!=tracked:
                    raise ValueError("Run binding differs from send")
                binding=tracked
        if binding and not job and (HOME/"jobs.json").exists() and any(
            j.get("printer")==binding[0] and j.get("state") in ("active","reserved")
            for j in json.loads((HOME/"jobs.json").read_text())):
            raise ValueError("Resolve the tracked job and use its watch ID")
        if (path/"state.json").exists():
            old=state(path)
            if binding and old.get("binding")!=binding:
                raise ValueError("Watch belongs to another run")
            if observe_only:
                old["observe_only"]=True
                save(path,old)
        if running(path):
            previous = state(path)
            if window and previous.get("source") != window:
                raise ValueError("A different recorder is active for this job. Finish that recording first.")
            return describe(path, previous)
        data = (
            state(path)
            if (path / "state.json").exists()
            else dict(started=timestamp(), photos=0, inspections=0, missed=0, last_photo=None)
        )
        if window is None and sys.platform == "darwin":
            pref = preference()
            if pref["saved"] or not camera.discover()[0]:
                window = pref["source"]
        if window in ("studio", "tapo"):
            camera_binding = tapo.bind(crop, studio=window == "studio")
            available = True
            source_name = window
        else:
            camera_binding = None
            config = camera.discover()[0] if window != "manual" else None
            available = config is not None and bool(shutil.which("ffmpeg"))
            source_name = "stream" if available else "manual"
        timed = not checks_only and available
        data.update(
            binding=data.get("binding",binding),
            observe_only=bool(observe_only or data.get("observe_only",False) or intervention.policy(HOME)!=intervention.OPT_IN),
            planned=pauses,
            stability_watch=stability_watch or data.get("stability_watch", False),
            updates=updates or data.get("updates") or update_mode(),
            _sent_overdue=False, due_at=time.time()+60,
            _evidence=[],
            reason=None,
            _tracked=bool(job),
            source=source_name,
            _tapo=camera_binding,
            manual_only=window == "manual",
            _last_digest=None,
            last_check=None,
            clock_status="unverified",
            _overlay=None,
            identical_frames=0,
            health="waiting",
            notice=None,
            interval=interval if timed else None,
            stopped=None,
            encoded=False,
            deadline=time.time() + minutes * 60 if minutes else None,
            heartbeat=time.time(),
            mode="timer" if timed else "checks-only",
        )
        save(path, data)
        if timed:
            launch(path)
        result = describe(path, data)
        if not timed and not checks_only:
            result["notice"] = "No configured stream or ffmpeg. Archive camera-only images at inspections."
        return result


def launch(path):
    # Pass the lease to exactly one independent recorder.
    with timer_lock(path) as lease:
        subprocess.Popen(
            [
                sys.executable,
                "-B",
                str(Path(__file__).resolve()),
                "_timer",
                path.name,
                str(lease.fileno()),
            ],
            pass_fds=(lease.fileno(),),
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def continue_watch(path):
    with locked(path):
        data = state(path)
        if not data["stopped"] or running(path) or data["reason"] not in (
            "pause-timeout", "inspection-timeout", "watch-limit"
        ):
            raise ValueError("Continue only a timed-out recording after its timer has exited")
        if data.get("_tracked"):
            check_job(path.name)
        last = data.get("last_observation", {})
        if last.get("state") in ("finished", "failed", "stopped"):
            raise ValueError("The print has ended")
        now = time.time()
        data.update(stopped=None, reason=None, heartbeat=now, deadline=None, encoded=False,
                    due_at=now+60, _sent_overdue=False, _evidence=[],
                    notice="Check Device now. Only monitoring has restarted.")
        if last.get("paused_at") is not None:
            last["paused_at"] = now
        save(path, data)
        if data["mode"] == "timer":
            launch(path)
        return describe(path, data)


def import_photo(source, tmp):
    """Accept only a single local JPEG or PNG. Do not open URLs or playlists."""
    with open(source, "rb") as f:
        buf = f.read(32 * 1024**2 + 1)
    if len(buf) > 32 * 1024**2 or not buf.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        raise ValueError("Provide one camera-only JPEG or PNG up to 32 MiB.")
    ff = shutil.which("ffmpeg")
    if not ff:
        # Keep original images available even on a machine without an encoder.
        tmp = tmp.with_suffix(".png" if buf.startswith(b"\x89") else ".jpg")
        tmp.write_bytes(buf)
        return tmp
    result = subprocess.run(
        [
            ff,
            "-loglevel",
            "error",
            "-y",
            "-f",
            "image2pipe",
            "-c:v",
            "png" if buf.startswith(b"\x89") else "mjpeg",
            "-i",
            "pipe:0",
            "-frames:v",
            "1",
            "-map_metadata",
            "-1",
            "-q:v",
            "3",
            "-update",
            "1",
            str(tmp),
        ],
        input=buf,
        capture_output=True,
        timeout=20,
    )
    if result.returncode:
        raise ValueError("Could not decode camera image.")
    return tmp


def expired(data):
    now = time.time()
    if data["deadline"] and now >= data["deadline"]:
        return "watch-limit"
    if now - data["heartbeat"] >= INSPECTION_TIMEOUT:
        return "inspection-timeout"


def capture(path, source=None, timed=False):
    """Serialized single capture. A failed capture never becomes an old 'fresh' image."""
    with locked(path):
        data = state(path)
        if data["stopped"] or expired(data) == "watch-limit" or (timed and expired(data)):
            raise ValueError("Watch ended.")
        tmp = path / ".capture.jpg"
        previous = data["last_photo"]
        try:
            tmp.unlink(missing_ok=True)
            if shutil.disk_usage(path).free < KEEP_FREE:
                raise RuntimeError("Less than 512 MiB free. Recording suspended.")
            if source:
                tmp = import_photo(source, tmp)
            elif data.get("manual_only"):
                raise ValueError("Use check --image for a manual watch.")
            elif data.get("_tapo"):
                tmp.write_bytes(tapo.invoke("photo", data["_tapo"], studio=data["source"] == "studio"))
            else:
                cfg, _ = camera.discover()
                ff = shutil.which("ffmpeg")
                if not cfg or not ff:
                    raise RuntimeError("No usable stream or ffmpeg. Supply a camera-only image with --image.")
                camera.capture_frame(ff, cfg, tmp, 10)
            if not tmp.is_file() or not tmp.stat().st_size:
                raise RuntimeError("Camera returned no image.")
            kind = "timer" if timed else "check"
            name = f"{timestamp()}-{kind}-{secrets.token_hex(3)}{tmp.suffix}"
            digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
            tmp.replace(path / name)
            data["identical_frames"] = (
                data.get("identical_frames", 0) + 1 if digest == data.get("_last_digest") else 1
            )
            data["_last_digest"] = digest
            data["health"] = "possibly-frozen" if data["identical_frames"] >= 3 else "image-saved"
            data["failed_captures"] = 0
            if data["health"] != "possibly-frozen":
                data["_sent_capture"] = False
            data.pop("capture_error", None)
            data["photos"] += 1
            data["inspections"] += int(not timed)
            data["last_photo"] = name
            if not timed:
                clock = tapo.read_clock(path / name) if data.get("source") == "tapo" and not source else None
                try:
                    data["clock_status"] = observations.clock_status(
                        clock, observations.photo_time(name), dt.datetime.now(dt.timezone.utc)
                    )
                except ValueError:
                    clock = None
                    data["clock_status"] = "unverified"
                data.update(
                    last_check=name, last_check_health=data["health"], _overlay=clock, _check_digest=digest
                )
        except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            if not timed:
                data.update(last_check=None, clock_status="unverified", _overlay=None)
            data["missed"] += 1
            data["failed_captures"] = data.get("failed_captures", 0) + 1
            data["health"] = "unavailable"
            data["capture_error"] = str(exc) if isinstance(exc, RuntimeError) else "Image capture failed."
            data["last_miss"] = timestamp()
            if isinstance(exc, subprocess.TimeoutExpired):
                raise RuntimeError("Camera image conversion timed out.") from None
            raise
        finally:
            tmp.unlink(missing_ok=True)
            save(path, data)
        return dict(
            id=path.name,
        continue_command=(f"watch continue {path.name} --same-job" if data.get("reason") in
                          ("pause-timeout", "inspection-timeout", "watch-limit") else None),
            photo=str(path / name),
            camera_clock=data.get("clock_status", "unverified") if not timed else None,
            health=data["health"],
            identical_frames=data["identical_frames"],
            previous=str(path / previous) if previous else None,
            missed=data["missed"],
            timer_running=not data["stopped"] and running(path),
        )


def encode(path):
    photos = sorted(
        p
        for p in path.iterdir()
        if re.fullmatch(r"\d{8}T\d{6}\.\d{6}Z-(timer|check)-[0-9a-f]{6}\.(jpg|png)", p.name)
    )
    if len(photos) < 2:
        return "Need at least two photos. Any stills are saved."
    if not shutil.which("ffmpeg"):
        return "Install ffmpeg and run watch finish again."
    # Feed frames in timestamp order. Normalise varying input dimensions before encoding.
    tmp = path / ".movie.mp4"
    try:
        rate = min(FPS, max(1, len(photos) // 2))
        command = [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-xerror",
            "-f",
            "image2pipe",
            "-c:v",
            "mjpeg",
            "-framerate",
            str(rate),
            "-i",
            "pipe:0",
            "-an",
            "-vf",
            "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1",
            "-r",
            str(FPS),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(tmp),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            try:
                with proc.stdin:
                    for photo in photos:
                        if photo.suffix == ".png":
                            # A checks-only session may have started without ffmpeg.
                            src_path = import_photo(photo, path / ".converted.jpg")
                        else:
                            src_path = photo
                        with src_path.open("rb") as src:
                            shutil.copyfileobj(src, proc.stdin)
                if proc.wait(timeout=120) or not tmp.exists() or not tmp.stat().st_size:
                    raise RuntimeError("Encoder failed.")
            except BaseException:
                proc.kill()
                raise
        tmp.replace(path / "timelapse.mp4")
    finally:
        tmp.unlink(missing_ok=True)
        (path / ".converted.jpg").unlink(missing_ok=True)
    return None


def finish(path, reason="finished"):
    with locked(path):
        data = state(path)
        if not data["stopped"]:
            data.update(stopped=timestamp(), reason=reason)
            if reason in watch_report.TIMEOUTS or (reason == "finished" and data.get("last_observation", {}).get("state") not in watch_report.ENDS):
                data["interruptions"] = data.get("interruptions", 0) + 1
                watch_report.alert(path, data, "interrupted")
            save(path, data)
        if not data["encoded"] or not (path / "timelapse.mp4").exists():
            try:
                data["notice"] = encode(path)
            except (RuntimeError, OSError, subprocess.SubprocessError):
                data["notice"] = "Encoding failed. Photos retained. Retry watch finish."
            data["encoded"] = not data["notice"]
            save(path, data)
        return describe(path, data)


def timer(path, inherited):
    with os.fdopen(inherited, "a"):
        due = time.monotonic()
        while True:
            with locked(path):
                data = state(path)
                if not data["stopped"] and not expired(data) and watch_report.watchdog(path, data, time.time()):
                    save(path, data)
            if data["stopped"]:
                break
            reason = expired(data)
            if reason:
                finish(path, reason)
                break
            delay = due - time.monotonic()
            if delay > 0:
                time.sleep(min(delay, 1))
                continue
            try:
                capture(path, timed=True)
            except (RuntimeError, ValueError, OSError):
                pass  # Failed attempts are counted. Never log RTSP URLs or credentials.
            due += data["interval"]
            if due <= time.monotonic():
                due = time.monotonic() + data["interval"]


def main():
    os.umask(0o077)
    if len(sys.argv) == 4 and sys.argv[1] == "_timer":
        timer(folder(sys.argv[2]), int(sys.argv[3]))
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    observations.configure(commands)
    pref = commands.add_parser("preference", help="Show or remember one camera source on this Mac")
    pref.add_argument("choice", nargs="?", choices=("studio", "tapo", "reset"))
    # Source flags affect only a new recording.
    resume = commands.add_parser("continue", help="Restart monitoring after timeout without resuming the printer")
    resume.add_argument("id")
    resume.add_argument("--same-job", required=True, action="store_true")
    start_args = commands.add_parser("start", help="Record while watching. Default interval is 30 seconds.")
    intervention.configure(commands,start_args)
    start_args.add_argument("--updates", choices=watch_report.MODES)
    commands.add_parser("updates", help="Owner photo and chat frequency").add_argument("mode", nargs="?", choices=watch_report.MODES)
    commands.add_parser("report", help="Evidence and coverage, including missed inspections").add_argument("id")
    start_args.add_argument("--job", help="Active printmax job ID. Omit to get a new watch ID.")
    start_args.add_argument("--interval", type=int, default=30, metavar="SECONDS")
    start_args.add_argument("--minutes", type=int, help="Optional recording time limit")
    start_args.add_argument("--checks-only", action="store_true")
    check = commands.add_parser("check", help="Archive a fresh check. Omit ID for a standalone photo.")
    check.add_argument("id", nargs="?")
    check.add_argument("--image", help="Local camera-only JPEG or PNG from Live View")
    commands.add_parser("studio", help="Check Bambu Studio window availability without taking a photo.")
    commands.add_parser("tapo", help="Check Live View window availability and size without saving an image.")
    reselect = commands.add_parser(
        "reselect", help="Select the printer area again for an ongoing app watch."
    )
    reselect.add_argument("id")
    for command in (start_args, check):
        group = command.add_mutually_exclusive_group()
        group.add_argument("--studio", dest="window", action="store_const", const="studio",
                           help="Select the playing Device camera in Bambu Studio on this Mac.")
        group.add_argument("--tapo", dest="window", action="store_const", const="tapo", help="Select the Tapo Live View on this Mac.")
        group.add_argument("--stream", dest="window", action="store_const", const="stream",
                           help="Use the configured camera stream")
        if command is start_args:
            group.add_argument("--manual", dest="window", action="store_const", const="manual",
                               help="Archive only camera images supplied with check --image")
    for command in (start_args, check, reselect):
        command.add_argument(
            "--crop", help="Instead of dragging, use window-relative X,Y,WIDTH,HEIGHT in points."
        )
    commands.add_parser("status").add_argument("id")
    commands.add_parser("finish", help="Stop recording and build or retry the MP4").add_argument("id")
    a = parser.parse_args()
    if getattr(a, "crop", None) and a.action != "reselect" and a.window not in ("studio", "tapo"):
        parser.error("--crop requires --studio or --tapo")
    if a.action=="updates":
        result = dict(updates=update_mode(a.mode))
    elif a.action=="report":
        path = folder(a.id)
        with locked(path):
            data = state(path)
            result = watch_report.summary(path, data)
            movie = path / "timelapse.mp4"
            result["movie"] = str(movie) if data.get("encoded") and movie.is_file() else None
            result["coverage"] = watch_report.health(data, time.time(), running(path))
    elif a.action=="policy":
        result=dict(policy=intervention.policy(HOME,a.choice))
    elif a.action in ("prompt","pause-check"):
        path=folder(a.id)
        with locked(path):
            data=state(path)
            if a.action=="prompt":
                result=intervention.prompt(HOME,data,a.id)
            else:
                result=intervention.decide(HOME,path,data,a,dt.datetime.now(dt.timezone.utc),expired(data))
                save(path,data)
    elif a.action == "preference":
        result = preference(a.choice)
    elif a.action in ("studio", "tapo"):
        result = tapo.invoke("status", studio=a.action == "studio")
    elif a.action == "reselect":
        path = folder(a.id)
        with locked(path):
            data = state(path)
            if not data.get("_tapo") or data["stopped"]:
                raise ValueError("Expected an open app watch.")
            window = data["source"]
        binding = tapo.bind(a.crop, studio=window == "studio")
        with locked(path):
            data = state(path)
            if data["stopped"] or expired(data) or data["source"] != window:
                raise ValueError("Watch ended during selection.")
            data.update(_tapo=binding, _last_digest=None, identical_frames=0)
            save(path, data)
        result = capture(path)
    elif a.action == "continue":
        result = continue_watch(folder(a.id))
    elif a.action == "start":
        if a.interval < 1 or (a.minutes is not None and a.minutes < 1):
            parser.error("Provide positive intervals and time limits.")
        binding=[a.printer,a.device_job,a.run]
        if any(binding) and not all(binding):
            parser.error("Supply printer, device-job and run together")
        result = start(a.job, a.interval, a.checks_only or a.window == "manual", a.minutes, a.window, a.crop,a.observe_only,binding if all(binding) else None, a.updates)
    elif a.action == "check":
        if a.window and (a.id or a.image):
            parser.error("Use --studio or --tapo for a new single check. An existing watch remembers its own source.")
        path = folder(a.id or start(checks_only=True, window="manual" if a.image else a.window, crop=a.crop)["id"])
        try:
            result = capture(path, a.image)
        finally:
            if not a.id:
                finish(path, "single-check")
    elif a.action == "observe":
        path = folder(a.id)
        with locked(path):
            data = state(path)
            if data["stopped"]:
                raise ValueError("Watch already stopped.")
            if a.observe_only:
                data["observe_only"]=True
                save(path,data)
            result = observations.evaluate(a, path, data, dt.datetime.now(dt.timezone.utc))
            result["policy"]=intervention.effective(HOME,data)
            if result["photo_to_show"]:
                result["photo_to_show"] = str(path / result["photo_to_show"])
            with (path / "observations.jsonl").open("a") as log:
                log.write(json.dumps(result) + "\n")
            now = time.time()
            previous = data.get("last_observation", {})
            data.update(last_observation=result, heartbeat=now, _sent_overdue=False,
                        due_at=now + (result["next_check_seconds"] or 60))
            if "camera-limited" in result["events"]:
                watch_report.alert(path, data, "camera")
            elif result["alert"] and (result["sign"] or not previous.get("alert") or previous.get("reason") != result["reason"]):
                watch_report.alert(path, data, "action")
            save(path, data)
        if result["next_check_seconds"] is None:
            result["recording"] = finish(
                path, result["state"] if result["reason"] == "terminal" else result["reason"]
            )
    elif a.action == "status":
        path = folder(a.id)
        with locked(path):
            result = describe(path, state(path))
    else:
        path = folder(a.id)
        result = finish(path)
        # Allow the detached recorder to release its lock before a manual restart.
        deadline = time.monotonic() + 2
        while running(path) and time.monotonic() < deadline:
            time.sleep(0.05)
    print(json.dumps(result, indent=2))
    return 2 if a.action == "finish" and not result["encoded"] and result["photos"] >= 2 else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(f"Watch unavailable. {exc}")
