import argparse
import json
import re
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/print-send/scripts"))
import shop
import workbench


class Samples(unittest.TestCase):
    def cli(self, *args):
        p = argparse.ArgumentParser()
        workbench.configure(p.add_subparsers(dest="cmd"))
        return workbench.run(p.parse_args(args))

    def test_release_docs(self):
        root = Path(__file__).resolve().parents[1]
        version = (root / "skills/print-send/VERSION").read_text().strip()
        package = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        wheel = package["project"]["version"]
        self.assertEqual(wheel, version.replace("-beta.", "b"))
        install = (root / "docs/INSTALL.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"releases/(?:tag|download)/([^/)\s]+)", install),
                         [f"v{version}", f"v{version}"])
        self.assertIn(f"/download/v{version}/three_d_print_max-{wheel}-py3-none-any.whl", install)

        skills = str(len(list((root / "skills").glob("*/SKILL.md"))))
        kits = str(len(workbench.MODELS))
        for name, skill_mentions, kit_mentions in (
            ("README.md", 2, 2), ("docs/INSTALL.md", 2, 3), ("MODELS.md", 0, 1)
        ):
            with self.subTest(document=name):
                text = (root / name).read_text(encoding="utf-8")
                self.assertEqual(re.findall(r"(\d+) (?:print )?skills\b", text),
                                 [skills] * skill_mentions)
                self.assertEqual(re.findall(r"(\d+) (?:(?:test|printable) )?kits\b", text),
                                 [kits] * kit_mentions)

    def test_library(self):
        models = self.cli("library")["models"]
        self.assertEqual(len(models), 39)
        for k in models:
            self.assertTrue(self.cli("library", k)["files"])
        self.assertIn("colour.3mf", self.cli("library", "verified-colour")["files"][-1])

    def test_mechanism_slices(self):
        samples = json.loads((workbench.EX / "mechanism-slices.json").read_text())["samples"]
        self.assertEqual(len(samples), 9)
        self.assertEqual(sum(len(s["trials"]) for s in samples.values()), 20)
        for name in samples:
            ref = self.cli("library", name)["reference_slices"]
            self.assertEqual(ref["physical_test"], "pending")
            self.assertEqual(set(ref["files"]), {t["file"] for t in ref["trials"]})
            for trial in ref["trials"]:
                self.assertGreater(min(trial["layers"],trial["grams"],trial["seconds"]), 0)
                if name in ("in-place-hinge", "captive-slider"):
                    self.assertEqual({p["deposition"] for p in trial["probes"]}, {True,False})
                    self.assertEqual(trial["settings"]["enable_support"],"0")

    def test_detail_trials(self):
        samples = json.loads((workbench.EX / "detail-slices.json").read_text())["samples"]
        self.assertEqual(len(samples), 9)
        self.assertEqual(sum(len(s["trials"]) for s in samples.values()), 38)
        for kind in samples:
            result = self.cli("library", kind)
            ref = result["reference_slices"]
            self.assertEqual(ref["physical_test"], "pending")
            self.assertEqual(set(ref["files"]), {trial["file"] for trial in ref["trials"]})
            for t in ref["trials"]:
                self.assertGreater(min(t["layers"], t["grams"], t["seconds"]), 0)
                if kind == "linework":
                    expected = (
                        [0] * 4 + [15] * 5 if t["settings"]["wall_generator"] == "classic" else [15] * 9
                    )
                    self.assertEqual(t["raised_matches"], expected)
                    self.assertEqual(t["engraved_matches"], [15] * 9)
                if kind == "seam":
                    self.assertEqual(
                        bool(t["rising_outer_wall_layers"]),
                        t["settings"]["seam_slope_type"] == "external",
                    )
                if kind == "support-channel":
                    self.assertAlmostEqual(
                        12 - max(t["interface_z_mm"]), float(t["settings"]["support_top_z_distance"])
                    )

    def test_reject_stale_slice_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            kit = root / "seam"
            kit.mkdir()
            for name in ("report.json", "seam.stl"):
                (kit / name).write_bytes((workbench.EX / "seam" / name).read_bytes())
            (root / "detail-slices.json").write_text(
                json.dumps({"samples": {"seam": {"files": {"seam.stl": "bad"}}}})
            )
            with (
                patch.object(workbench, "EX", root),
                self.assertRaisesRegex(ValueError, "different sample"),
            ):
                self.cli("library", "seam")

    def test_support_paths(self):
        for material in ("pla", "petg", "tpu"):
            rows = self.cli("supports", material)["trials"]
            self.assertEqual(len(rows), 3)
            for row in rows:
                self.assertAlmostEqual(
                    16 - max(row["interface_z_mm"]), float(row["settings"]["support_top_z_distance"])
                )
                self.assertGreater(row["grams"], 0)

    def test_symptoms(self):
        self.assertEqual(self.cli("diagnose", "corners lifting")["hypotheses"][0]["problem"], "Warping")

    def test_allocation(self):
        db = {"printers": {k: {"since": 0, "interval": 10, "hourly": i} for i, k in enumerate("abc")}}
        machines = [{"printer": k, "review": [] if k != "c" else ["Too large"]} for k in "abc"]
        self.assertEqual(shop.distribute(machines, db, 5, 3600, [])["plates"], {"a": 3, "b": 2})
        self.assertEqual(shop.distribute(machines, db, 5, 3600, ["stock"])["status"], "hold")
        self.assertEqual(shop.distribute(machines, db, 20, 3600, [])["unassigned"], 2)
        db["printers"]["a"]["since"] = 9
        self.assertEqual(shop.distribute(machines, db, 5, 3600, [])["plates"], {"b": 5})
