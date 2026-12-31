"""Verified, on-demand updates for installer-managed skill sets only."""

import hashlib
import io
import json
import re
import stat
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import skill_install as installer

REPO = "kaenugget/3D-Print-Max"
LIMIT = 32 * 1024 * 1024
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?")


def configure(sub):
    p = sub.add_parser("update", help="Check GitHub and update managed skills, their tools and kits")
    p.add_argument("clients", nargs="*", help="Default to every installer-managed folder")
    p.add_argument("--check", action="store_true", help="Report available versions without installing")
    p.add_argument("--stable", action="store_true", help="Exclude beta releases")
    p.add_argument("--wheel", type=Path, help="Use a local release wheel with --sha256")
    p.add_argument("--sha256", help="Trusted SHA-256 for --wheel")


def key(version):
    match = VERSION.fullmatch(version)
    if not match:
        raise ValueError("Unsupported version " + version)
    major, minor, patch, beta = match.groups()
    return (int(major), int(minor), int(patch), beta is None, int(beta or 0))


def fetch(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "3D-Print-Max-updater"})
    with urllib.request.urlopen(req, timeout=30) as response:
        if not response.url.startswith("https://"):
            raise ValueError("Update requires HTTPS")
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Release exceeds download limit")
    return data


def latest(stable):
    releases = json.loads(fetch(f"https://api.github.com/repos/{REPO}/releases?per_page=100", 4 << 20))
    choices = []
    for item in releases:
        tag = item["tag_name"]
        if item["draft"] or not tag.startswith("v") or not VERSION.fullmatch(tag[1:]):
            continue
        version = tag[1:]
        if stable and (item["prerelease"] or "-beta" in version):
            continue
        name = "three_d_print_max-" + version.replace("-beta.", "b") + "-py3-none-any.whl"
        for asset in item["assets"]:
            if asset["name"] == name and asset["state"] == "uploaded":
                url = f"https://github.com/{REPO}/releases/download/{tag}/{name}"
                choices.append((version, url, asset.get("digest")))
    if not choices:
        raise ValueError("No matching published release wheel")
    version, url, digest = max(choices, key=lambda v: key(v[0]))
    if not digest or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("Missing GitHub release digest")
    return version, url, digest[7:]


def unpack(payload, digest, directory):
    if len(payload) > LIMIT or hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError("Wheel size or SHA-256 mismatch")
    prefix = "printmax_cli/skills/"
    seen = set()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        entries = archive.infolist()
        if len(entries) > 2500 or sum(m.file_size for m in entries) > LIMIT * 3:
            raise ValueError("Unexpected release size")
        for info in entries:
            # zipfile normalizes backslashes on Windows and truncates at NUL.
            if info.orig_filename != info.filename or "\\" in info.orig_filename:
                raise ValueError("Invalid skill archive path")
            if not info.filename.startswith(prefix) or info.is_dir():
                continue
            name = info.filename[len(prefix) :]
            parts = name.split("/")
            if (
                parts[0] not in installer.NAMES
                or name.casefold() in seen
                or stat.S_ISLNK(info.external_attr >> 16)
                or any(
                    part in ("", ".", "..", installer.RECEIPT)
                    or part.endswith((" ", "."))
                    or not re.fullmatch(r"[\w. -]+", part)
                    or re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", part.split(".")[0].upper())
                    for part in parts
                )
            ):
                raise ValueError("Invalid skill archive path")
            seen.add(name.casefold())
            dst = directory.joinpath(*parts)
            dst.parent.mkdir(exist_ok=True, parents=True)
            with dst.open("xb") as f:
                f.write(archive.read(info))
    for name in installer.NAMES:
        if not (directory / name / "SKILL.md").is_file():
            raise ValueError("Incomplete release")
    if not (directory / "print-guide/kits/fit/fit.stl").is_file():
        raise ValueError("Missing calibration kit")
    version = (directory / "print-send/VERSION").read_text(encoding="utf-8").strip()
    key(version)
    return version


def run(a):
    if bool(a.wheel) != bool(a.sha256) or "auto" in a.clients:
        raise ValueError("Use --wheel with --sha256 together. Omit clients for all managed copies.")
    paths = installer.targets(a.clients or list(installer.CLIENTS))
    installed = {}
    for path in paths:
        if not installer.managed(path):
            if a.clients:
                raise ValueError(f"No installer-managed skills at {path}")
            continue
        for name in installer.NAMES:
            if name in ("print-max", "print-strength", "print-assembly", "print-inventory") and not (path / name).exists():
                continue  # Earlier releases may lack optional additions.
            installer.verify(path / name)
        marker = path / "print-send/VERSION"
        current = marker.read_text(encoding="utf-8").strip() if marker.is_file() else "0.6.0-beta.1"
        key(current)
        installed[path] = current
    if not installed:
        raise ValueError(
            "No managed installation. Run install first. Use the plugin manager for linked copies."
        )
    with tempfile.TemporaryDirectory() as temp:
        source = Path(temp) / "skills"
        if a.wheel:
            with a.wheel.open("rb") as f:
                version = unpack(f.read(LIMIT + 1), a.sha256.lower(), source)
            if a.stable and "-beta" in version:
                raise ValueError("Expected a stable wheel")
        else:
            version, url, digest = latest(a.stable)
        changes = {}
        for path, current in installed.items():
            newer = key(version) > key(current)
            print(f"{path}  {current}  " + (f"available {version}" if newer else "up to date"))
            if newer:
                changes[path] = paths[path]
        if a.check or not changes:
            return
        if not a.wheel and unpack(fetch(url, LIMIT), digest, source) != version:
            raise ValueError("Release tag does not match wheel")
        installer.apply(changes, source=source, update=True)
        print("Updated managed skill copies, bundled CLI and test kits. External packages stay pinned.")
