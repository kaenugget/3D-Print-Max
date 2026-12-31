"""Detect assistants and apply one reversible transaction to managed skill folders."""

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2]
CLIENTS = {
    "codex": ".agents",
    "claude": ".claude",
    "gemini": ".gemini",
    "copilot": ".copilot",
    "cline": ".cline",
    "opencode": ".agents",
    "cursor": ".agents",
}
NAMES = tuple(
    "print-" + word
    for word in ["max", "guide", "model", "edit", "fit", "send", "watch", "recover", "production", "strength", "assembly", "inventory"]
)
RECEIPT = ".3d-print-max-install.json"
VERSION = (
    (SKILLS / "print-send/VERSION").read_text(encoding="utf-8").strip()
    if (SKILLS / "print-send/VERSION").is_file()
    else "unknown"
)


def configure(sub):
    sub.add_parser("clients", help="List assistant signals and installation paths without changing them")
    for action in ("install", "uninstall"):
        p = sub.add_parser(action, help=f"{action.capitalize()} twelve skills for one or more assistants")
        p.add_argument(
            "clients",
            nargs="*" if action == "install" else "+",
            metavar="CLIENT",
            help=", ".join(CLIENTS) + " (install defaults to auto)",
        )
        p.add_argument("--dry-run", action="store_true")
        if action == "install":
            p.add_argument(
                "--update", action="store_true", help="Upgrade unmodified copies from this package"
            )


def base(client):
    return Path.home() / CLIENTS[client] / "skills"


def link(path):
    return os.path.lexists(path) and (
        path.is_symlink() or bool(getattr(path.lstat(), "st_reparse_tag", 0))
    )


def managed(folder):
    return any((folder / n / RECEIPT).is_file() for n in NAMES)


def detect():
    hints = {
        "codex": ".codex",
        "opencode": ".config/opencode",
        "cursor": ".cursor",
    }
    rows = {}
    for client, directory in CLIENTS.items():
        signals = []
        if shutil.which(client):
            signals.append("command")
        if (Path.home() / hints.get(client, directory)).is_dir():
            signals.append("directory")
        folder = base(client)
        rows[client] = {
            "detected": bool(signals),
            "evidence": signals,
            "path": str(folder),
            "managed": managed(folder),
        }
    return rows


def targets(clients):
    if not clients or clients == ["auto"]:
        rows = detect()
        clients = [k for k, v in rows.items() if v["detected"]]
        if not clients:
            raise ValueError("No assistant detected. Choose explicitly from " + ", ".join(CLIENTS))
        # Gemini prefers the shared location if present. Do not add a shadow copy.
        if any(CLIENTS[c] == ".agents" for c in clients) and not rows["gemini"]["managed"]:
            clients = [c for c in clients if c != "gemini"]
    grouped = {}
    for c in clients:
        if c not in CLIENTS:
            raise ValueError("Choose clients from " + ", ".join(CLIENTS) + " or use auto alone")
        grouped.setdefault(base(c), []).append(c)
    return grouped


def files(root):
    for p in sorted(root.iterdir()):
        if link(p):
            raise ValueError(f"Unexpected link in {root.name}. Keep the existing folder and inspect it.")
        if p.is_dir():
            yield from files(p)
        elif p.is_file():
            if p.parent.name != "__pycache__" or p.suffix != ".pyc":
                yield p
        else:
            raise ValueError("Skill contains an unsupported file")


def fingerprint(root):
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in files(root)
        if p != root / RECEIPT
    }


def snapshot(source):
    contents = {}
    for name in NAMES:
        src = source / name
        if not (src / "SKILL.md").is_file() or link(src):
            raise ValueError(f"Check the release contents for {name}")
        contents[name] = {rel: src / rel for rel in fingerprint(src)}
    # A full checkout and a packaged wheel carry the same printable calibration library.
    kits = source.parent / "examples/workshop"
    if kits.is_dir() and not (source / "print-guide/kits").exists():
        for path in files(kits):
            if path.suffix in (".stl", ".3mf", ".json", ".png"):
                contents["print-guide"]["kits/" + path.relative_to(kits).as_posix()] = path
    return contents


def verify(dst):
    receipt = dst / RECEIPT
    if link(dst) or link(receipt) or not receipt.is_file():
        raise ValueError(
            f"Existing unmanaged skill at {dst}. Keep it separate or inspect the link first."
        )
    recorded = json.loads(receipt.read_text(encoding="utf-8"))
    if fingerprint(dst) != recorded:
        raise ValueError(f"Local edits in {dst}. Save them separately before continuing.")
    return recorded


def apply(grouped, *, source=SKILLS, remove=False, update=False, dry_run=False):
    contents = {} if remove else snapshot(source)
    hashes = {
        n: {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in data.items()}
        for n, data in contents.items()
    }
    changes = []
    for folder, clients in grouped.items():
        if link(folder) or link(folder.parent):
            raise ValueError(f"Refusing to modify a linked skill directory at {folder}")
        print(("Preview " if dry_run else "") + ", ".join(clients) + "  " + str(folder))
        for name in NAMES:
            dst = folder / name
            old = None
            if not os.path.lexists(dst):
                action = "absent" if remove else "install"
            elif not remove and dst.resolve() == (source / name).resolve():
                action = "linked"
            else:
                old = verify(dst)
                if remove:
                    action = "remove"
                elif old == hashes[name]:
                    action = "unchanged"
                elif update:
                    action = "update"
                else:
                    raise ValueError("An earlier copy is installed. Run install with --update.")
            print(f"  {name:18} {action}")
            if action in ("install", "update", "remove"):
                changes.append((dst, old))
    if dry_run:
        return
    stages, undo = {}, []
    keep_backups = False
    try:
        for dst, _ in changes:
            folder = dst.parent
            if folder not in stages:
                folder.mkdir(parents=True, exist_ok=True)
                stages[folder] = Path(tempfile.mkdtemp(dir=folder, prefix=".printmax-"))
            if remove:
                continue
            target = stages[folder] / dst.name
            for rel, src in contents[dst.name].items():
                (target / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target / rel)
            if fingerprint(target) != hashes[dst.name]:
                raise ValueError(f"Source changed while installing {dst.name}")
            (target / RECEIPT).write_text(json.dumps(hashes[dst.name], sort_keys=True), encoding="utf-8")
        for dst, old in changes:
            stage = stages[dst.parent]
            if old is not None:
                if verify(dst) != old:
                    raise ValueError(f"Skill changed during installation at {dst}")
                backup = stage / ("old-" + dst.name)
                dst.rename(backup)
                undo.append((backup, dst))
            if not remove:
                if os.path.lexists(dst):
                    raise ValueError(f"Destination appeared at {dst}")
                new = stage / dst.name
                new.rename(dst)
                undo.append((dst, new))
    except BaseException:
        # Preserve backup directories if rollback itself fails.
        keep_backups = True
        for src, dest in reversed(undo):
            src.rename(dest)
        keep_backups = False
        raise
    finally:
        if not keep_backups:
            for tmp in stages.values():
                shutil.rmtree(tmp)
    if not remove:
        print("Start a fresh session and ask your assistant to run the 3D Print Max coaster demo.")
        python = "py -3" if os.name == "nt" else "python3"
        print(
            f'Run it directly with  {python} "{next(iter(grouped)) / "print-send/scripts/printmax.py"}" demo'
        )


def run(a):
    if a.cmd == "clients":
        print(json.dumps(detect(), indent=2))
        return
    if a.cmd == "uninstall" and "auto" in a.clients:
        raise ValueError("Name each client to uninstall. Shared paths affect every reader.")
    apply(
        targets(a.clients),
        remove=a.cmd == "uninstall",
        update=getattr(a, "update", False),
        dry_run=a.dry_run,
    )
