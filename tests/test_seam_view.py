import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/print-send/scripts"))
import seam_view


def loop(points, speed=100, feature="Outer wall"):
    (x, y), *rest = points
    rows = [f"G1 X{x} Y{y} F30000", f"; FEATURE: {feature}", "G1 E.8 F1800", f"G1 F{speed * 60}"]
    return rows + [f"G1 X{a} Y{b} E1" for a, b in rest] + [f"G1 X{x} Y{y} E1", "G1 E-.8 F1800"]


def square(x, y, size):
    return [(x, y), (x + size, y), (x + size, y + size), (x, y + size)]


def turn(points, n):
    return points[n:] + points[:n]


def gcode(layers):
    rows = ["; seam_position = aligned", "G90", "M83"]
    for i, body in enumerate(layers, 1):
        z = round(i * .2, 3)
        rows += ["; CHANGE_LAYER", f"; Z_HEIGHT: {z}", f"G1 Z{z + .4:g} F1200", "; OBJECT_ID: 7",
                 "; LINE_WIDTH: 0.42", f"G1 Z{z}", *body]
    return "\n".join(rows) + "\n"


class SeamView(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def analyze(self, layers):
        path = self.root / "a.gcode"
        path.write_text(layers if isinstance(layers, str) else gcode(layers))
        return seam_view.analyze(path, 1)

    def test_starts_and_sides(self):
        mids = [(50, 0), (100, 50), (50, 100), (0, 50)]
        ring = [(0, 0), (50, 0), (100, 0), (100, 50), (100, 100), (50, 100), (0, 100), (0, 50)]
        data = self.analyze([loop(turn(ring, ring.index(p))) for p in mids])
        self.assertEqual(data["starts"], [[*p, z] for p, z in zip(mids, (.2, .4, .6, .8))])
        self.assertEqual(data["sides"], dict(front=1, back=1, left=1, right=1))
        self.assertEqual(data["errors"], [])
        self.assertTrue(all(d["closed"] and not d["hole"] for d in data["start_details"]))
        json.dumps(data, allow_nan=False)

    def test_hole_and_other_features(self):
        data = self.analyze([loop(square(0, 0, 40)) + loop(square(10, 10, 5)) + loop(square(1, 1, 38), feature="Inner wall")])
        self.assertEqual([d["hole"] for d in data["start_details"]], [False, True])

    def test_overhang_is_part_of_the_same_loop(self):
        body = ["G1 X0 Y0 F30000", "; FEATURE: Overhang wall", "G1 F1200", "G1 X20 Y0 E1", "; FEATURE: Outer wall",
                "G1 F9000", "G1 X20 Y20 E1", "G1 X0 Y20 E1", "G1 X0 Y0 E1"]
        data = self.analyze([body + loop(square(5, 5, 3), feature="Overhang wall")])
        self.assertEqual(data["starts"], [[0, 0, .2]])
        self.assertEqual(data["overhang_only_runs"], 1)
        [change] = data["speed_changes"]
        self.assertEqual((change["at"], change["from_mm_s"], change["to_mm_s"]), ([20, 0, .2], 20, 150))

    def test_opening_band_needs_shape_and_process_change(self):
        solid = loop(square(0, 0, 40), 200)
        split = lambda speed: loop([(0, 0), (15, 0), (15, 40), (0, 40)], speed) + loop([(25, 0), (40, 0), (40, 40), (25, 40)], speed)
        data = self.analyze([solid] * 6 + [split(80)] * 6)
        self.assertEqual([b["layer"] for b in data["bands"]], [7])
        self.assertIn("Z 1.4 mm", data["risks"][0])
        self.assertEqual(self.analyze([solid] * 12)["risks"], [])
        # A first-layer speed change alone is normal.
        self.assertEqual(self.analyze([loop(square(0, 0, 40), 30)] + [solid] * 5)["risks"], [])

    def test_arc_and_scarf(self):
        circle = ["G1 X20 Y10 F30000", "; FEATURE: Outer wall", "G1 F6000", "G3 X0 Y10 I-10 J0 E1", "G3 X20 Y10 I10 J0 E1"]
        scarf = ["G1 X0 Y0 F30000", "G1 Z.22", "; FEATURE: Outer wall", "G1 F6000", "G1 X5 Y0 Z.3 E.1", "G1 X10 Y0 Z.4 E.2",
                 "G1 X30 Y0 E1", "G1 X30 Y30 E1", "G1 X0 Y30 E1", "G1 X0 Y0 E1", "G1 X10 Y0 E.1"]
        data = self.analyze([circle, scarf])
        self.assertEqual(data["starts"], [[20, 10, .2], [0, 0, .22]])
        self.assertTrue(all(d["closed"] for d in data["start_details"]))
        self.assertAlmostEqual(data["start_details"][0]["length_mm"], 62.83, delta=.1)

    def test_archive_plate_and_failures(self):
        path = self.root / "a.gcode.3mf"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("Metadata/plate_2.gcode", gcode([loop(square(0, 0, 10))]))
        self.assertEqual(len(seam_view.analyze(path, 2)["starts"]), 1)
        with self.assertRaises(ValueError):
            seam_view.analyze(path, 1)
        empty = self.analyze("; nothing\n")
        self.assertEqual(empty["errors"], ["no-outer-walls"])
        self.assertIn("<html", seam_view.render(empty))

    def test_render_is_offline_and_escaped(self):
        data = self.analyze([loop(square(0, 0, 10))])
        data["risks"] = ["</script><script>alert(1)</script>"]
        page = seam_view.render(data)
        self.assertNotIn("alert(1)</script>", page)
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        # Browser globals such as window.top cannot be redeclared by a script.
        self.assertNotRegex(page, r"(?:const|let) (?:top|window|document|location)\b")
        blob = page.split('type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(blob), data)


if __name__ == "__main__":
    unittest.main()
