import json
import unittest

import test_printmax as fixture
import cosmetic


class Cosmetic(unittest.TestCase):
    call = fixture.Max.call
    store = fixture.Max.store
    approval = fixture.Max.approval

    def setUp(self):
        fixture.Max.setUp(self)
        for path in (self.gui, self.cli):
            path.write_text(path.read_text().replace("G0 X0 Y0", "G0 X0 Y0 F3600"))

    def test_finish_sticks_to_retry_and_slice(self):
        first = self.call(*self.before, "--feature", "finish", rc=2)
        self.assertIn("show-faces-required", first["issues"])
        retry = self.call(*self.before, rc=2)
        self.assertIn("surface-review-required", retry["issues"])
        faces = ["--show-face", "front", "--show-face", "back"]
        checked = self.call(*self.before, *faces, rc=2)
        self.assertTrue(any("quarter turn" in s for s in checked["cosmetic"]["advice"]))
        review = ["--review-key", checked["self_review"]["key"], "--surface-review",
                  "Wall starts on side, inspected speed changes", "--geometry", "checked",
                  "--function", "checked"]
        final = self.call(*self.before, *faces, *review)
        self.assertTrue(final["cosmetic"]["review"])
        self.assertTrue(self.approval(final["job"]["id"]))
        for path in (self.gui, self.cli):
            path.write_text(path.read_text() + "; changed\n")
        changed = self.call(*self.before, *faces, *review, rc=2)
        self.assertIn("surface-review-required", changed["issues"])

    def test_vase_and_physical_review(self):
        args = [*self.before, "--intent", "Vase with smile and frown"]
        result = self.call(*args, rc=2)
        self.assertEqual(result["cosmetic"]["show_faces"], ["back", "front"])
        job = json.loads((self.root / "jobs.json").read_text())[0]
        job.update(state="finished")
        fixture.save(self.root / "jobs.json", [job])
        fixture.save(self.root / "physical-reviews.json", {job["id"]: [
            dict(checks=dict(finish="pass"), note="cooled", at="today")]})
        again = self.call(*args, rc=2)
        self.assertEqual(again["cosmetic"]["physical_feedback"]["result"], "pass")
        other = self.call(*args, "--setup", "different spool", rc=2)
        self.assertNotIn("physical_feedback", other["cosmetic"])

    def test_compare(self):
        out = self.root / "review.html"
        self.cli.write_text(fixture.plate(duration="12m", grams=2))
        args = ["finish-check", "--file", self.gui, "--standard", self.cli, "--out", out]
        result = self.call(*args)
        self.assertEqual(result["delta"], dict(seconds=178, grams=.29))
        self.assertTrue(out.stat().st_size)
        self.call(*args, rc=1)

    def test_unverified_scarf_and_speed(self):
        data = dict(starts=[], sides={}, risks=[])
        gui = dict(settings=dict(outer_wall_speed=["200"], seam_slope_type=["external"]))
        result = cosmetic.describe(data, gui, ["back"])
        self.assertTrue(any("60 mm/s" in r for r in result["risks"]))
        self.assertTrue(any("rising" in r for r in result["risks"]))
