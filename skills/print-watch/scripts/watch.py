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
    return dict(
        id=path.name,
        directory=str(path),
        timer_running=not data["stopped"] and running(path),
        movie=str(video) if data.get("encoded") and video.is_file() else None,
        **{k: v for k, v in data.items() if not k.startswith("_")},
    )


def check_job(key):
    jobs = HOME / "jobs.json"
    if not jobs.is_file() or not any(
        j["id"] == key and j["state"] == "active" for j in json.loads(jobs.read_text())
    ):
        raise ValueError("Expected an active Print Max job. Omit --job for an untracked print.")


def start(job=None, interval=30, checks_only=False, minutes=None, use_tapo=False, crop=None):
    path = folder(job or secrets.token_hex(8))
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    with locked(path):
        if job:
            check_job(job)
        if running(path):
            previous = state(path)
            if use_tapo and not previous.get("_tapo"):
                raise ValueError("A different recorder is active for this job. Finish that recording first.")
            return describe(path, previous)
        data = (
            state(path)
            if (path / "state.json").exists()
            else dict(started=timestamp(), photos=0, inspections=0, missed=0, last_photo=None)
        )
        if use_tapo:
            binding = tapo.bind(crop)
            available = True
            source_name = "tapo"
        else:
            binding = None
            config, _ = camera.discover()
            available = config is not None and bool(shutil.which("ffmpeg"))
            source_name = "stream" if available else "manual"
        timed = not checks_only and available
        data.update(
            reason=None,
            source=source_name,
            _tapo=binding,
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
        result = describe(path, data)
        if not timed and not checks_only:
            result["notice"] = "No configured stream or ffmpeg. Archive camera-only images at inspections."
        return result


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
        if not timed:
            data["heartbeat"] = time.time()
        tmp = path / ".capture.jpg"
        previous = data["last_photo"]
        try:
            tmp.unlink(missing_ok=True)
            if shutil.disk_usage(path).free < KEEP_FREE:
                raise RuntimeError("Less than 512 MiB free. Recording suspended.")
            if source:
                tmp = import_photo(source, tmp)
            elif data.get("_tapo"):
                tmp.write_bytes(tapo.invoke("photo", data["_tapo"]))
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
            data.pop("capture_error", None)
            data["photos"] += 1
            data["inspections"] += int(not timed)
            data["last_photo"] = name
            if not timed:
                clock = tapo.read_clock(path / name) if data.get("_tapo") and not source else None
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
    start_args = commands.add_parser("start", help="Record while watching. Default interval is 30 seconds.")
    start_args.add_argument("--job", help="Active printmax job ID. Omit to get a new watch ID.")
    start_args.add_argument("--interval", type=int, default=30, metavar="SECONDS")
    start_args.add_argument("--minutes", type=int, help="Optional recording time limit")
    start_args.add_argument("--checks-only", action="store_true")
    check = commands.add_parser("check", help="Archive a fresh check. Omit ID for a standalone photo.")
    check.add_argument("id", nargs="?")
    check.add_argument("--image", help="Local camera-only JPEG or PNG from Live View")
    commands.add_parser("tapo", help="Check Live View window availability and size without saving an image.")
    reselect = commands.add_parser(
        "reselect", help="Select the printer area again for an ongoing Tapo watch."
    )
    reselect.add_argument("id")
    for command in (start_args, check):
        command.add_argument("--tapo", action="store_true", help="Select the Tapo Live View on this Mac.")
    for command in (start_args, check, reselect):
        command.add_argument(
            "--crop", help="Instead of dragging, use window-relative X,Y,WIDTH,HEIGHT in points."
        )
    commands.add_parser("status").add_argument("id")
    commands.add_parser("finish", help="Stop recording and build or retry the MP4").add_argument("id")
    a = parser.parse_args()
    if getattr(a, "crop", None) and a.action != "reselect" and not a.tapo:
        parser.error("--crop requires --tapo")
    if a.action == "tapo":
        result = tapo.invoke("status")
    elif a.action == "reselect":
        path = folder(a.id)
        with locked(path):
            data = state(path)
            if not data.get("_tapo") or data["stopped"]:
                raise ValueError("Expected an open Tapo watch.")
        binding = tapo.bind(a.crop)
        with locked(path):
            data = state(path)
            if data["stopped"] or expired(data):
                raise ValueError("Watch ended during selection.")
            data.update(_tapo=binding, _last_digest=None, identical_frames=0)
            save(path, data)
        result = capture(path)
    elif a.action == "start":
        if a.interval < 1 or (a.minutes is not None and a.minutes < 1):
            parser.error("Provide positive intervals and time limits.")
        result = start(a.job, a.interval, a.checks_only, a.minutes, a.tapo, a.crop)
    elif a.action == "check":
        if a.tapo and (a.id or a.image):
            parser.error("Use --tapo for a new single check. An existing watch remembers its own source.")
        path = folder(a.id or start(checks_only=True, use_tapo=a.tapo, crop=a.crop)["id"])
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
            result = observations.evaluate(a, path, data, dt.datetime.now(dt.timezone.utc))
            with (path / "observations.jsonl").open("a") as log:
                log.write(json.dumps(result) + "\n")
            data.update(last_observation=result, heartbeat=time.time())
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
