import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Coaching(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.plate = self.home / "sample.gcode"
        self.plate.write_text(
            """; total layer number: 3
; model printing time: 8m; total estimated time: 10m
; total filament weight [g] : 1,2
; filament_type = PLA;PLA
; filament_colour = #FFFFFF;#FF00FF
; nozzle_diameter = 0.4
; printer_settings_id = Desk
; curr_bed_type = PEI
; layer_height = 0.12
; fuzzy_skin = external
M83
M109 S190
; LINE_WIDTH: 0.4
"""
            + "".join(
                f"; CHANGE_LAYER\n; Z_HEIGHT: {z}\n; FEATURE: Top surface\nT{tool}\nG0 X0 Y2\nG1 X10 Y2 E1\n"
                for z, tool in [(0.2, 0), (0.32, 1), (0.48, 1)]
            )
        )

    def cli(self, *args, rc=0):
        p = subprocess.run(
            [sys.executable, "-B", ROOT / "printmax", *args],
            env=dict(os.environ, PRINTMAX_HOME=str(self.home)),
            text=True,
            capture_output=True,
        )
        self.assertEqual(p.returncode, rc, p.stderr or p.stdout)
        return json.loads(p.stdout)

    def test_all_explanations(self):
        focuses = self.cli("plan", "--list", "--json")
        report = self.cli("plan", "--json", *(v for k in focuses for v in ("--focus", k)))
        self.assertEqual(len(report["tests"]), len(focuses))
        self.assertTrue(all(t["why"] for t in report["tests"]))

    def test_colour_and_batch(self):
        report = self.cli(
            "plan",
            "80 black coasters",
            "--json",
            "--slice",
            self.plate,
            "--artwork",
            "5",
            "2",
            ".48",
            "2",
            ".28",
            "--artwork",
            "5",
            "2",
            ".48",
            "2",
            ".36",
            "--artwork",
            "5",
            "2",
            ".48",
            "1",
            ".2",
            "--artwork",
            "5",
            "7",
            ".48",
            "2",
            ".2",
            rc=2,
        )
        self.assertEqual([i["focus"] for i in report["tests"]], ["art", "batch"])
        review = report["review"]
        self.assertEqual(report["budget"]["gcode_sha256"], review["gcode_sha256"])
        self.assertEqual(review["artwork"][0]["points"][0]["assigned_mm"], 0.28)
        issues = review["needs_attention"]
        self.assertIn("one plate", issues[0])
        self.assertIn("too thin", issues[1])
        self.assertIn("Top uses filament 2", issues[2])
        self.assertIn("uncertain", issues[3])

    def test_evidence(self):
        self.cli(
            "trial",
            "logo",
            "--slice",
            self.plate,
            "--setup",
            "private lot",
            "--result",
            "fail",
            "--note",
            "private text",
        )
        for setup, expected in [("private lot", True), ("another lot", False)]:
            report = self.cli(
                "plan",
                "logo",
                "--slice",
                self.plate,
                "--case",
                "logo",
                "--setup",
                setup,
                "--json",
            )
            self.assertNotIn("private", json.dumps(report))
            self.assertEqual(report["review"]["owner_trials"][0]["context_matches"], expected)
            self.assertIn("1 failed", " ".join(report["review"]["needs_attention"]))

    def test_intent(self):
        r = self.cli("plan", "baby pink logo on a coaster", "--json")
        self.assertEqual(r["tests"][0]["focus"], "art")
        self.assertTrue(self.cli("plan", "baby pink toy for children", "--json")["cautions"])
        r = self.cli("plan", "press fit magnet with no pause", "--slice", self.plate, "--json")
        self.assertNotIn("pockets", r["tests"][0]["tool_help"])
        self.assertNotIn("No pause", " ".join(r["review"]["needs_attention"]))

    def test_mechanical(self):
        r = self.cli("plan", "enclosed magnet with fuzzy skin", "--json", "--slice", self.plate)
        self.assertIn("pockets", r["tests"][0]["tool_help"])
        self.assertIn("No pause", " ".join(r["review"]["needs_attention"]))
        self.assertIn("texture", " ".join(r["review"]["needs_attention"]))
        r = self.cli("plan", "press fit magnet", "--json", "--slice", self.plate)
        self.assertNotIn("No pause", " ".join(r["review"]["needs_attention"]))

    def test_owner_modes_and_hardware(self):
        self.cli(
            "owner",
            "--mode",
            "expert",
            "--hardware",
            "disc",
            "--kind",
            "magnet",
            "--height-mm",
            "2.03",
            "--diameter-mm",
            "5.98",
        )
        expert = self.cli("plan", "magnet pocket", "--json")
        self.assertEqual(expert["mode"], "expert")
        self.assertEqual(expert["hardware"]["disc"]["diameter_mm"], 5.98)
        self.assertFalse(self.cli("plan", "logo", "--json")["hardware"])
        beginner = self.cli("plan", "magnet pocket", "--mode", "beginner", "--json")
        self.assertEqual(beginner["tests"], expert["tests"])
        self.assertEqual(beginner["mode"], "beginner")
        self.assertFalse(self.cli("owner", "--forget", "disc")["hardware"])

    def test_cross_project(self):
        self.cli(
            "trial",
            "bookmark",
            "--slice",
            self.plate,
            "--setup",
            "private",
            "--result",
            "pass",
            "--setting",
            "depth-mm",
            "--value",
            "0.36",
            "--note",
            "private",
        )
        report = self.cli("plan", "coasters", "--slice", self.plate, "--json")
        self.assertNotIn("private", json.dumps(report))
        self.assertEqual(report["review"]["related_trials"][0]["value"], 0.36)
        self.plate.write_text(self.plate.read_text().replace("#FF00FF", "#ABCDEF"))
        self.assertFalse(
            self.cli("plan", "coasters", "--slice", self.plate, "--json")["review"]["related_trials"]
        )

    def test_buried_logo(self):
        report = self.cli(
            "plan", "logo", "--slice", self.plate, "--json", "--artwork", "5", "2", ".32", "2", ".10", rc=2
        )
        self.assertEqual(report["review"]["artwork"][0]["points"][0]["status"], "unassessed")
