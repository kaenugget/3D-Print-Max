"""Check the actual sibling layout in an empty temporary home. No provider needed."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SkillCopies(unittest.TestCase):
    def test_artwork(self):
        for client in (".agents", ".claude", ".gemini", ".copilot", ".cline"):
            with self.subTest(client=client), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp) / client / "skills"
                shutil.copytree(ROOT / "skills", base, ignore=shutil.ignore_patterns("__pycache__"))
                cli = base / "print-send/scripts/printmax.py"
                cmd = [
                    sys.executable,
                    "-B",
                    cli,
                    "plan",
                    "80 coasters",
                    "--json",
                    "--slice",
                    ROOT / "examples/agent-check/artwork.gcode.txt",
                    "--layer-height",
                    ".12",
                ]
                for y in ("2", "6", "9"):
                    cmd.extend(["--artwork", "5", y, ".48", "2", ".36"])
                run = subprocess.run(
                    cmd, cwd=tmp, text=True, capture_output=True, env=dict(os.environ, PRINTMAX_HOME=tmp)
                )
                self.assertEqual(run.returncode, 2, run.stderr)
                report = json.loads(run.stdout)
                self.assertEqual(report["swatches"][0]["mm"], 0.36)
                review = report["review"]
                thin, wrong, unknown = [p["points"][0] for p in review["artwork"]]
                self.assertEqual(thin["assigned_mm"], 0.28)
                self.assertEqual(wrong["surface_filament"], 1)
                self.assertEqual(unknown["status"], "unassessed")
                self.assertFalse((Path(tmp) / "jobs.json").exists())
