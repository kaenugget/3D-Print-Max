import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Onboard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(os.environ, PRINTMAX_HOME=tmp.name, PRINTMAX_FACTORY=tmp.name,
                        PRINTMAX_STUDIO=tmp.name, PRINTMAX_CAMERA_URL="", PRINTPROOF_CAMERA_URL="")
        self.args = ["onboard", "--spool", "one", "--brand", "Test", "--colour", "black",
                     "--material", "pla", "--slot", "A1", "--nozzle", "0.4",
                     "--model", "A1", "--printer", "Desk", "--range", "200", "230",
                     "--condition", "dry"]

    def cli(self, *args, rc=0):
        r = subprocess.run([sys.executable, "-B", ROOT / "printmax", *args],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, rc, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return json.loads(r.stdout) if r.stdout else r.stderr

    def test_camera_choice(self):
        self.assertTrue(self.cli("watch", "preference")["offer_tapo"])
        self.assertEqual(self.cli("watch", "preference", "tapo")["source"], "tapo")
        self.assertFalse(self.cli("watch", "preference")["offer_tapo"])
        self.assertEqual(self.cli("watch", "preference", "reset")["source"], "studio")
        self.cli("watch", "start", "--tapo", "--studio", rc=2)

    def test_packet(self):
        folder = self.root / "kit"
        result = self.cli(*self.args, "--mode", "full", "--out", folder)
        self.assertTrue(result["holds"])
        self.assertEqual(result["steps"][0]["reference_slice"]["layers"], 1)
        self.assertTrue((folder / "verified-colour/colour.3mf").is_file())
        self.assertFalse((folder / "verified-colour/artwork.stl").exists())
        self.assertFalse((folder / "temperature").exists())
        for k in ("dimensions", "linework", "contour", "seam", "support-channel"):
            self.assertTrue((folder / k / f"{k}.stl").is_file())
        self.assertFalse((folder / "turn-button").exists())
        self.cli(*self.args, "--out", folder, rc=1)
        self.assertEqual(self.cli("filament", "list")["spools"], ["one"])
        self.assertFalse(list(folder.rglob("*.gcode")))

    def test_history(self):
        self.cli(*self.args)
        record = ["filament", "record", "one", "temperature", "pass", "--note", "clean bridge"]
        self.cli(*record, "--value", "190", rc=1)
        self.cli(*record, "--value", "nan", rc=1)
        self.cli(*record, "--value", "215")
        self.assertEqual(self.cli("filament", "show", "one")["owner_reported_settings"], {"nozzle_temperature": 215})
        self.cli("filament", "record", "one", "first-layer", "pass", "--note", "smooth")
        folder = self.root / "next"
        self.assertEqual(self.cli(*self.args, "--out", folder)["next_test"], "dynamics")
        self.assertFalse((folder / "first-layer").exists())
        self.cli("filament", "record", "one", "temperature", "fail", "--note", "weak")
        self.assertFalse(self.cli("filament", "show", "one")["owner_reported_settings"])
        changed = self.cli(*self.args, "--condition", "suspect")
        self.assertEqual(changed["historical_results"], 3)
        self.assertEqual(changed["next_test"], "first-layer")
        self.cli(*self.args, "--colour", "white", rc=1)
        other=self.cli(*self.args, "--nozzle", "0.6")
        self.assertEqual(other["historical_results"],3)
        self.assertIn("unresolved", other["reference"])
        self.assertIsNone(other["steps"][0]["reference_slice"])
        self.cli(*self.args, "--nozzle", "nan", rc=1)

    def test_modes_and_variants(self):
        for mode in ("quick", "standard", "performance", "precision", "cosmetic", "full"):
            data = self.cli(*self.args, "--mode", mode, "--material", "tpu")
            tests = [s["test"] for s in data["steps"]]
            self.assertEqual(tests[-1], "flex")
            self.assertEqual(len(tests), len(set(tests)))
            self.assertIn("external feed", str(data["holds"]))
        data = self.cli(*self.args, "--spool", "other", "--material", "petg-hf")
        self.assertIsNone(data["steps"][0]["reference_slice"])

    def test_attach_slice(self):
        self.cli(*self.args)
        path = self.root / "test.gcode"
        args = ["filament", "record", "one", "corner", "mixed", "--note", "seam", "--slice", path]
        path.write_text("""; total layer number: 1
; printer_settings_id = Bambu Lab A1 0.4 nozzle
; nozzle_diameter = 0.4
; filament_type = PLA
; filament_colour = #000000
M109 S215
M83
; CHANGE_LAYER
; Z_HEIGHT: 0.2
; FEATURE: Outer wall
G1 X5 E1
""")
        self.assertIn("slice_sha256", self.cli(*args))
        path.write_text(path.read_text().replace("#000000", "#FFFFFF"))
        self.cli(*args, rc=1)
        self.assertEqual(len(self.cli("filament", "show", "one")["history"]), 1)

    def test_upstream_change_requires_new_checks(self):
        self.cli(*self.args)
        self.cli("filament", "record", "one", "flow-ratio", "pass", "--note", "smooth", "--value", "0.98")
        self.cli("filament", "record", "one", "temperature", "pass", "--note", "good", "--value", "215")
        review = self.cli("filament", "show", "one")
        self.assertNotIn("filament_flow_ratio", review["owner_reported_settings"])
        self.assertEqual(len(review["history"]), 2)
        self.cli("filament", "record", "one", "flow-ratio", "pass", "--note", "missing", rc=1)
