"""Offline support receipts, physical-location regressions and the public send gate."""

import json
import math
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/print-send/scripts")
)

import correction
import foundations
import slices
import support_review
import test_owner_workflow as workflow
import test_printmax as base


def line(x, y, u, v, feature="Outer wall"):
    return f"; FEATURE: {feature}\n; LINE_WIDTH: 0.4\nG0 X{x} Y{y}\nG1 X{u} Y{v} E1\n"


def code(*layers):
    header = base.plate(len(layers)).split("; CHANGE_LAYER")[0]
    return (
        header
        + "; support_top_z_distance = 0.2\n; support_bottom_z_distance = 0.2\n"
        + "".join(f"; CHANGE_LAYER\n; Z_HEIGHT: {z}\n{moves}" for z, moves in layers)
    )


LEFT = line(0, -1, 0, 1)
RIGHT = line(5, -1, 5, 1)
SIDE = LEFT + RIGHT
LIP = line(1, 0, 4, 0, "Overhang wall")
ELSEWHERE = line(8, 0, 10, 0, "Support")
LOCAL = line(1, 0, 4, 0, "Support interface")
BAD = code((0.2, SIDE + ELSEWHERE), (0.4, SIDE + ELSEWHERE), (0.6, SIDE + LIP))
FIXED = code((0.2, SIDE + LOCAL), (0.4, SIDE), (0.6, SIDE + LIP))


class Locations(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.f = Path(folder.name) / "trial.gcode"

    def scan(self, text):
        self.f.write_text(text)
        return slices.inspect(self.f, foundations=True)["foundations"]

    def test_unrelated_support_is_not_a_pass(self):
        result = self.scan(BAD)
        self.assertEqual(result["support_layers"], 2)
        self.assertIn("floating-island", result["holds"])
        e = result["examples"]["floating-island"][0]
        self.assertEqual((e["layer"], e["z_mm"], e["xy_mm"]), (3, 0.6, [2.5, 0]))
        self.assertTrue(e["view_png"].startswith("iVBOR"))
        self.assertNotIn("view_png", json.dumps(support_review.summary(result)))

    def test_support_at_correct_location_and_air_gap(self):
        result = self.scan(FIXED)
        self.assertEqual(result["holds"], [])
        self.assertEqual(result["counts"]["on-support"], 1)
        self.assertIn(
            "floating-island",
            self.scan(FIXED.replace("top_z_distance = 0.2", "top_z_distance = 0.1"))[
                "holds"
            ],
        )
        self.assertIn(
            "support-unassessed",
            self.scan(FIXED.replace("top_z_distance = 0.2", "top_z_distance = nan"))[
                "holds"
            ],
        )

    def test_nozzle_and_independent_support_schedule(self):
        result = self.scan(
            code(
                (0.2, SIDE + LOCAL),
                (0.31, LOCAL),
                (0.4, SIDE),
                (0.51, ELSEWHERE),
                (0.6, SIDE + LIP),
            ).replace("diameter = 0.4", "diameter = 0.2")
        )
        self.assertEqual(result["layers_checked"], 5)
        self.assertEqual(result["model_layers"], 3)
        self.assertLess(result["grid_mm"], 0.1)
        self.assertEqual(result["counts"]["on-support"], 1)
        self.assertIn("floating-support", result["holds"])

    def test_not_anchored_by_high_support_and_stale_support(self):
        for layers in [
            ((0.2, SIDE + LOCAL), (0.4, SIDE), (0.6, SIDE), (0.8, SIDE + LIP)),
            ((0.2, SIDE), (0.4, SIDE), (0.53, LOCAL), (0.6, SIDE + LIP)),
        ]:
            with self.subTest(layers=layers):
                self.assertIn("floating-island", self.scan(code(*layers))["holds"])

    def test_partial_support_requires_review(self):
        result = self.scan(
            code((0.2, SIDE + line(0.91, 0, 0.95, 0, "Support")), (0.4, SIDE + LIP))
        )
        self.assertIn("partial-support", result["holds"])

    def test_bridge_checks_both_sides_and_length(self):
        for anchors, expected in [
            (LEFT, (True, False)),
            (RIGHT, (False, True)),
            (ELSEWHERE, (False, False)),
        ]:
            r = self.scan(code((0.2, anchors), (0.4, line(0, 0, 5, 0, "Bridge"))))
            e = r["examples"]["unanchored-bridge"][0]
            self.assertEqual((e["start_anchor"], e["end_anchor"]), expected)
        self.assertEqual(
            self.scan(code((0.2, SIDE), (0.4, line(0, 0, 5, 0, "Bridge"))))["holds"], []
        )
        r = self.scan(
            code((0.2, LEFT + line(20, -1, 20, 1)), (0.4, line(0, 0, 20, 0, "Bridge")))
        )
        self.assertIn("long-bridge", r["holds"])
        self.assertGreater(r["longest_span_mm"], 19)

    def test_wall_centre_over_air(self):
        result = self.scan(code((0.2, line(1, 1, 5, 1)), (0.4, line(1, 1.3, 5, 1.3))))
        self.assertTrue(result["finish_review"])
        self.assertIn("edge-contact", result["counts"])

    def test_curve_and_new_island_on_an_existing_object(self):
        shape = line(0, 0, 2.5, 3, "Bridge") + "G1 X5 Y0 E.3\n"
        self.assertIn(
            "curved-span", self.scan(code((0.2, SIDE), (0.4, shape)))["holds"]
        )
        arced = line(0, 0, 1, 0) + "G0 X10 Y5\nG3 X12 Y5 I1 J0 E1\n"
        self.assertIn(
            "floating-island", self.scan(code((0.2, SIDE), (0.4, arced)))["holds"]
        )

    def test_cannot_hide_risk_in_a_wall_or_open_bridge(self):
        self.assertIn(
            "unsupported-overhang",
            self.scan(code((0.2, LEFT), (0.4, line(0, 0, 5, 0))))["holds"],
        )
        for label in ("Sparse infill", "Inner wall", "Gap infill", "Top surface"):
            self.assertIn(
                "floating-island",
                self.scan(code((0.2, LEFT), (0.4, LEFT + line(2, 2, 3, 2, label))))[
                    "holds"
                ],
            )

    def test_arcs_and_unassessed_input(self):
        arc = (
            "; FEATURE: Outer wall\n; LINE_WIDTH: 0.4\nG0 X10 Y5\nG2 X12 Y5 I1 J0 E1\n"
        )
        self.assertFalse(self.scan(code((0.2, arc), (0.4, arc)))["holds"])
        for bad in (arc.replace("I1 J0", "R2"), arc.replace("0.4", "0"), "G18\n" + arc):
            self.assertIn(
                "support-unassessed", self.scan(code((0.2, LEFT), (0.4, bad)))["holds"]
            )
        for z in (0.2, 0.1, 2):
            self.assertIn(
                "support-unassessed", self.scan(code((0.2, SIDE), (z, SIDE)))["holds"]
            )

    def test_isolated_plate_extraction(self):
        path = self.f.with_suffix(".3mf")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("Metadata/plate_1.gcode", FIXED)
            archive.writestr("Metadata/plate_2.gcode", BAD)
        self.assertIn(
            "floating-island",
            slices.inspect(path, 2, foundations=True)["foundations"]["holds"],
        )
        self.assertFalse(
            slices.inspect(path, 1, foundations=True)["foundations"]["holds"]
        )

    def test_gap_with_same_xy_after_travel_is_two_bridges(self):
        moves = line(0, 0, 2, 0, "Bridge") + "G0 X2 Y1\nG0 X2 Y0\nG1 X5 Y0 E1\n"
        result = self.scan(code((0.2, SIDE), (0.4, moves)))
        self.assertEqual(result["counts"]["unanchored-bridge"], 2)

    def test_orphan_support_does_not_clear_plate(self):
        r = self.scan(code((0.2, SIDE), (0.4, SIDE + LOCAL), (0.6, SIDE + LIP)))
        self.assertIn("floating-support", r["holds"])
        self.assertEqual(r["counts"]["on-support"], 1)

    def test_missing_support_evidence_and_wrong_units(self):
        for broken in (
            FIXED.replace("M83", "G20\nM83"),
            FIXED.replace("X0 Y1 E1", "X0 Y1 Ebad"),
            FIXED.replace("; nozzle_diameter = 0.4", ""),
        ):
            self.assertIn("support-unassessed", self.scan(broken)["holds"])

    def test_raster_matches_round_caps(self):
        for a, b in [
            ((2, 3), (8, 6)),
            ((5, 8), (7, 2)),
            ((1, 1), (1, 1)),
            ((4, 2), (1, 2)),
        ]:
            rows = {}
            foundations.bead(rows, a, b, 0.235, 10)
            dx, dy = b[0] - a[0], b[1] - a[1]
            for i in range(90):
                for j in range(90):
                    u, v = i / 10 - a[0], j / 10 - a[1]
                    t = max(0, min(1, (dx * u + dy * v) / max(0.01, dx * dx + dy * dy)))
                    self.assertEqual(
                        math.hypot(u - dx * t, v - dy * t) < 0.235,
                        bool(rows.get(j, 0) & 1 << (i + foundations.ORIGIN)),
                    )


class Gate(unittest.TestCase):
    setUp = base.Max.setUp
    call = base.Max.call
    store = base.Max.store
    show = workflow.ReviewFlow.show
    reserve = workflow.ReviewFlow.reserve

    def test_short_lip_requires_bound_finish_review(self):
        for f in self.gui, self.cli:
            f.write_text(code((0.2, line(10, 9, 10, 11) + line(15, 9, 15, 11)),
                              (0.4, line(10, 10, 15, 10, "Bridge"))))
        report = self.call(*self.before, rc=2)
        self.assertIn("bridge-finish-review-required", report["issues"])
        shown = self.show(report["job"]["id"], rc=2)
        page = Path(shown["visual"]).read_text()
        self.assertIn("Inspect a marked example", page)
        self.assertIn("segment_mm", page)
        self.assertFalse(shown["approval"])
        args = ["--geometry", "Lip", "--function", "Hidden shoulder", "--bridge-review",
                "Layer 2 underside verified against cooled coupon", "--review-key", report["self_review"]["key"]]
        self.call(*self.before, *args)
        self.gui.write_text(self.gui.read_text() + "; changed\n")
        self.assertIn("bridge-finish-review-required", self.call(*self.before, *args, rc=2)["issues"])

    def test_whole_send_flow(self):
        for f in self.gui, self.cli:
            f.write_text(BAD)
        report = self.call(*self.before, "--brief", rc=2)
        self.assertIn("floating-island", report["issues"])
        self.assertEqual(
            report["support_checks"][0]["first_locations"]["floating-island"]["layer"],
            3,
        )
        self.assertNotIn("view_png", json.dumps(report))
        k = report["job"]["id"]
        self.call("clear", k, "clear")
        review = self.show(k, rc=2)
        self.assertFalse(review["approval"])
        self.assertIn("Starts in air", Path(review["report"]).read_text())
        self.reserve(k, "pretend", rc=1)
        for f in self.gui, self.cli:
            f.write_text(FIXED)
        ok = self.call(*self.before)
        self.assertEqual(ok["issues"], [])
        new = ok["job"]["id"]
        self.call("clear", new, "clear")
        approved = self.show(new)
        self.assertIn("Starts on support", Path(approved["report"]).read_text())
        self.reserve(new, approved["approval"])

    def test_build_change_invalidates_approval(self):
        key = self.call(*self.before)["job"]["id"]
        self.call("clear", key, "clear")
        token = self.show(key)["approval"]
        db = self.root / "jobs.json"
        jobs = json.loads(db.read_text())
        jobs[-1]["checks_build"] = "a" * 64
        db.write_text(json.dumps(jobs))
        self.assertIn("Skill copies changed", self.reserve(key, token, rc=1))

    def test_online_fingerprint(self):
        import fleet
        from unittest.mock import patch
        with patch.object(fleet.skill_update, "fetch", return_value=b"a" * 64):
            self.assertFalse(fleet.check(online=True)["matches"])
        with patch.object(fleet.skill_update, "fetch", return_value=b"empty"):
            with self.assertRaises(ValueError):
                fleet.check(online=True)

    def test_old_or_invented_evidence_fails(self):
        key = self.call(*self.before)["job"]["id"]
        self.call("clear", key, "clear")
        token = self.show(key)["approval"]
        db = self.root / "jobs.json"
        jobs = json.loads(db.read_text())
        jobs[-1].pop("support_digest")
        db.write_text(json.dumps(jobs))
        self.reserve(key, token, rc=1)
        self.show(key, rc=1)

    def test_offline_comparison_does_not_clear_first(self):
        self.gui.write_text(BAD)
        self.cli.write_text(FIXED)
        out = self.root / "private"
        r = self.call(
            "support-check", self.gui, "--compare", self.cli, "--out", out, rc=2
        )
        self.assertEqual(
            [s["check"]["status"] for s in r["slices"]], ["hold", "checked"]
        )
        self.assertIn("Starts in air", (out / "review.html").read_text())
        self.assertIn("Same location", (out / "review.html").read_text())
        self.call("support-check", self.gui, "--out", out, rc=1)
        self.assertFalse((self.root / "jobs.json").exists())

    def test_trial_checks_copy_and_effective_override(self):
        from printmax import checksum

        with zipfile.ZipFile(self.project, "a") as archive:
            archive.writestr(
                "Metadata/model_settings.config",
                '<config><object id="31"><metadata key="enable_support" value="1"/><metadata key="support_on_build_plate_only" value="1"/></object></config>',
            )
        prior = self.project.read_bytes()
        self.gui.write_text(BAD)
        info = slices.inspect(self.gui, foundations=True)
        info["settings"]["print_settings_id"] = [self.settings.get("print_settings_id")]
        catalog = Mock()
        catalog.audit.return_value = {"status": "match"}

        def recheck(path, plate, foundations):
            self.assertNotEqual(path, self.project)
            self.assertTrue(foundations)
            with zipfile.ZipFile(path) as archive:
                self.assertIn(
                    ("31", 0, "support_on_build_plate_only", "0"),
                    slices.overrides(archive),
                )
                cfg = json.loads(archive.read(correction.CONFIG))
            return dict(
                info,
                settings=dict(
                    info["settings"],
                    **{k: [v] for k, v in cfg.items() if k in slices.SUPPORT},
                ),
            )

        result = support_review.trials(
            self.project, 1, info, catalog, recheck, checksum
        )
        self.assertEqual(len(result), 2)
        self.assertIn("object/31/0/support_on_build_plate_only", result[0]["changes"])
        self.assertEqual(prior, self.project.read_bytes())
        catalog.audit.return_value = {"status": "review"}
        slicer = Mock()
        self.assertIn(
            "unavailable",
            support_review.trials(self.project, 1, info, catalog, slicer, checksum)[0],
        )
        slicer.assert_not_called()
