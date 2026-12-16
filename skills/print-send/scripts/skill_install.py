"""Install eight sibling skills from this release. Never replace an unmanaged skill."""

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2]
CLIENTS = {"codex": ".agents", "claude": ".claude", "gemini": ".gemini", "copilot": ".copilot"}
NAMES = tuple(
    "print-" + word for word in ["guide", "model", "edit", "fit", "send", "watch", "recover", "production"]
)
RECEIPT = ".3d-print-max-install.json"


def configure(sub):
    for action in ("install", "uninstall"):
        p = sub.add_parser(action, help=f"{action.capitalize()} the eight skills for one assistant")
        p.add_argument("client", choices=CLIENTS)
        p.add_argument("--dry-run", action="store_true")
        if action == "install":
            p.add_argument(
                "--update", action="store_true", help="Update unchanged, installer-managed copies"
            )


def link(path):
    # Junctions also redirect writes on Windows.
    if not os.path.lexists(path):
        return False
    return path.is_symlink() or bool(getattr(path.lstat(), "st_reparse_tag", 0))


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


def run(a):
    base = Path.home() / CLIENTS[a.client] / "skills"
    remove = a.cmd == "uninstall"
    actions, sources = {}, {}
    for name in NAMES:
        src, dst = SKILLS / name, base / name
        if not (src / "SKILL.md").is_file() or link(src):
            raise ValueError(f"Check the release contents for {name}")
        sources[name] = fingerprint(src)
        if not os.path.lexists(dst):
            action = "absent" if remove else "install"
        elif link(dst) or dst.resolve() == src.resolve() or not dst.is_dir():
            if not remove and dst.resolve() == src.resolve():
                action = "linked"
            else:
                raise ValueError(f"Refusing to replace {dst}. Inspect existing links or files first.")
        elif link(dst / RECEIPT) or not (dst / RECEIPT).is_file():
            raise ValueError(f"Existing unmanaged skill at {dst}. Move it aside before installing.")
        else:
            actual = fingerprint(dst)
            if actual != json.loads((dst / RECEIPT).read_text(encoding="utf-8")):
                raise ValueError(f"Local edits in {dst}. Save them separately before continuing.")
            if remove:
                action = "remove"
            elif actual == sources[name]:
                action = "unchanged"
            elif a.update:
                action = "update"
            else:
                raise ValueError("An earlier copy is installed. Run install with --update.")
        actions[name] = action
    changes = [n for n in NAMES if actions[n] in ("install", "update", "remove")]
    if changes and not a.dry_run:
        base.mkdir(parents=True, exist_ok=True)
        # Stage next to the targets so a failed rename can roll back the complete set.
        tmp = Path(tempfile.mkdtemp(dir=base, prefix=".printmax-"))
        applied, moved = [], []
        try:
            for name in changes:
                if remove:
                    continue
                target = tmp / name
                for rel in sources[name]:
                    (target / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(SKILLS / name / rel, target / rel)
                if fingerprint(target) != sources[name]:
                    raise ValueError(f"Source changed while installing {name}")
                (target / RECEIPT).write_text(json.dumps(sources[name], sort_keys=True), encoding="utf-8")
            for name in changes:
                dst = base / name
                if actions[name] != "install":
                    if link(dst) or fingerprint(dst) != json.loads(
                        (dst / RECEIPT).read_text(encoding="utf-8")
                    ):
                        raise ValueError(f"Skill changed during installation at {dst}")
                    dst.rename(tmp / ("old-" + name))
                    moved.append(name)
                if not remove:
                    if os.path.lexists(dst):
                        raise ValueError(f"Destination appeared at {dst}")
                    (tmp / name).rename(dst)
                    applied.append(name)
        except BaseException:
            for name in reversed(applied):
                (base / name).rename(tmp / name)
            for name in reversed(moved):
                (tmp / ("old-" + name)).rename(base / name)
            shutil.rmtree(tmp)
            raise
        shutil.rmtree(tmp)
    print(("Preview" if a.dry_run else a.client) + "  " + str(base))
    for name, action in actions.items():
        print(f"  {name:18} {action}")
    if not a.dry_run and not remove:
        print("Start a fresh session and ask your assistant to run the 3D Print Max coaster demo.")
        python = "py -3" if os.name == "nt" else "python3"
        print(f'Run it directly with  {python} "{base / "print-send/scripts/printmax.py"}" demo')
