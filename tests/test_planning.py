import collections
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "skills/print-guide/scripts/guide.py"


def command(*args, code=0, env=None):
    p = subprocess.run(
        [sys.executable, "-B", *map(str, args)], capture_output=True, text=True, cwd=ROOT, env=env
    )
    if p.returncode != code or "Traceback" in p.stderr:
        raise AssertionError((p.stdout, p.stderr, p.returncode))
    return p.stdout


def plan(*args, code=0):
    return json.loads(command(ROOT / "printmax", "plan", *args, "--json", code=code))


def plate(weights="8.85,2.83", time="1h 4m 59s"):
    return f"""; total layer number: 1
; model printing time: 59m; total estimated time: {time}
; total filament weight [g] : {weights}
; filament_colour = #285C4B;#A83845
M109 S190
M83
; CHANGE_LAYER
; Z_HEIGHT: 0.2
; FEATURE: Outer wall
T0
G1 X10 E1
T1
G1 Y10 E1
"""


class Guide(unittest.TestCase):
    def test_table_integrity(self):
        self.assertIn("all tables OK", command(GUIDE, "check"))

    def test_no_settings_for_overhead(self):
        text = command(GUIDE, "purpose", "overhead shelf")
        self.assertIn("rated components", text)
        self.assertNotIn("wall_loops", text)

    def test_coaster_ranking(self):
        text = command(
            GUIDE, "purpose", "I need 80 black coasters with white lettering for a wedding", "--limit", "1"
        )
        self.assertIn("Surface artwork", text)
        self.assertNotIn("TPU", text)

    def test_unknown(self):
        self.assertNotIn("[purposes]", command(GUIDE, "purpose", "I need a thing"))
        r = plan("I need a thing")
        self.assertEqual(r["tests"], [])
        self.assertTrue(r["questions"])

    def test_compound_use(self):
        r = plan("replacement snap-fit electronics enclosure for outdoor use")
        self.assertEqual([i["focus"] for i in r["tests"]], ["replacement", "snap", "heat", "case"])

    def test_reference_kit_routing(self):
        for job, kits in [
            ("easy support removal, hiding layer lines and thick enough lines", ["linework", "support", "contour"]),
            ("supports trapped in a recess", ["support-channel"]),
            ("visible vertical line on a vase", ["seam"]),
            ("print-in-place hinge", ["in-place-hinge"]),
            ("captive slider", ["captive-slider"]),
            ("push-button release", ["button-release"]),
            ("sliding lock", ["sliding-lock"]),
            ("adjustable hinge", ["adjustable-hinge"]),
            ("ratchet and spur gears", ["ratchet", "gears"]),
            ("waterproof lid with O-ring", ["gasket", "leak-cup"]),
            ("elephant's foot", ["dimensions"]),
            ("a lid that clicks shut", ["snap"]),
            ("magenta logo", ["linework", "verified-colour"]),
            ("quarter turn, cable clip, keyhole and captive nut", ["keyhole", "turn-button", "nut-trap", "cable-clip"]),
            ("flow calibration on a new spool", ["first-layer"]),
        ]:
            with self.subTest(job=job):
                self.assertEqual([r["kind"] for r in plan(job)["reference_kits"]], kits)
        self.assertNotIn("reference_kits", plan("magnetic toy for kids"))
        self.assertIn("printmax library linework", command(ROOT / "printmax", "plan", "raised text"))

    def test_scenarios(self):
        for job, key in [
            ("wedding favours", "batch"),
            ("heat-set inserts", "insert"),
            ("print in place gears", "motion"),
            ("bench jig", "jig"),
            ("waterproof vase", "water"),
            ("TPU feet", "flex"),
            ("peg holes", "fit"),
            ("shelf bracket", "load"),
            ("large flat tray", "flat"),
            ("cosplay sections", "split"),
            ("magnetic badge", "magnet"),
        ]:
            with self.subTest(job=job):
                self.assertIn(key, [t["focus"] for t in plan(job)["tests"]])

    def test_relevant_overrides(self):
        self.assertEqual(
            [t["focus"] for t in plan("heat-set insert", "--focus", "fit")["tests"]], ["insert", "fit"]
        )
        self.assertEqual(len(plan("--list")), 17)

    def test_cautions_before_settings(self):
        for job in [
            "overhead shelf",
            "mug for drinks",
            "magnetic toy for kids",
            "compressed air tank",
            "O-ring for a pressure vessel",
            "230V housing",
        ]:
            with self.subTest(job=job):
                r = plan(job, "--focus", "magnet")
                self.assertTrue(r["cautions"])
                self.assertFalse(r["tests"])

    def test_artwork(self):
        for step, n, mm in [(".2", 2, 0.4), ("0.12", 2, 0.24), (".08", 3, 0.24), (".16", 2, 0.32)]:
            r = plan("bookmark logo", "--layer-height", step)
            self.assertEqual(r["swatches"][0], dict(layers=n, mm=mm))
            self.assertEqual(r["swatches"][-1]["layers"], n + 2)
        self.assertNotIn("swatches", plan("bookmark logo"))

    def test_invalid_inputs(self):
        for a in [
            ["resin model"],
            ["vase", "--quantity", "3"],
            ["art", "--layer-height", "nan"],
            ["case", "--stock", "1=2", "--stock", "1=2"],
            ["case", "--hours", "-1"],
        ]:
            command(ROOT / "printmax", "plan", *a, code=2)


class Budget(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "test.gcode"
        self.path.write_text(plate())

    def test_resource_limits(self):
        b = plan(
            "batch",
            "--slice",
            self.path,
            "--per-plate",
            8,
            "--quantity",
            79,
            "--hours",
            9,
            "--available-g",
            120,
            "--stock",
            "2=20",
        )["budget"]
        self.assertEqual((b["plates"], b["extra"], b["grams"], b["seconds"]), (10, 1, 116.8, 38990))
        self.assertEqual(b["by_filament"][1], dict(filament=2, colour="#A83845", grams=28.3))
        self.assertIn("short by 8.30", " ".join(b["warnings"]))
        self.assertIn("exceeds", " ".join(b["warnings"]))

    def test_plate_selection(self):
        archive = self.path.with_suffix(".3mf")
        with zipfile.ZipFile(archive, "w") as f:
            f.writestr("Metadata/plate_2.gcode", plate())
        b = plan("batch", "--slice", archive, "--plate", 2)["budget"]
        self.assertEqual(b["plate"], 2)
        self.assertEqual(b["grams"], 11.68)
        command(ROOT / "printmax", "plan", "batch", "--slice", archive, code=2)
        command(ROOT / "printmax", "plan", "batch", "--slice", self.path, "--plate", 2, code=2)

    def test_incomplete_slice(self):
        for data in [
            "",
            plate("nan"),
            plate("-1,4"),
            plate(time="about 9h"),
            plate().replace("M83", "G20"),
            plate() + "; total filament weight [g] : 1\n",
        ]:
            self.path.write_text(data)
            b = plan("signs", "--slice", self.path, code=1)["budget"]
            self.assertEqual(b["status"], "unassessed")
            self.assertNotIn("grams", b)

    def test_unmatched_colours(self):
        self.path.write_text(plate("11.68"))
        b = plan("signs", "--slice", self.path)["budget"]
        self.assertFalse(b["by_filament"])
        self.assertIn("unassessed", " ".join(b["warnings"]))


class Trials(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.env = dict(os.environ, PRINTMAX_HOME=d.name)
        self.path = Path(d.name) / "private-project.gcode"
        self.file = Path(d.name) / "trials.json"
        self.data = (
            plate()
            + """; printer_settings_id = Test A1
; filament_type = PLA;PLA
; layer_height = 0.2
; nozzle_diameter = 0.4
; curr_bed_type = PEI
"""
        )
        self.path.write_text(self.data)
        self.setup = ["--slice", self.path, "--setup", "vertical lot 2"]
        self.record = ["--result", "mixed", "--note", "second sample fits after cooling"]

    def trial(self, *args):
        return json.loads(command(ROOT / "printmax", "trial", *args, env=self.env))

    def test_lookup(self):
        self.assertEqual(self.trial()["cases"], [])
        self.trial("Disc", *self.setup, *self.record)
        self.assertNotIn(self.path.name, self.file.read_text())
        self.assertEqual(self.trial()["cases"], ["disc"])
        self.assertEqual(self.trial("disc")["observations"][0]["comparison"], "context missing")
        self.assertEqual(
            self.trial("disc", *self.setup)["observations"][0]["comparison"], "same G-code and declared setup"
        )
        self.path.write_text(self.data + "; other part\n")
        self.assertIn("different G-code", self.trial("disc", *self.setup)["observations"][0]["comparison"])
        self.path.write_text(self.data.replace("S190", "S220"))
        self.assertIn("changed", self.trial("disc", *self.setup)["observations"][0]["comparison"])

    def test_physical_setup_and_history(self):
        self.trial("disc", *self.setup, *self.record)
        self.trial("disc", *self.setup, "--result", "fail", "--note", "split after cooling")
        results = self.trial("disc", "--slice", self.path, "--setup", "other lot")["observations"]
        self.assertEqual([r["result"] for r in results], ["fail", "mixed"])
        self.assertTrue(all("changed" in r["comparison"] for r in results))

    def test_no_assumed_result(self):
        for args in [self.record, self.setup + ["--result", "pass"], self.setup + ["--note", "a comment"]]:
            command(ROOT / "printmax", "trial", "disc", *args, env=self.env, code=1)
        self.path.write_text(plate())
        command(ROOT / "printmax", "trial", "disc", *self.setup, *self.record, env=self.env, code=1)
        self.assertFalse(self.file.exists())


class Gauge(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "trial.stl"
        self.args = [ROOT / "printmax", "gauge", "--out", self.path, "--diameter", 6, "--depth", 2, "--json"]

    def check_mesh(self, floor):
        info = json.loads(command(*self.args, "--floor", floor))
        raw = self.path.read_bytes()
        if floor:
            self.assertEqual(raw, (ROOT / "examples/disc-trial.stl").read_bytes())
            self.assertEqual(info, json.loads((ROOT / "examples/disc-trial.json").read_text()))
        edges = collections.Counter()
        verts = set()
        count = struct.unpack_from("<I", raw, 80)[0]
        self.assertEqual(len(raw), 84 + count * 50)
        for n in range(count):
            rec = struct.unpack_from("<12fH", raw, 84 + n * 50)
            a, b, c = rec[3:6], rec[6:9], rec[9:12]
            self.assertAlmostEqual(math.hypot(*rec[:3]), 1, places=5)
            verts.update((a, b, c))
            edges.update([(a, b), (b, c), (c, a)])
        self.assertTrue(all(v == 1 and edges[b, a] == 1 for (a, b), v in edges.items()))
        self.assertEqual(len(verts) - len(edges) // 2 + count, 2 if floor else -6)
        self.assertEqual(sorted(set(v[2] for v in verts)), [0, 1, 3] if floor else [0, 2])
        self.assertEqual([m["diameter_mm"] for m in info["from_pointed_end"]], [5.9, 6, 6.1, 6.2])
        for m in info["from_pointed_end"]:
            for z in (floor, floor + 2):
                ring = [
                    a
                    for a in verts
                    if a[2] == z
                    and abs(math.dist(a[:2], (m["x_mm"], m["y_mm"])) - m["diameter_mm"] / 2) < 0.00001
                ]
                self.assertEqual(len(ring), 128)

    def test_blind(self):
        self.check_mesh(1)

    def test_through(self):
        self.check_mesh(0)

    def test_no_overwrite(self):
        self.path.write_text("user data")
        command(*self.args, code=2)
        self.assertEqual(self.path.read_text(), "user data")

    def test_invalid_sizes(self):
        for arg in [
            "--offsets=0,0",
            "--offsets=-6,0",
            "--offsets=1,0",
            "--wall=nan",
            "--floor=-1",
            "--depth=0",
        ]:
            command(*self.args, arg, code=2)
            self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
