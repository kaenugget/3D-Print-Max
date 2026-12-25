"""Print-in-place checks from planning through a private approval receipt."""

import json
import shutil
import unittest
import zipfile
from pathlib import Path

import test_owner_workflow as workflow
import test_printmax as base
from test_support_review import code, line

ROOT = base.ROOT
EXAMPLES = ROOT / "skills/print-fit/examples"
TOOLS = shutil.which("uv")
JOINT = {"name": "tongue", "moving": 2, "slide_mm": [-1, 1], "axis": [0, 1, 0]}
LEFT = line(10, 10, 10, 20)
RIGHT = line(10.9, 10, 10.9, 20)


def bars(count):
    points = [
        (10 + x, 10 + y, z)
        for z in (0, 0.4)
        for x, y in ((-0.2, 0), (0.2, 0), (0.2, 10), (-0.2, 10))
    ]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    v = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in points)
    f = "".join(
        f'<triangle v1="{i}" v2="{j}" v3="{k}"/>'
        for a, b, c, d in quads
        for i, j, k in ((a, b, c), (a, c, d))
    )
    items = "".join(
        f'<item objectid="1" transform="1 0 0 0 1 0 0 0 1 {x * 0.9} 0 0"/>' for x in range(count)
    )
    return (
        f'<model unit="millimeter"><resources><object id="1"><mesh><vertices>{v}</vertices>'
        f"<triangles>{f}</triangles></mesh></object></resources><build>{items}</build></model>"
    )


class Movement(unittest.TestCase):
    init = base.Max.setUp
    call = base.Max.call
    store = base.Max.store
    show = workflow.ReviewFlow.show
    reserve = workflow.ReviewFlow.reserve

    def setUp(self):
        self.init()
        self.spec = self.root / "joint.json"
        self.n = 0
        self.model()
        self.paths()
        self.rules()

    def model(self, count=2, config=None):
        with zipfile.ZipFile(self.project, "w") as z:
            z.writestr("Metadata/project_settings.config", json.dumps(self.settings))
            z.writestr("3D/3dmodel.model", bars(count))
            if config:
                z.writestr("Metadata/model_settings.config", config)

    def rules(self, joint=JOINT, **kwargs):
        base.save(self.spec, dict({"bodies": 2, "min_gap_mm": 0.2, "joints": [joint]}, **kwargs))

    def paths(self, first=LEFT + RIGHT, second=LEFT + RIGHT, **kw):
        text = code((0.2, first), (0.4, second))
        text = "; print_sequence = by layer\n; fuzzy_skin = none\n" + text
        for k, v in kw.items():
            text = text.replace(k, v)
        for f in self.cli, self.gui:
            f.write_text(text)

    def assess(self, rc=2):
        self.n += 1
        out = self.root / f"detail-{self.n}"
        doc = self.call(
            "in-place", self.project, "--spec", self.spec, "--slice", self.gui, "--out", out, rc=rc
        )
        if rc != 1:
            self.assertEqual(doc, json.loads((out / "report.json").read_text()))
        return doc

    def test_intent_survives_retry(self):
        for word in ("print-in-place bearing", "captive slider", "articulated dragon", "Flexi cat"):
            doc = self.call(*self.before, "--intent", word, "--brief", rc=2)
            self.assertIn("in-place-spec-required", doc["issues"])
        doc = self.call(*self.before, rc=2)
        self.assertIn("in-place-spec-required", doc["issues"])
        self.assertFalse(self.show(doc["job"]["id"], rc=2)["approval"])

    def test_separate_hinge_and_plan(self):
        doc = self.call(*self.before, "--intent", "separately assembled hinge", rc=2)
        self.assertNotIn("in-place-spec-required", doc["issues"])
        plan = self.call("plan", "print-in-place hinge", "--json")
        self.assertIn("printmax in-place --help", str(plan))
        self.assertIn("travel", str(self.call("test-plan", "print-in-place hinge")))

    def test_avoid_automatic_support_trials(self):
        report = self.call(
            "support-check", self.gui, "--project", self.project, "--intent", "print-in-place hinge"
        )
        self.assertIn("printmax in-place", report["slices"][1]["unavailable"])

    @unittest.skipUnless(TOOLS, "Requires workshop")
    def test_preflight_stale_spec_and_new_hold(self):
        args = [*self.before, "--in-place-spec", self.spec, "--brief"]
        first = self.call(*args, rc=2)
        self.assertEqual(first["issues"], ["self-review-required"])
        review = [
            "--review-key",
            first["self_review"]["key"],
            "--geometry",
            "Aligned shells",
            "--function",
            "Checked travel and layer gaps",
        ]
        passed = self.call(*args, *review)
        self.assertIn("travel", str(passed["test_plan"]))
        job = passed["job"]["id"]
        self.call("clear", job, "clear")
        card = self.show(job)
        self.assertIn("Print-in-place joints", Path(card["report"]).read_text())
        self.assertIn("Circled toolpath gap", Path(card["report"]).read_text())
        self.assertNotIn("_joint_image", passed)
        self.rules(first_layer_spread_mm=0.16)
        self.reserve(job, card["approval"], rc=1)
        held = self.call(*args, *review, rc=2)
        self.assertIn("in-place-first-layer", held["issues"])
        self.assertIn("self-review-required", held["issues"])
        self.assertFalse(self.show(held["job"]["id"], rc=2)["approval"])

    @unittest.skipUnless(TOOLS, "Requires workshop")
    def test_library_poses_and_stops(self):
        for name, file, rule, n in (
            ("in-place-hinge", "pivot", "hinge", 31),
            ("captive-slider", "carriage", "slider", 65),
        ):
            result = self.call(
                "in-place",
                ROOT / "examples/workshop" / name / (file + ".stl"),
                "--spec",
                EXAMPLES / (rule + ".json"),
                "--out",
                self.root / name,
                rc=2,
            )
            self.assertEqual(result["holds"], ["in-place-slice-required"])
            motion = result["joints"][0]
            self.assertEqual((motion["samples"], motion["failing_samples"]), (n, 0))
            self.assertTrue(all(s["overlap_mm3"] > 0.1 for s in motion["stops"]))
            self.assertGreater(motion["capture_checks"][0]["overlap_mm3"], 0.1)

    @unittest.skipUnless(TOOLS, "Requires workshop")
    def test_unrestrained_pull(self):
        self.rules(dict(JOINT, capture=[{"against": 1, "offset_mm": [0, 0, 1.5]}]))
        self.assertIn("in-place-capture-unverified", self.assess()["holds"])

    @unittest.skipUnless(TOOLS, "Requires workshop")
    def test_endpoints_do_not_prove_travel(self):
        self.rules(dict(JOINT, axis=[1, 0, 0], slide_mm=[-2, 0], blocked_at=[1]))
        result = self.assess()
        self.assertIn("in-place-travel", result["holds"])
        self.assertIn("in-place-stop-unverified", result["holds"])
        self.assertGreater(result["joints"][0]["worst"]["overlap_mm3"], 0)

    @unittest.skipUnless(TOOLS, "Requires workshop")
    def test_gap_uses_widths_and_first_layer_spread(self):
        self.rules(first_layer_spread_mm=0.1)
        hit = self.assess(0)["deposited"]["minima"]["first_layer"]
        self.assertAlmostEqual(hit["gap_mm"], 0.5)
        self.assertAlmostEqual(hit["after_spread_mm"], 0.3)
        self.paths(**{"LINE_WIDTH: 0.4": "LINE_WIDTH: 0.8"})
        self.assertIn("in-place-small-gap", self.assess()["holds"])
        self.paths(**{"LINE_WIDTH: 0.4": "LINE_WIDTH: 0.91"})
        self.assertIn("in-place-fused-path", self.assess()["holds"])

    @unittest.skipUnless(TOOLS, "Requires workshop")
    def test_brim_support_and_crossing(self):
        for feature, key in (
            ("Brim", "brim-near-joint"),
            ("Support interface", "support-near-joint"),
            ("Bridge", "unassigned-path"),
        ):
            self.paths(first=LEFT + RIGHT + line(10, 15, 10.9, 15, feature))
            self.assertIn("in-place-" + key, self.assess()["holds"])
        self.paths(first=LEFT + RIGHT + line(25, 11, 25, 15, "Brim"))
        self.assess(0)

    @unittest.skipUnless(TOOLS, "Requires workshop")
    def test_correction_keeps_hold_on_unsupported_layout(self):
        self.paths(first=LEFT + RIGHT + line(10, 15, 10.9, 15, "Support interface"))
        original = [p.read_bytes() for p in (self.spec,self.project,self.gui)]
        out = self.root / "corrections"
        result = self.call("in-place", self.project, "--spec", self.spec, "--slice",
                           self.gui, "--correct", "--out", out, rc=2)
        access = result["deposited"]["support_access"]
        self.assertEqual(access["first_blocked"]["layer"], 1)
        self.assertIn("in-place-support-access", result["holds"])
        correction = result["correction"]
        self.assertIsNone(correction["recommendation"])
        self.assertIsNone(correction["approval"])
        self.assertEqual(len(correction["trials"]), 6)
        for trial in correction["trials"][1:]:
            self.assertEqual(trial["holds"], ["trial-unverified"])
        self.assertIn("data:image/png", (out/"compare.html").read_text(encoding="utf-8"))
        self.assertEqual(original,[p.read_bytes() for p in (self.spec,self.project,self.gui)])

    @unittest.skipUnless(TOOLS, "Requires workshop")
    def test_clean_joint_does_not_invoke_correction(self):
        result = self.call("in-place", self.project, "--spec", self.spec, "--slice",
                           self.gui, "--correct", "--out", self.root / "clean")
        self.assertNotIn("correction", result)
        self.assertEqual(result["deposited"]["support_access"]["samples"], 0)

    @unittest.skipUnless(TOOLS, "Requires workshop")
    def test_missing_changed_or_ambiguous_geometry(self):
        self.paths(second=LEFT)
        self.assertIn("in-place-missing-island", self.assess()["holds"])
        self.paths(second=LEFT + line(10.9, 10, 10.9, 12))
        self.assertIn("in-place-outline-unverified", self.assess()["holds"])
        self.paths(**{"fuzzy_skin = none": "fuzzy_skin = all"})
        self.assertIn("in-place-texture-unverified", self.assess()["holds"])
        self.model(1)
        self.assertIn("in-place-no-separate-shells", self.assess()["holds"])
        self.model(3)
        self.assertIn("in-place-shell-count", self.assess()["holds"])
        self.model(config="<config><plate/><plate/></config>")
        self.assertIn("one plate", self.assess(1))

    @unittest.skipUnless(TOOLS, "Requires workshop")
    def test_layer_to_layer_offset(self):
        # Each separate layer has 0.5 mm clearance. Opposed shifts leave
        # only 0.12 mm where the two layers touch.
        self.paths(
            first=line(10.19, 10, 10.19, 20) + line(11.09, 10, 11.09, 20),
            second=line(9.81, 10, 9.81, 20) + line(10.71, 10, 10.71, 20),
        )
        report = self.assess()
        self.assertIn("in-place-small-gap", report["holds"])
        minima = report["deposited"]["minima"]
        self.assertAlmostEqual(minima["same_layer"]["gap_mm"], 0.5)
        self.assertAlmostEqual(minima["closest"]["gap_mm"], 0.12)
        self.assertEqual(minima["closest"]["layers"], [1, 2])

    @unittest.skipUnless(TOOLS, "Requires workshop")
    def test_invalid_motion(self):
        for change in (
            {"axis": [0, 0, 0]},
            {"moving": True},
            {"slide_mm": [1, 2]},
            {"blocked_at": [0]},
        ):
            self.rules(dict(JOINT, **change))
            self.assertIn("Unassessed", self.assess(1))
