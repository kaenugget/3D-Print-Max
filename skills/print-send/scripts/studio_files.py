"""Read-only discovery of the most recent Studio plate for a known process."""

import math
import re
import subprocess
import time
from pathlib import Path

import slices


def configure(sub):
    p = sub.add_parser("discover", help="Find the newest temporary Studio G-code for a known process")
    p.add_argument("--pid", type=int, required=True)
    p.add_argument("--root", type=Path, help="Studio bamboo_model directory")
    p.add_argument("--since", type=float, help="Earliest acceptable modification time, Unix seconds")
    p.add_argument("--job", help="Check against this preflight's G-code digest")


def discover(a, history):
    if a.pid <= 0 or (a.since is not None and (not math.isfinite(a.since) or a.since < 0)):
        raise ValueError("Invalid PID or start time")
    job = next((j for j in history if j["id"] == a.job), None)
    if a.job is not None and not job:
        raise ValueError("Unknown job")
    root = a.root
    if root is None:
        result = subprocess.run(["getconf", "DARWIN_USER_TEMP_DIR"], text=True, capture_output=True)
        if result.returncode or not result.stdout.strip():
            raise ValueError("Supply --root pointing at bamboo_model")
        root = Path(result.stdout.strip()) / "bamboo_model"
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Expected a local Studio folder")

    def candidates():
        found = []
        for f in root.glob(f"*/*#{a.pid}#*/Metadata/.{a.pid}.*.gcode"):
            if not re.fullmatch(rf"\.{a.pid}\.[0-9]+\.gcode", f.name):
                continue
            if any(d.is_symlink() for d in [f, *list(f.parents)[:3]]) or not f.is_file():
                continue
            st = f.stat()
            if a.since is None or st.st_mtime >= a.since:
                found.append((st.st_mtime_ns, f, st.st_size, st.st_ino))
        if not found:
            raise ValueError("No matching Studio G-code. Check PID and slice time.")
        found.sort(reverse=True)
        if len(found) > 1 and found[0][0] == found[1][0]:
            raise ValueError("Ambiguous newest slices. Export the intended GUI plate.")
        return found[0]

    before = candidates()
    time.sleep(0.25)
    if before != candidates() or not before[2]:
        raise ValueError("Studio is still writing. Retry after slicing.")
    doc = slices.inspect(before[1])
    if before != candidates():
        raise ValueError("Studio slice changed during inspection")
    match = doc["sha256"] == job["sha"] if job else None
    return dict(
        file=str(before[1]),
        modified=before[0] / 1e9,
        gui=doc,
        job_matches=match,
        notice="Confirm the job and plate in Studio. A newest file alone cannot identify a send.",
    )
