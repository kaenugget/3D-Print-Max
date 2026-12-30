"""No owner data, cloud calls, camera captures or printer access."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples/workshop"


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.env = dict(
            os.environ, PRINTMAX_HOME=tmp.name, PRINTMAX_FACTORY=tmp.name, PRINTMAX_STUDIO=tmp.name
        )

    def cli(self, *args, rc=0):
        r = subprocess.run(
            [sys.executable, "-B", ROOT / "printmax", *map(str, args)],
            env=self.env,
            text=True,
            capture_output=True,
        )
        self.assertEqual(r.returncode, rc, r.stderr or r.stdout[:700])
        return json.loads(r.stdout) if r.stdout else r.stderr


class Offline(Fixture):
    def test_doctor(self):
        self.env["BAMBU_STUDIO_BIN"] = str(self.tmp / "missing")
        result = self.cli("doctor", "--require", "slicing", rc=2)
        self.assertIn("slicing", result["holds"])
        self.assertTrue(all(result["skills"].values()))
        self.assertTrue({"inventory", "strength", "assembly"} <= result["skills"].keys())

    def test_material_and_stock(self):
        self.cli(
            "shop", "spool", "roll", "--material", "TPU", "--colour", "black", "--grams", 10, "--per-kg", 20
        )
        r = self.cli("choose", "flexible bumper", "--grams", 15, "--feed", "ams")
        self.assertIn("stock-short-or-unknown", r["spools"][0]["review"])
        self.assertIn("check-flexible-feed", r["spools"][0]["review"])
        self.assertFalse(self.cli("choose", "garden ornament", rc=2)["spools"])
        self.assertEqual(self.cli("choose", "snap clip")["materials"][0]["material"], "PETG")
        self.assertFalse(self.cli("choose", "load bearing bracket", rc=2)["materials"])

    def test_calibration_orientation(self):
        self.cli(
            "onboard",
            "--spool",
            "lot",
            "--material",
            "pla",
            "--brand",
            "test",
            "--colour",
            "black",
            "--printer",
            "Desk",
            "--model",
            "A1",
            "--nozzle",
            ".4",
            "--slot",
            "A1",
            "--condition",
            "dry",
        )
        self.cli(
            "filament",
            "record",
            "lot",
            "first-layer",
            "pass",
            "--orientation",
            "+Z",
            "--note",
            "private observation",
        )
        for axis, same in [("+Z", True), ("+X", False)]:
            result = self.cli("choose", "coasters", "--orientation", axis)
            self.assertEqual(result["spools"][0]["history"][0]["same_context"], same)
            self.assertNotIn("private observation", json.dumps(result))


@unittest.skipUnless(shutil.which("uv"), "Optional workshop stack")
class Workshop(Fixture):
    def test_orient_coupon(self):
        r = self.cli(
            "orient",
            EX / "bridge/bridge.stl",
            "--load-axis",
            "+X",
            "--show-face",
            "+Z",
            "--out",
            self.tmp / "orient",
        )
        self.assertEqual(len(r["ranking"]), 6)
        self.assertEqual(sum(v["across_layers"] for v in r["orientations"]), 2)
        r = self.cli("coupon", EX / "fit/fit.stl", "--bore", 1, "--out", self.tmp / "cut")
        self.assertAlmostEqual(r["feature"]["diameter_mm"], 5.9)
        self.assertLess(r["retained_volume_fraction"], 0.5)
        self.cli("coupon", EX / "fit/fit.stl", "--bore", 900, "--out", self.tmp / "none", rc=1)
        self.assertFalse((self.tmp / "none").exists())

    def test_access(self):
        report = self.cli("analyze", EX / "bridge/bridge.stl")
        self.assertGreater(report["access"]["undersides_sampled"], 0)

    def test_maps_and_projection(self):
        source = ROOT / "examples/agent-check/artwork.gcode.txt"
        out = self.tmp / "grid"
        r = self.cli("proof", source, "--min-mm", ".36", "--out", out, rc=2)
        self.assertEqual(len(r["regions"]), 2)
        self.assertGreater(r["thin_cells"], 0)
        for name in ["surface", "depth", "checks"]:
            self.assertTrue((out / (name + ".png")).read_bytes().startswith(b"\x89PNG"))
        design = self.tmp / "intent.json"
        design.write_text(
            json.dumps(
                dict(
                    regions=[
                        dict(part="1/2", role="mark", slot="A2", tool=1, colour="#ff00ff", min_mm=0.36)
                    ]
                )
            )
        )
        report = self.cli(
            "proof",
            source,
            "--reference",
            EX / "verified-colour/colour.3mf",
            "--design",
            design,
            "--out",
            self.tmp / "regions",
            rc=2,
        )
        self.assertIn("unassigned-reference-part", report["holds"])
        self.assertIn("wrong-or-missing-artwork", report["holds"])
        check = report["checks"][0]
        self.assertEqual(check["wrong_or_missing"], check["wrong_tool"] + check["no_path"] + check["ambiguous"])
        self.assertGreater(check["no_path"], 0)

    def test_photo(self):
        # A synthetic overhead frame with only one of the two deposited strokes.
        photo = self.tmp / "sample.pgm"
        photo.write_bytes(
            b"P5\n141 101\n255\n"
            + bytes(0 if 18 <= x <= 122 and 18 <= y <= 22 else 255 for y in range(101) for x in range(141))
        )
        report = self.cli(
            "photo",
            photo,
            "--slice",
            ROOT / "examples/agent-check/artwork.gcode.txt",
            "--model",
            EX / "fit/fit.stl",
            "--layer",
            3,
            "--bounds",
            -2,
            -2,
            65,
            20,
            "--step",
            0.1,
            "--model-offset",
            0,
            0,
            "--out",
            self.tmp / "photo",
            rc=2,
        )
        self.assertIn("inspect-discrepancy", report["holds"])
        self.assertGreater(report["missing_fraction"], 0.4)
        self.assertTrue((self.tmp / "photo/comparison.png").is_file())
