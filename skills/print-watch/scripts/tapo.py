"""Capture the selected macOS camera view only. No camera login or network requests."""

import json
from pathlib import Path
import subprocess
import sys

SWIFT = Path("/usr/bin/swift")
HELPER = Path(__file__).with_suffix(".swift")


def invoke(action, argument=None, *, studio=False):
    if sys.platform != "darwin" or not SWIFT.is_file():
        raise RuntimeError("Camera window capture requires macOS 14+ and Swift.")
    cmd = [SWIFT, HELPER, *(["--studio"] if studio else []), action]
    if argument is not None:
        cmd.append(json.dumps(argument, separators=(",", ":")))
    try:
        result = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=90 if action == "bind" and argument is None else 15,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("Camera window selection or capture timed out.") from None
    if result.returncode:
        lines = result.stderr.decode("utf-8", "replace").splitlines()
        message = next((s.removeprefix("PrintMax: ") for s in lines if s.startswith("PrintMax: ")), None)
        raise RuntimeError(message or "Check macOS Screen Recording access and Swift command line tools.")
    if action == "photo":
        if not result.stdout.startswith(b"\xff\xd8") or not result.stdout.endswith(b"\xff\xd9"):
            raise RuntimeError("No complete camera frame returned.")
        return result.stdout
    return json.loads(result.stdout)


def bind(crop, *, studio=False):
    values = None
    if crop is not None:
        values = [int(v) for v in crop.split(",")]
        if len(values) != 4 or min(values) < 0:
            raise ValueError("Use X,Y,WIDTH,HEIGHT in window points.")
    return invoke("bind", values, studio=studio)


def read_clock(photo):
    """Best effort. Discard all recognized text except one clock value."""
    try:
        result = subprocess.run(
            [SWIFT, HELPER.with_name("clock.swift"), photo],
            capture_output=True,
            text=True,
            timeout=12,
        )
        if result.returncode == 0:
            return result.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None
