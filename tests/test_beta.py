"""Portable first-use checks. Each install goes into a disposable owner home."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLIENTS = {"codex": ".agents", "claude": ".claude", "gemini": ".gemini", "copilot": ".copilot"}


class FirstUse(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "print space"
        self.root.mkdir()
        self.home = self.root / "private"
        self.env = dict(
            os.environ,
            HOME=str(self.root),
            USERPROFILE=str(self.root),
            PRINTMAX_HOME=str(self.home),
            PRINTMAX_STUDIO=str(self.root),
            PRINTMAX_FACTORY=str(self.root),
            PYTHONUTF8="1",
        )

    def cli(self, *args, path=ROOT / "printmax", rc=0):
        r = subprocess.run(
            [sys.executable, "-B", path, *args],
            cwd=self.root,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=self.env,
            timeout=120,
        )
        self.assertEqual(r.returncode, rc, r.stderr or r.stdout)
        return r.stdout if not rc else r.stderr

    def test_fleet_detects_stale_client(self):
        self.cli("install", "codex", "claude")
        first = json.loads(self.cli("fleet"))
        self.assertTrue(first["matches"])
        self.cli("fleet", "--expect", "0" * 64, rc=2)
        self.cli("sync", "--expect", "0" * 64, rc=1)
        self.cli("sync", "--expect", first["running"], "--dry-run")
        self.cli("sync", "--expect", first["running"])
        (self.root / ".claude/skills/print-send/SKILL.md").write_text("old")
        self.cli("fleet", rc=2)
        self.cli("sync", "--expect", first["running"], rc=1)

    def test_fleet_detects_guide_data_drift(self):
        self.cli("install", "claude")
        for name in ("print-guide/data/materials.csv", "print-guide/data/setting-keys.txt",
                     "print-guide/data/community.json", "print-edit/scripts/story_template.html",
                     "print-send/agents/openai.yaml", "print-fit/examples/slider.json"):
            path = self.root / ".claude/skills" / name
            original = path.read_bytes()
            path.write_bytes(b"")
            self.cli("fleet", rc=2)
            path.write_bytes(original)
        self.cli("fleet")

    def test_demo(self):
        report = json.loads(self.cli("demo", "--json"))
        self.assertEqual([p["status"] for p in report["before"]], ["match", "thin", "mismatch"])
        self.assertEqual([p["magenta_mm"] for p in report["before"]], [0.48, 0.28, 0])
        self.assertEqual([p["slot"] for p in report["after"]], ["A2"] * 3)
        self.assertTrue(all(p["status"] == "match" for p in report["after"]))
        self.assertEqual(list(self.root.iterdir()), [])

    @unittest.skipUnless(shutil.which("uv") and os.getenv("PRINTMAX_TEST_PROOFS"), "Opt-in workshop")
    def test_sheets(self):
        # Keep uv's cached wheels when HOME is redirected.
        self.env["UV_CACHE_DIR"] = subprocess.check_output(["uv", "cache", "dir"], text=True).strip()
        self.env["UV_PYTHON_INSTALL_DIR"] = subprocess.check_output(
            ["uv", "python", "dir"], text=True
        ).strip()
        output = self.root / "proofs"
        self.cli("demo", "--proofs", output)
        for stage in ("before", "after"):
            info = json.loads((output / stage / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(bool(info["holds"]), stage == "before")
            self.assertTrue((output / stage / "proof.png").read_bytes().startswith(b"\x89PNG"))
            self.assertNotIn(str(self.root), str(info))
        self.cli("demo", "--proofs", output, rc=1)

    def test_fresh_assistants(self):
        for name, folder in CLIENTS.items():
            base = self.root / folder / "skills"
            with self.subTest(name=name):
                self.cli("install", name, "--dry-run")
                self.assertFalse(base.exists())
                self.cli("install", name)
                self.assertEqual(len(list(base.glob("print-*/SKILL.md"))), 11)
                self.assertEqual(self.cli("install", name).count("unchanged"), 11)
                entry = base / "print-send/scripts/printmax.py"
                assembly = self.root / ("assembly-" + name)
                self.cli("assembly", "--demo", "--out", assembly, rc=2, path=entry)
                self.assertTrue((assembly / "report.html").is_file())
                demo = self.root / ("strength-" + name)
                self.cli("strength", "--demo", "--out", demo, path=entry)
                self.assertTrue((demo / "report.html").is_file())
                self.assertEqual(self.cli("demo", "--json", path=entry), self.cli("demo", "--json"))
                self.assertTrue(json.loads(self.cli("recipes", path=entry))["recipes"])
                job = json.loads(self.cli("plan", "white logo on black", "--json", path=entry))
                self.assertIn("linework", [item["kind"] for item in job["reference_kits"]])
                kit = json.loads(self.cli("library", "linework", path=entry))
                self.assertEqual(len(kit["reference_slices"]["trials"]), 6)
                self.assertTrue(Path(kit["files"][0]).samefile(base / "print-guide/kits/linework/linework.stl"))
                joint = json.loads(self.cli("library", "captive-slider", path=entry))
                self.assertEqual(len(joint["reference_slices"]["trials"][0]["probes"]),8)
                self.cli("uninstall", name)
                self.assertFalse(list(base.iterdir()))
        self.assertFalse(self.home.exists())

    def test_no_partial_install_or_unmanaged_replacement(self):
        base = self.root / ".agents/skills"
        conflict = base / "print-production"
        conflict.mkdir(parents=True)
        (conflict / "notes").write_text("mine")
        self.cli("install", "codex", "--update", rc=1)
        self.assertEqual(list(base.iterdir()), [conflict])
        self.assertEqual((conflict / "notes").read_text(), "mine")

    def test_preserve_local_edits(self):
        self.cli("install", "claude")
        base = self.root / ".claude/skills"
        marker = base / "print-recover/extra.md"
        marker.write_text("Private notes")
        self.cli("install", "claude", "--update", rc=1)
        self.cli("uninstall", "claude", rc=1)
        self.assertEqual(marker.read_text(), "Private notes")
        self.assertEqual(len(list(base.glob("print-*/SKILL.md"))), 11)

    def test_upgrade(self):
        pkg = self.root / "local copy"
        shutil.copytree(ROOT / "skills", pkg / "skills", ignore=shutil.ignore_patterns("__pycache__"))
        entry = pkg / "skills/print-send/scripts/printmax.py"
        self.cli("install", "gemini")
        (pkg / "skills/print-model/version.txt").write_text("new")
        self.cli("install", "gemini", path=entry, rc=1)
        self.cli("install", "gemini", "--update", path=entry)
        self.assertEqual((self.root / ".gemini/skills/print-model/version.txt").read_text(), "new")

    def test_no_follow(self):
        base = self.root / ".agents/skills"
        base.mkdir(parents=True)
        try:
            (base / "print-watch").symlink_to(self.root / "missing", target_is_directory=True)
        except OSError:
            self.skipTest("This account cannot create symlinks")
        self.cli("install", "codex", rc=1)
        self.assertEqual(len(list(base.iterdir())), 1)

    def test_anonymous_card(self):
        self.home.mkdir()
        jobs = self.home / "jobs.json"
        jobs.write_text("malformed")
        args = ("feedback", "--anonymous", "--topic", "artwork", "--result", "helped")
        self.assertEqual(json.loads(self.cli(*args)), {"schema": 1, "topic": "artwork", "result": "helped"})
        jobs.write_text(
            json.dumps(
                [
                    {
                        "issues": ["artwork-private@email.invalid", "secret"],
                        "events": ["private job"],
                        "name": "private",
                        "state": "active",
                    }
                ]
            )
        )
        before = jobs.read_bytes()
        card = json.loads(self.cli(*args, "--last-job"))
        self.assertEqual(
            card,
            {
                "schema": 1,
                "topic": "artwork",
                "result": "helped",
                "checks": ["artwork"],
                "manual_intervention": True,
            },
        )
        self.assertEqual(jobs.read_bytes(), before)
        self.cli("feedback", "--topic", "artwork", "--result", "missed", rc=1)
        self.cli(*args, "--recipe", "my-spool", "--outcome", "pass", rc=1)
        self.cli(*args, "--recipe", "pla-release", rc=1)

    def test_recipe_evidence(self):
        cases = json.loads(self.cli("recipes"))["recipes"]
        self.assertGreaterEqual(len(cases), 3)
        physical = json.loads(self.cli("recipes", "--tested-only"))["recipes"]
        self.assertTrue(physical)
        self.assertTrue(all(r["evidence"] for r in physical))
        self.assertFalse(json.loads(self.cli("recipes", "--tested-only", "--material", "TPU"))["recipes"])
        self.assertFalse(
            json.loads(self.cli("settings", "supports", "--material", "tpu"))["community_trials"]
        )
        self.assertFalse(json.loads(self.cli("recipes", "--material", "PETG"))["recipes"])

    def test_locked_writes(self):
        self.assertEqual(json.loads(self.cli("owner", "--mode", "expert"))["mode"], "expert")
        self.assertEqual(json.loads(self.cli("owner"))["mode"], "expert")
        procs = [
            subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    ROOT / "printmax",
                    "owner",
                    "--hardware",
                    str(i),
                    "--kind",
                    "fit",
                    "--diameter-mm",
                    "3",
                    "--height-mm",
                    "8",
                ],
                env=self.env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            for i in range(5)
        ]
        for proc in procs:
            _, err = proc.communicate(timeout=30)
            self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(len(json.loads(self.cli("owner"))["hardware"]), 5)
