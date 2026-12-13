#!/usr/bin/env python3
"""camera.py: save one frame from a network camera that watches the printer.

For a camera that is not the printer's own: a Tapo, or anything else that speaks RTSP.
Needs ffmpeg. The camera password is typed once into `setup`, kept in a file only the
user can read, and never printed.
"""
import argparse, getpass, json, os, shutil, subprocess, sys, time
from urllib.parse import quote, urlsplit

HOME = os.environ.get("PRINTMAX_HOME") or os.environ.get("PRINTPROOF_HOME") or os.path.expanduser("~/.3d-print-max")
CONFIG = os.path.join(HOME, "camera.json")
FRAMES = os.path.join(HOME, "frames")
KEEP = 30  # frames kept, so a check can be compared with the one before it


def discover():
    source = "environment"
    url = os.environ.get("PRINTMAX_CAMERA_URL") or os.environ.get("PRINTPROOF_CAMERA_URL")
    if url:
        c = {"url": url}
    else:
        source = "camera.json"
        try:
            with open(CONFIG) as f:
                c = json.load(f)
        except FileNotFoundError:
            return None, "missing"
        except (OSError, ValueError):
            return None, "unreadable or invalid JSON"
    try:
        if "url" in c:
            parsed = urlsplit(c["url"])
            if parsed.scheme in ("rtsp","rtsps") and parsed.hostname and parsed.port != 0:
                return c, source
        elif (all(isinstance(c[k], str) and c[k] for k in ("host","user","password"))
              and c.get("stream",1) in (1,2) and 0 < int(c.get("port",554)) < 65536):
            return c, source
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return None, "invalid camera fields"


def stream_url(c, stream):
    if "url" in c:
        return c["url"]
    return "rtsp://{}:{}@{}:{}/stream{}".format(
        quote(c["user"], safe=""), quote(c["password"], safe=""), c["host"], c.get("port", 554), stream or c.get("stream", 1))


def cmd_status(args):
    c, source = discover()
    available = bool(shutil.which("ffmpeg"))
    print("Room camera configuration", source, "| ffmpeg", "found" if available else "missing")
    if not c:
        print("No usable RTSP stream. With Tapo Live View on macOS, try printmax watch tapo or printmax watch start --tapo. For RTSP, run camera.py setup locally.")
        if os.path.isfile(os.path.expanduser("~/.printproof/camera.json")):
            print("Legacy camera file detected. Check PRINTPROOF_HOME before configuring again.")
    try:
        with open(os.path.join(HOME,"printlog.jsonl")) as f:
            if any(any(t in line.lower() for t in ("tapo","room camera","live view")) for line in f):
                print("Camera mentioned in print history. App Live View can work without an RTSP configuration.")
    except (OSError, UnicodeError):
        pass
    if os.path.exists("/Applications/Tapo.app"):
        print("Tapo app found. Try Live View.")
    print("Fallbacks include the camera app and Bambu Studio Device camera. Verify a fresh image.")
    return 0 if c and available else 1


def cmd_setup(args):
    if not sys.stdin.isatty():
        sys.exit("setup asks for the camera password, so a person has to run it in a terminal. "
                 "An assistant must not run it or ask for the password in chat.")
    print("Tapo: first create a Camera Account in the Tapo app\n"
          "  (open the camera > settings > Advanced Settings > Camera Account).\n"
          "  Use letters and digits only; some players fail on other characters.\n")
    name = input("Name for this camera [printer camera]: ").strip() or "printer camera"
    if input("Is it a Tapo camera? [Y/n]: ").strip().lower() in ("", "y", "yes"):
        c = {"name": name, "host": input("Camera IP address (Tapo app > camera > settings > Device Info): ").strip(),
             "user": input("Camera account username: ").strip(),
             "password": getpass.getpass("Camera account password (hidden): "), "stream": 1}
    else:
        c = {"name": name, "url": getpass.getpass("Full RTSP address, e.g. rtsp://user:pass@192.168.1.20:554/path (hidden): ").strip()}
    os.makedirs(HOME, mode=0o700, exist_ok=True)
    with os.fdopen(os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(c, f)
    os.chmod(CONFIG, 0o600)
    print(f"saved {CONFIG} (readable only by you). Taking a test frame...")
    return cmd_snapshot(argparse.Namespace(out=None, stream=None, timeout=25, count=1, gap=3))


def grab(ffmpeg, c, url, out, timeout):
    """Save one frame to `out`, or exit with a message that holds no secrets."""
    cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error"]
    if url.startswith(("rtsp://", "rtsps://")):
        cmd += ["-rtsp_transport", "tcp"]
    cmd += ["-i", url, "-frames:v", "1", "-update", "1", "-q:v", "3", "-y", out]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"the camera did not answer within {timeout} s. Is it switched on, and is this computer on the same network?")
    if p.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) == 0:
        if os.path.exists(out):
            os.remove(out)

        hint = ""
        if any(w in p.stderr for w in ("401", "Unauthorized", "authorization failed")):
            hint = ("\nThe camera refused the sign-in. Check the Camera Account in the camera's app, "
                    "try `snapshot --stream 2`, and make sure Privacy Mode is off. On newer Tapo firmware, "
                    "Third-Party Compatibility may also need switching on (Tapo app > Me > Tapo Lab).")
        raise RuntimeError("Could not get a camera frame." + hint)


def capture_frame(ffmpeg, c, out, timeout, stream=None, allow_fallback=True):
    """Use the same credential handling and stream fallback for stills and recordings."""
    selected = stream or c.get("stream", 1)
    try:
        grab(ffmpeg, c, stream_url(c, selected), str(out), timeout)
    except RuntimeError as err:
        if "url" in c or not allow_fallback or selected == 2 or "sign-in" in str(err):
            raise
        selected = 2
        grab(ffmpeg, c, stream_url(c, selected), str(out), timeout)
    return selected


def cmd_snapshot(args):
    c, _ = discover()
    if not c:
        return cmd_status(args)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        sys.exit("ffmpeg is not installed. Install it with: brew install ffmpeg")
    if args.out and args.count > 1:
        sys.exit("--out saves a single frame; leave it off when using --count")
    selected = args.stream or c.get("stream", 1)

    def capture(out):
        nonlocal selected
        try:
            actual = capture_frame(ffmpeg, c, out, args.timeout, selected, allow_fallback=not args.stream)
        except RuntimeError as err:
            sys.exit(str(err) + " Try app Live View or Studio Device.")
        if actual != selected:
            print("Using fallback stream 2")
        selected = actual

    os.makedirs(FRAMES, mode=0o700, exist_ok=True)
    earlier = sorted(f for f in os.listdir(FRAMES) if f.endswith(".jpg"))
    if args.out:
        capture(args.out)
        print(f"saved {args.out}")
        return 0
    for i in range(args.count):
        if i:
            time.sleep(args.gap)
        name = time.strftime("%Y%m%d-%H%M%S") + (f"-{i + 1}" if args.count > 1 else "") + ".jpg"
        capture(os.path.join(FRAMES, name))
        print(f"saved {os.path.join(FRAMES, name)}")
    if earlier:
        print(f"previous {os.path.join(FRAMES, earlier[-1])}")
    kept = sorted(f for f in os.listdir(FRAMES) if f.endswith(".jpg"))
    for old in kept[:max(0, len(kept) - KEEP)]:
        os.remove(os.path.join(FRAMES, old))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="say whether a camera is set up (never shows the password)").set_defaults(fn=cmd_status)
    sub.add_parser("setup", help="add or replace the camera; run by the user in a terminal").set_defaults(fn=cmd_setup)
    s = sub.add_parser("snapshot", help="save one frame and print its path")
    s.add_argument("--out", help="where to save (default: a dated file under ~/.3d-print-max/frames)")
    s.add_argument("--stream", type=int, choices=(1, 2), help="Tapo only: 1 is full quality, 2 is low quality")
    s.add_argument("--count", type=int, default=1, help="frames to take; use 5 when the print head may be hiding the part")
    s.add_argument("--gap", type=int, default=3, help="seconds between frames when --count is above 1")
    s.add_argument("--timeout", type=int, default=25, help="seconds to wait for the camera")
    s.set_defaults(fn=cmd_snapshot)
    args = ap.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
