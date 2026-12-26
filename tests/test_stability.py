import unittest
from pathlib import Path

import test_printmax as base
import footprints


class Stability(unittest.TestCase):
    setUp = base.Max.setUp
    call = base.Max.call
    store = base.Max.store

    def test_tall_review_is_bound_to_actual_slice(self):
        text = base.plate(150)
        for path in (self.gui, self.cli):
            path.write_text(text)
        report = self.call(*self.before, rc=2)
        self.assertIn("stability-review-required", report["issues"])
        job = report["job"]["id"]
        held = self.call(
            "preview",
            job,
            "--gui",
            self.gui,
            "--item",
            "tower=1",
            "--leveling",
            "on",
            "--flow-cal",
            "auto",
            "--bed-temp",
            "60",
            rc=2,
        )
        self.assertIsNone(held["approval"])
        self.assertIn("Check stability", Path(held["visual"]).read_text())
        review = [
            "--review-key",
            report["self_review"]["key"],
            "--geometry",
            "Five mm base",
            "--function",
            "No moving gaps",
        ]
        self.assertIn(
            "stability-review-required",
            self.call(*self.before, *review, rc=2)["issues"],
        )
        review += ["--stability-review", "Verified external tabs and orientation"]
        self.call(*self.before, *review)
        self.gui.write_text(text + "; changed export\n")
        self.assertIn(
            "stability-review-required",
            self.call(*self.before, *review, rc=2)["issues"],
        )

    def test_wide_brim_and_second_object_do_not_hide_narrow_base(self):
        p = footprints.Paths()
        p.heights = {"1": 200, "2": 10}
        p.groups = [
            (("Outer wall", "1"), [(0, 0), (124, 0), (124, 40), (0, 40)]),
            (("Outer wall", "2"), [(0, 100), (120, 200)]),
            (("Brim", "2"), [(-10, -10), (134, 50)]),
        ]
        (risk,) = p.stability(base.MACHINE)
        self.assertEqual(risk["height_to_base"], 5)
        self.assertTrue(risk["turn_90"])
        self.assertFalse(risk["brim_paths"])
        p.groups.append((("Brim", "1"), [(-10, -10), (134, 50)]))
        (risk,) = p.stability(base.MACHINE)
        self.assertTrue(risk["brim_paths"])
        self.assertEqual(risk["height_to_base"], 5)
        self.assertFalse(p.stability("Bambu Lab X1 Carbon 0.4 nozzle")[0]["turn_90"])
        p.groups[0] = (("Outer wall", "1"), [(0, 0), (40, 0), (40, 124), (0, 124)])
        self.assertFalse(p.stability(base.MACHINE)[0]["turn_90"])
