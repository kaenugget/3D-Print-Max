"""Read-only readiness, material shortlist and private calibration history."""

import csv
import ctypes
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import onboarding
import prepare
import printlog
import workbench
import profiles
import settings

SKILLS = Path(__file__).resolve().parents[2]
HOME = Path(printlog.HOME)


def configure(sub):
    p = sub.add_parser(
        "doctor", help="Check local dependencies and macOS permissions without requesting access"
    )
    p.add_argument(
        "--require",
        choices=("workshop", "slicing", "watch", "movie", "repair", "library"),
        action="append",
        default=[],
    )
    p = sub.add_parser("choose", help="Shortlist material and local spools for a print")
    p.add_argument("goal", nargs="+")
    p.add_argument("--grams", type=float)
    p.add_argument("--colour")
    p.add_argument("--printer")
    p.add_argument("--nozzle", type=float)
    p.add_argument("--feed", choices=("ams", "external"))
    p.add_argument("--orientation", choices=("+X", "-X", "+Y", "-Y", "+Z", "-Z"))
    p.add_argument(
        "--enclosed",
        action="store_true",
        help="Enclosed printer with suitable environment for this material",
    )


def doctor(a):
    uv = shutil.which("uv")
    workshop = SKILLS / "print-edit/scripts/workshop"
    skills = {
        name: (SKILLS / ("print-" + name) / "SKILL.md").is_file()
        for name in ("guide", "edit", "send", "watch", "model", "fit", "recover", "production")
    }
    cmd = (
        [
            uv,
            "run",
            "--offline",
            "--no-project",
            "--python",
            "3.11",
            "--with-requirements",
            str(workshop / "requirements.txt"),
            "python",
        ]
        if uv
        else [sys.executable]
    )
    try:
        result = subprocess.run(
            [*cmd, "-B", str(workshop / "main.py"), "--help"], capture_output=True, timeout=25
        )
        imports = result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        imports = False
    perms = dict(screen_recording=None, accessibility=None)
    if sys.platform == "darwin":
        try:
            lib = ctypes.CDLL(
                "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
            )
            for key, name in [
                ("screen_recording", "CGPreflightScreenCaptureAccess"),
                ("accessibility", "AXIsProcessTrusted"),
            ]:
                fn = getattr(lib, name)
                fn.restype = ctypes.c_bool
                perms[key] = fn()
        except (OSError, AttributeError):
            pass

    def executable(p):
        return bool(p and os.path.isfile(p) and os.access(p, os.X_OK))

    studio = executable(prepare.STUDIO)
    blender = executable(
        os.getenv("BLENDER_BIN")
        or shutil.which("blender")
        or "/Applications/Blender.app/Contents/MacOS/Blender"
    )
    factory = profiles.Catalog().system
    root = HOME
    while not root.exists() and root.parent != root:
        root = root.parent
    checks = {
        "python": sys.version_info >= (3, 11),
        "skills": all(skills.values()),
        "owner_storage": root.is_dir() and os.access(root, os.W_OK | os.X_OK),
        "workshop": imports,
        "library": (workbench.EX / "fit/fit.stl").is_file(),
        "repair": blender,
        "slicing": studio and all((factory / d).is_dir() for d in ("machine", "filament", "process")),
        "watch": sys.platform == "darwin" and all(perms.values()) and bool(shutil.which("swift")),
        "movie": all(shutil.which(n) for n in ("ffmpeg", "ffprobe")),
    }
    tips = dict(
        python="Use Python 3.11 or later.",
        skills="Install all eight sibling skill folders.",
        owner_storage="Choose a writable PRINTMAX_HOME.",
        workshop="Install uv and run printmax orient --help once online to cache dependencies.",
        library="Install the current release with its kits or run from the full ZIP.",
        slicing="Check BAMBU_STUDIO_BIN and the BBL factory profiles.",
        watch="Check Swift, Screen Recording and Accessibility for the actual capture host on macOS.",
        movie="Install ffmpeg and ffprobe.",
        repair="Install Blender or set BLENDER_BIN.",
    )
    return dict(
        platform=sys.platform,
        python=sys.version.split()[0],
        checks=checks,
        permissions=perms,
        skills=skills,
        next_steps={k: tips[k] for k, v in checks.items() if not v},
        holds=[
            k for k in dict.fromkeys(["python", "skills", "owner_storage", *a.require]) if not checks[k]
        ],
        scope="Local availability only. Host permissions can differ from the agent's. No printer, camera, sign-in or actual print tested.",
    )


def read(path):
    return json.loads(path.read_text()) if path.exists() else {}


def choose(a):
    from plan import cautions_for

    for x in (a.grams, a.nozzle):
        if x is not None and not (math.isfinite(x) and x > 0):
            raise ValueError("Use positive finite amounts")
    goal = " ".join(a.goal).lower()

    def has(pattern):
        return bool(re.search(r"\b(?:" + pattern + r")\b", goal))

    cautions = cautions_for(goal)
    flex = has("rubber|soft|grippy|flexible|flex|gasket|bumper|elastic|non[- ]slip")
    sun = has("outdoors?|outside|sunlight|uv|garden|weather")
    hot = has("hot|heat|car|dashboard|boiling|high temperature")
    strong = has("hinge|bracket|snap|clip|functional|tool|waterproof|damp|wet|impact")
    if cautions or hot or (flex and sun):
        kinds = []
        cautions.append("Check exact service conditions and product data before choosing a material.")
    elif flex:
        kinds = ["TPU"]
    elif sun:
        kinds = ["ASA"]
    elif strong:
        kinds = ["PETG"]
    elif has(
        "artwork|display|coasters?|gift|decoration|figurines?|prototype|ornament|logo|bookmarks?|miniatures?|signs?|model|pla"
    ):
        kinds = ["PLA", "PETG"]
    else:
        kinds = []
        cautions.append("Specify the part's function, environment and stiffness before choosing a spool.")
    if sun and not a.enclosed:
        cautions.append("Check enclosure and material requirements for outdoor use.")
    with (settings.GUIDE / "data/materials.csv").open(encoding="utf-8") as f:
        rows = {r["material"]: r for r in csv.DictReader(f)}
    options = [rows["TPU 95A" if k == "TPU" else k] for k in kinds]
    inventory = read(HOME / "shop.json").get("spools", {})
    passports = read(onboarding.FILE)
    candidates = []
    for name in sorted(set(inventory) | set(passports)):
        stock = inventory.get(name, {})
        passport = passports.get(name, {})
        setup = passport.get("setup", {})
        material = setup.get("material", stock.get("material", "")).lower()
        family = material.split("-")[0].upper()
        if family not in kinds:
            continue
        if material not in (*settings.FILAMENTS.keys(), "asa"):
            continue
        warnings = []
        colour = profiles.colour(setup.get("colour", stock.get("colour", "")))
        if stock and (
            profiles.colour(stock["colour"]) != colour
            or stock["material"].lower() not in (material, family.lower())
        ):
            warnings.append("spool-record-conflict")
        if a.colour and profiles.colour(a.colour) != colour:
            warnings.append("colour-mismatch")
        if a.grams and stock.get("remaining_g", 0) < a.grams:
            warnings.append("stock-short-or-unknown")
        if a.feed == "ams" and family == "TPU" and material != "tpu-ams":
            warnings.append("check-flexible-feed")
        if family == "ASA" and (not a.enclosed or setup.get("model") in ("A1", "A1 mini")):
            warnings.append("enclosure-required")
        if stock and not setup:
            warnings.append("no-spool-passport")
        if a.nozzle and setup.get("nozzle") != a.nozzle:
            warnings.append("check-nozzle")
        if a.printer and setup.get("printer") != a.printer:
            warnings.append("check-printer")
        if setup and a.feed and (setup["slot"].lower() == "external") != (a.feed == "external"):
            warnings.append("feed-changed")
        history = []
        draft = {}
        if setup:
            try:
                live = onboarding.resolve(setup)
                same = live["context_id"] == passport["context_id"]
                if not same:
                    warnings.append("calibration-context-changed")
                report = onboarding.plan(passport, live)
                warnings.extend(report["holds"])
                oriented = []
                matches_machine = not any(
                    k in warnings
                    for k in ("check-nozzle", "check-printer", "feed-changed", "spool-record-conflict")
                )
                for row in passport["history"]:
                    match = (
                        same
                        and matches_machine
                        and row["context_id"] == live["context_id"]
                        and row.get("orientation") == a.orientation
                    )
                    if match:
                        oriented.append(row)
                    history.append(
                        dict(
                            test=row["test"],
                            result=row["result"],
                            value=row["value"],
                            orientation=row.get("orientation"),
                            at=row["at"],
                            same_context=match,
                        )
                    )
                if same and not warnings:
                    # A later failed or superseding trial must still invalidate older successes.
                    latest = {
                        r["test"]: r for r in passport["history"] if r["context_id"] == live["context_id"]
                    }
                    applicable = {
                        onboarding.NATIVE[k][0]
                        for k, row in latest.items()
                        if k in onboarding.NATIVE and row in oriented
                    }
                    draft = {k: v for k, v in report["owner_reported_settings"].items() if k in applicable}
                if any(r["result"] != "pass" for r in oriented):
                    warnings.append("review-prior-failures")
            except (ValueError, KeyError, OSError):
                warnings.append("unverified-preset")
        candidates.append(
            dict(
                spool=name,
                material=material,
                colour=colour,
                remaining_g=stock.get("remaining_g"),
                review=warnings,
                history=history,
                previous_settings=draft,
                rank=kinds.index(family),
            )
        )
    candidates.sort(key=lambda r: (bool(r["review"]), r["rank"], -(r["remaining_g"] or 0)))
    return dict(
        materials=options,
        spools=candidates,
        holds=cautions,
        scope="Material families for a trial. Check actual grade, feed path and label. Past settings are observations only. No stock, preset or print changes.",
    )
