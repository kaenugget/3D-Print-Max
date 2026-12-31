"""Synthetic Studio paths only. No third-party models or printer access."""
from pathlib import Path
from unittest.mock import patch
import tempfile
import unittest

import test_support_review as fixtures
from test_support_review import line, code, LOCAL, FIXED
import alert_help
import print_card
import slices
import support_review


def mouth(gap):
    floor = "".join(line(-6, j*.4, 6, j*.4) for j in range(-15,16))
    box = line(-6,-6,-6,6) + line(-6,6,6,6) + line(-6,-6,6,-6)
    opening = line(6,-6,6,-gap/2) + line(6,gap/2,6,6)
    return code((.2, floor), *((i/5, box+opening+line(-.5,0,.5,0,"Support"))
                               for i in range(2, 31)), (6.2, floor))


class Removal(unittest.TestCase):
    def scan(self, text):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d)/"trial.gcode"
            file.write_text(text)
            return slices.inspect(file, foundations=True)["foundations"]

    def test_closed_narrow_and_open(self):
        for gap in (0, 1, 3.6, 10):
            with self.subTest(gap=gap):
                access = self.scan(mouth(gap))["removal"]
                self.assertFalse(access["partial"])
                self.assertEqual(access["samples"], 29)
                if gap <= 1:
                    self.assertEqual(access["blocked"], 29)
                elif gap == 3.6:
                    self.assertGreater(access["tight"], 0)
                else:
                    self.assertLess(access["blocked"], 29)
                    self.assertLess(access["tight"], 29)

    def test_projection_and_locations(self):
        check = self.scan(mouth(1))
        review = [dict(check=check)]
        self.assertIn("No straight 2 mm", support_review.removal_html(check))
        player = print_card.player(([[0,.2],[9,.4]],bytes(18)),1,review)
        self.assertIn("Blocked access",player)
        self.assertIn("No straight 2 mm",player)

    def test_interface_material_and_routing(self):
        source = FIXED.replace("filament_type = PLA","filament_type = PLA;PETG")
        source = source.replace(LOCAL,"T1\n"+LOCAL+"T0\n")
        check = self.scan(source+"; support_interface_filament = 2\n")
        self.assertEqual(check["removal"]["tools"]["interface"], {"1":"PETG"})
        self.assertTrue(check["removal"]["review"])
        self.assertEqual(check["removal"]["tool_changes"],2)
        self.assertFalse(check["removal"]["conflicts"])
        wrong = self.scan(source+"; support_interface_filament = 1\n")
        self.assertIn("support-tool-mismatch",wrong["holds"])

    def test_unknown_is_held(self):
        with patch("removal.MAX_PROBES", 1):
            check = self.scan(mouth(1))
        self.assertIn("removal-budget", check["unassessed"])
        self.assertIn("support-unassessed",check["holds"])

    def test_near_thin_feature(self):
        check = self.scan(FIXED.replace(LOCAL, LOCAL+line(3.5,-1,3.5,1)))
        self.assertIn("thin-neighbor",check["removal"]["examples"])

    def test_ams_help(self):
        help = alert_help.explain("Bambu Lab P1S","AMS buffer PTFE switch")
        self.assertIn("Do not force", " ".join(help["steps"]))


class Review(unittest.TestCase):
    setUp = fixtures.Gate.setUp
    call = fixtures.Gate.call
    store = fixtures.Gate.store
    show = fixtures.Gate.show

    def test_mouth_requires_review_and_rebind(self):
        for path in (self.gui,self.cli):
            path.write_text(FIXED)
        args = [*self.before,"--intent","dragon mouth"]
        report = self.call(*args, rc=2)
        self.assertIn("support-removal-review-required", report["issues"])
        self.assertIsNone(self.show(report["job"]["id"],rc=2)["approval"])
        notes = ["--geometry","Open underside","--function","Display only",
                 "--removal-review","Single PLA tool, pull down via exposed underside, avoid teeth",
                 "--review-key",report["self_review"]["key"]]
        ok = self.call(*args,*notes)
        self.assertIn("supports",[t["feature"] for t in ok["test_plan"]["tests"]])
        self.gui.write_text(FIXED+"; changed\n")
        self.assertIn("support-removal-review-required",self.call(*args,*notes,rc=2)["issues"])

    reserve = fixtures.Gate.reserve
    produce = fixtures.workflow.ReviewFlow.produce

    def test_prior_physical_failure_and_correction(self):
        for path in (self.gui, self.cli):
            path.write_text(FIXED)
        key = self.call(*self.before)["job"]["id"]
        self.produce(key)
        self.call("review", key, "--check", "supports=fail", "--note", "trapped")
        failed = self.call(*self.before, rc=2)
        self.assertIn("support-removal-review-required", failed["issues"])
        self.assertEqual(key, failed["self_review"]["previous_support_issue"])
        self.call("review", key, "--check", "supports=pass", "--note", "corrected after cooling")
        self.assertNotIn("support-removal-review-required", self.call(*self.before)["issues"])

    def test_compare_local_blocker_preserves_hold(self):
        self.gui.write_text(mouth(1))
        self.cli.write_text(fixtures.BAD)
        result = self.call("support-check", self.gui, "--compare", self.cli, rc=2)
        self.assertEqual(result["comparison"][0]["blocked"], 29)
        self.assertIn("floating-island", result["comparison"][1]["backing_holds"])
        self.assertIn("support-removal-review-required", result["holds"])
