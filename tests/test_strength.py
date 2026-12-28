import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/print-strength/scripts"))
import strength


class Frame(unittest.TestCase):
    def setUp(self):
        self.m = json.loads((strength.ROOT / "clip.json").read_text())
        self.m["load"] = dict(node=1, axis="y", N=-2)
        self.m["clamped"] = [0]
        self.c = dict(
            name="Arm",
            nodes=[[0, 0], [30, 0]],
            members=[[0, 1, 5, 2]],
            build_normal="z",
        )
        self.m["cases"] = [self.c]

    def run_case(self):
        return strength.compare(self.m)["results"][0]

    def test_closed_form(self):
        r = self.run_case()
        # I=5*8/12, FL^3/(3EI)=3, 6FL/(bh^2)=18
        self.assertAlmostEqual(r["push_mm"], -3)
        self.assertAlmostEqual(r["peak_MPa"], 18)
        self.assertEqual(r["critical"]["node"], 0)
        self.assertTrue(r["warnings"])
        self.m["load"] = dict(node=1, axis="y", mm=-3)
        self.assertAlmostEqual(self.run_case()["force_N"], -2)

    def test_axial_and_direction(self):
        self.m["load"]["axis"] = "x"
        self.assertAlmostEqual(self.run_case()["push_mm"], -2 * 30 / (1800 * 10))
        self.c["build_normal"] = "x"
        self.assertAlmostEqual(self.run_case()["push_mm"], -2 * 30 / (1200 * 10))
        self.assertAlmostEqual(self.run_case()["nominal_ratio"], 75)

    def test_unstable(self):
        self.c["nodes"].extend([[10, 1], [12, 1]])
        self.c["members"].append([2, 3, 5, 2])
        with self.assertRaises(ValueError):
            self.run_case()

    def test_bad_input(self):
        self.c["build_normal"] = "y"
        self.c["nodes"][1][1] = 10
        with self.assertRaises(ValueError):
            self.run_case()
        self.c["nodes"][1][1] = 0
        self.c["members"][0][2] = -1
        with self.assertRaises(ValueError):
            self.run_case()

    def test_demo(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "new"
            cmd = [
                sys.executable,
                ROOT / "printmax",
                "strength",
                "--demo",
                "--out",
                out,
            ]
            subprocess.run(cmd, check=True, capture_output=True)
            report = json.loads((out / "results.json").read_text())
            a, b = report["results"]
            self.assertLess(b["peak_MPa"], a["peak_MPa"])
            self.assertLess(b["force_N"], a["force_N"])
            self.assertNotEqual(a["critical"]["member"], b["critical"]["member"])
            self.assertNotIn("MODEL_DATA", (out / "report.html").read_text())
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
