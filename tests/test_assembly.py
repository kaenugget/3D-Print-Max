import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/print-assembly/scripts"))
import assembly


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        self.model = json.loads((assembly.ROOT / "lamp.json").read_text())
        self.parts = self.model["parts"]
        self.pair = self.model["magnets"][0]

    def issues(self):
        return " ".join(assembly.review(self.model)["holds"])

    def test_demo(self):
        result = assembly.review(self.model)
        self.assertEqual(len(result["holds"]), 2)
        self.assertEqual([b["count"] for b in result["bom"]], [1,1,1,2,1])
        self.model.pop("lighting")
        self.assertEqual(self.issues(), "")

    def test_mid_path_only(self):
        self.parts[1]["offset"] = [100,0,0]
        self.assertIn("blocks insertion", self.issues())
        self.assertNotIn("overlaps", self.issues())

    def test_seat_and_driver(self):
        self.parts[1]["boxes"][0][2] = 5
        self.parts[1]["item"] = "M4 screw"
        self.assertIn("overlaps", self.issues())
        self.assertIn("supply", self.issues())
        self.parts[1]["tool"] = [-35,-5,10,0,5,50]
        self.assertIn("blocks tool", self.issues())

    def test_magnets(self):
        self.parts[4]["pole"] = "N"
        self.parts[4]["boxes"][0][2] += 1
        self.assertIn("repel", self.issues())
        self.assertIn("gap", self.issues())

    def test_pocket(self):
        self.pair.update(mount="pocket", pockets={
            "Base magnet":[-4,-29,13,4,-21,17],
            "Cover magnet":[-2,-29,15,4,-21,19]})
        self.assertIn("Cover magnet · tight", self.issues())
        self.assertNotIn("Base magnet · tight", self.issues())

    def test_reject_diagonal(self):
        self.parts[2]["offset"][0] = 2
        with self.assertRaises(ValueError):
            self.issues()

    def test_unsupported_motion(self):
        self.parts[1]["rotation"] = 90
        with self.assertRaises(ValueError):
            self.issues()

    def test_missing_pair(self):
        self.model.pop("magnets")
        self.assertIn("pair unverified", self.issues())

    def test_invalid_dimensions(self):
        self.parts[1]["boxes"][0][0] = float("nan")
        with self.assertRaises(ValueError):
            self.issues()
