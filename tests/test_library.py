import argparse
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/print-send/scripts"))
import shop
import workbench


class Samples(unittest.TestCase):
    def cli(self, *args):
        p = argparse.ArgumentParser()
        workbench.configure(p.add_subparsers(dest="cmd"))
        return workbench.run(p.parse_args(args))

    def test_library(self):
        models = self.cli("library")["models"]
        self.assertEqual(len(models), 21)
        for k in models:
            self.assertTrue(self.cli("library", k)["files"])
        self.assertIn("colour.3mf", self.cli("library", "verified-colour")["files"][-1])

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
        db = {"printers": {k: dict(since=0, interval=10, hourly=i) for i, k in enumerate("abc")}}
        machines = [dict(printer=k, review=[] if k != "c" else ["Too large"]) for k in "abc"]
        self.assertEqual(shop.distribute(machines, db, 5, 3600, [])["plates"], {"a": 3, "b": 2})
        self.assertEqual(shop.distribute(machines, db, 5, 3600, ["stock"])["status"], "hold")
        self.assertEqual(shop.distribute(machines, db, 20, 3600, [])["unassigned"], 2)
        db["printers"]["a"]["since"] = 9
        self.assertEqual(shop.distribute(machines, db, 5, 3600, [])["plates"], {"b": 5})
