import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

EDIT = Path(__file__).resolve().parents[1] / "skills/print-edit/scripts/printedit.py"


def cube(lo, hi, invert=False):
    verts = [tuple(hi if n & (1 << k) else lo for k in range(3)) for n in range(8)]
    for a, b, c, d in [(0, 2, 3, 1), (4, 5, 7, 6), (0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3)]:
        for tri in ((a, b, c), (a, c, d)):
            yield struct.pack(
                "<12fH", 0, 0, 0, *(v for i in (tri[::-1] if invert else tri) for v in verts[i]), 0
            )


@unittest.skipUnless(
    shutil.which("blender") or Path("/Applications/Blender.app").exists(), "requires Blender"
)
class Void(unittest.TestCase):
    def check(self, *shells):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name) / "model.stl"
        faces = [face for shell in shells for face in shell]
        self.file.write_bytes(bytes(80) + struct.pack("<I", len(faces)) + b"".join(faces))
        p = subprocess.run(
            [sys.executable, "-B", EDIT, "check", self.file, "--json"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertIn(p.returncode, [0, 2], p.stderr + p.stdout[:500])
        return json.loads(p.stdout)["summary"]

    def test_printmax_repair_copy(self):
        self.check(cube(0, 10, True))
        original = self.file.read_bytes()
        output = self.file.with_name("fixed.stl")
        command = [sys.executable, "-B", EDIT.parents[3] / "printmax"]
        repair = command + ["repair", self.file, output, "--fix-normals"]
        r = subprocess.run(repair, capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.file.read_bytes(), original)
        info = subprocess.run(command + ["check", output, "--json"], capture_output=True, timeout=60)
        summary = json.loads(info.stdout)["summary"]
        self.assertEqual(summary["inverted_shells"], 0)
        self.assertAlmostEqual(summary["volume_mm3"], 1000, places=2)
        self.assertNotEqual(subprocess.run(repair, capture_output=True, timeout=60).returncode, 0)

    def test_magnet(self):
        s = self.check(cube(0, 20), cube(5, 15, True))
        self.assertEqual(
            (s["enclosed_cavities"], s["inverted_shells"], s["floating_shells"], s["volume_mm3"]),
            (1, 0, 0, 7000),
        )
        data = self.file.read_bytes()
        output = self.file.with_name("fixed.stl")
        for flag in ("--fix-all", "--fix-normals"):
            p = subprocess.run(
                [sys.executable, "-B", EDIT, "repair", self.file, output, flag],
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("Nested or uncertain", p.stdout + p.stderr)
            self.assertFalse(output.exists())
            self.assertEqual(self.file.read_bytes(), data)

    def test_bad_inner(self):
        self.assertEqual(self.check(cube(0, 20), cube(5, 15))["inverted_shells"], 1)

    def test_disjoint(self):
        self.assertEqual(self.check(cube(0, 20), cube(25, 35, True))["inverted_shells"], 1)

    def test_depth_two(self):
        s = self.check(cube(0, 20), cube(5, 15, True), cube(7, 13))
        self.assertEqual((s["nested_shells"], s["inverted_shells"], s["volume_mm3"]), (2, 0, 7216))

    def test_touch(self):
        s = self.check(cube(0, 20), cube(5, 20, True))
        self.assertTrue(s["uncertain_nesting"])
        self.assertFalse(s["manifold"])
