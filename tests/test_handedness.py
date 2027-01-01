import hashlib
import unittest

import test_printmax as fixture

import handedness
import slices

I = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
PART = dict(
    name="front",
    to_bed=I,
    offset=[0, 0, 0],
    anchors=[[0, 1, 0.2], [0, 8, 0.2], [0, 1, 0.4]],
    wanted=[5, 5, 0.4],
    forbidden=[-5, 5, 0.4],
)
SPEC = dict(reference_rotation=I, parts=[PART])


class Direction(unittest.TestCase):
    store = fixture.Max.store
    call = fixture.Max.call

    def setUp(self):
        fixture.Max.setUp(self)
        self.mate = self.root / "original.3mf"
        self.mate.write_bytes(self.project.read_bytes())
        self.spec = self.root / "direction.json"
        self.data = dict(
            SPEC, reference_sha256=hashlib.sha256(self.mate.read_bytes()).hexdigest()
        )
        fixture.save(self.spec, self.data)
        self.args = [
            *self.before,
            "--intent",
            "replacement rail",
            "--mate",
            self.mate,
            "--handed-spec",
            self.spec,
        ]

    def test_required_and_sticky(self):
        held = self.call(*self.before, "--intent", "edge rails", rc=2)
        self.assertIn("handedness-required", held["issues"])
        self.assertIn("handedness-required", self.call(*self.before, rc=2)["issues"])

    def test_reference_and_part_mirror(self):
        mirror = [[-1, 0, 0], *I[1:]]
        for change in (
            dict(reference_rotation=mirror),
            dict(parts=[dict(PART, to_bed=mirror)]),
            dict(parts=[dict(PART, to_bed=[[2, 0, 0], *I[1:]])]),
            dict(parts=[]),
        ):
            fixture.save(self.spec, dict(self.data, **change))
            self.assertIn("handedness-invalid", self.call(*self.args, rc=2)["issues"])

    def test_real_slice_and_bound_review(self):
        first = self.call(*self.args, rc=2)
        self.assertTrue(all(p["passed"] for p in first["handedness"]))
        reviewed = [
            *self.args,
            "--review-key",
            first["self_review"]["key"],
            "--geometry",
            "original panels",
            "--function",
            "anchors align and nub out",
        ]
        self.assertEqual(self.call(*reviewed)["job"]["state"], "ready")
        for path in (self.gui, self.cli):
            path.write_text(fixture.plate().replace("X5 ", "X-5 "))
        held = self.call(*reviewed, rc=2)
        self.assertIn("handedness-unverified", held["issues"])
        self.assertEqual(
            [p["role"] for p in held["handedness"] if not p["passed"]],
            ["wanted", "forbidden"],
        )
        self.mate.write_bytes(b"changed")
        self.assertIn("handedness-invalid", self.call(*reviewed, rc=2)["issues"])

    def test_two_rails_and_retry(self):
        rear = dict(
            PART,
            name="rear",
            to_bed=[[-1, 0, 0], [0, -1, 0], [0, 0, 1]],
            offset=[25, 10, 0],
        )
        for path in (self.gui, self.cli):
            path.write_text(
                fixture.plate().replace(
                    "G1 X5 Y10 E1",
                    "G1 X5 Y10 E1\nG0 X25 Y0\nG1 X25 Y10 E1\nG0 X20 Y0\nG1 X20 Y10 E1",
                )
            )
        fixture.save(self.spec, dict(self.data, parts=[PART, rear]))
        first = self.call(*self.args, rc=2)
        self.assertEqual(len(first["handedness"]), 10)
        self.assertTrue(all(p["passed"] for p in first["handedness"]))
        fixture.save(self.spec, self.data)
        self.assertIn(
            "handedness-target-changed", self.call(*self.args, rc=2)["issues"]
        )
        self.assertIn(
            "handedness-target-changed", self.call(*self.args, rc=2)["issues"]
        )

    def test_support_and_missing_layer(self):
        self.gui.write_text(
            fixture.plate().replace("G0 X5", "; FEATURE: Support interface\nG0 X5")
        )
        marks = handedness.prepare(self.data, self.data["reference_sha256"])
        marks[-1]["z"] = 10
        slices.inspect(self.gui, landmarks=marks)
        checks = handedness.check(marks)
        self.assertFalse(checks[-2]["passed"])
        self.assertEqual(checks[-1]["observed"], "unknown")
