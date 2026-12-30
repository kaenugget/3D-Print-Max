"""Compare actual skill code across local clients and a pinned or published build."""
from pathlib import Path
from typing import TypedDict
import hashlib
import json
import os
import re

import skill_install as installs
import skill_update

PIN = installs.SKILLS / "print-send/CHECKS.sha256"


class FleetStatus(TypedDict):
    version: str
    running: str | None
    reference: str | None
    source: str
    copies: dict[str, str | None]
    matches: bool


def digest(root: Path) -> str | None:
    rows = {}
    for name in installs.NAMES:
        folder = (root / name).resolve()
        if not (folder / "SKILL.md").is_file():
            return None
        for p in installs.files(folder):
            if p == folder / installs.RECEIPT or "kits" in p.relative_to(folder).parts:
                continue
            if p.name == "VERSION" or p.suffix in {
                ".py", ".md", ".swift", ".csv", ".txt", ".html", ".json", ".yaml"
            }:
                content = p.read_bytes().replace(b"\r\n", b"\n")
                rows[name + "/" + p.relative_to(folder).as_posix()] = hashlib.sha256(content).hexdigest()
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def check(online: bool = False, expected: str | None = None) -> FleetStatus:
    actual = digest(installs.SKILLS)
    pin = PIN.read_text().strip() if PIN.exists() else None
    reference = expected or pin
    source = "explicit" if expected else "bundled"
    if online or os.environ.get("PRINTMAX_CHECK_MAIN") == "1":
        url = f"https://raw.githubusercontent.com/{skill_update.REPO}/main/skills/print-send/CHECKS.sha256"
        reference = skill_update.fetch(url, 128).decode("ascii").strip()
        source = "github-main"
    if not re.fullmatch("[a-f0-9]{64}", reference or ""):
        raise ValueError("Missing or invalid checks fingerprint. Refresh the complete skill set.")
    copies = {}
    for path, clients in installs.targets(list(installs.CLIENTS)).items():
        if os.path.lexists(path / "print-send"):
            copies[",".join(clients)] = digest(path)
    return dict(version=installs.VERSION, running=actual, reference=reference, source=source,
                copies=copies, matches=actual == pin == reference and
                (not expected or actual == expected) and all(v == actual for v in copies.values()))


def sync(expected: str, dry_run: bool) -> None:
    """Upgrade all receipt-managed clients from one verified source checkout."""
    state = check(expected=expected)
    if state["running"] != expected or state["reference"] != expected or PIN.read_text().strip() != expected:
        raise ValueError("Use the matching trusted checkout before syncing.")
    folders = {path: clients for path, clients in installs.targets(list(installs.CLIENTS)).items()
               if installs.managed(path)}
    if not folders:
        raise ValueError("No managed copies. Use install or update linked folders at their source.")
    installs.apply(folders, update=True, dry_run=dry_run)
    if not dry_run and not check(expected=expected)["matches"]:
        raise ValueError("Managed copies updated. Refresh any remaining linked or unmanaged copies.")
