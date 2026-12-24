"""Offline owner workflow through the public CLI and isolated profiles."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

import test_printmax as base


class ReviewFlow(unittest.TestCase):
    setUp = base.Max.setUp
    call = base.Max.call
    store = base.Max.store

    def show(self, key, item="Test piece=1", *extra, rc=0):
        return self.call(
            "preview",
            key,
            "--gui",
            self.gui,
            "--item",
            item,
            "--bed-temp",
            "60",
            "--leveling",
            "on",
            "--flow-cal",
            "auto",
            *extra,
            rc=rc,
        )

    def reserve(self, key, token, *extra, rc=0):
        return self.call(
            "reserve",
            key,
            "--gui",
            self.gui,
            "--bed-temp",
            "60",
            "--leveling",
            "on",
            "--flow-cal",
            "auto",
            "--go",
            "--idle",
            "--approval",
            token,
            *extra,
            rc=rc,
        )

    def produce(self, key, item="Test piece=1"):
        self.call("clear", key, "clear")
        token = self.show(key, item, "--watch", "quiet")["approval"]
        self.reserve(key, token)
        started = self.call(
            "active",
            key,
            "--observed-job",
            base.PRIVATE,
            "--device-state",
            "printing",
            "--run",
            "fixture",
        )
        self.assertTrue(started["monitoring_requested"])
        self.assertFalse(started["monitoring_started"])
        self.assertEqual(
            self.call("finish", key, "finished")["physical_yield"], "unknown"
        )

    def test_card_is_local_bound_and_explained(self):
        for path in (self.cli, self.gui):
            path.write_text(base.plate().replace("M83", "M140 S60\nM83"))
        k = self.call(*self.before)["job"]["id"]
        self.call("clear", k, "clear")
        self.reserve(k, "", rc=1)
        self.show(k, "one=1", "--decision", "wrong=setting", rc=1)
        card = self.show(
            k,
            "<script>x=1",
            "--decision",
            "layer_height=Small text",
            "--price-kg",
            "20",
            "--currency",
            "SGD",
        )
        self.assertEqual(card["summary"]["material_cost"]["amount"], 0.05)
        self.assertEqual(card["summary"]["evidence"]["bed_targets"], [[60.0], [60.0]])
        html = Path(card["report"]).read_text()
        self.assertIn("Small text", html)
        self.assertNotIn("<script>", html)
        self.assertIn("data:image/png;base64,", html)
        self.assertTrue(Path(card["image"]).read_bytes().startswith(b"\x89PNG"))
        self.reserve(k, card["approval"], "--leveling", "off", rc=1)
        self.assertIsNone(self.show(k, "X=1", "--bed-temp", "65", rc=2)["approval"])
        self.reserve(k, card["approval"], rc=1)
        other = self.show(k, "one=1", "--brief")
        self.assertNotIn("evidence", other["summary"])
        self.assertIn("evidence", json.loads(Path(other["receipt"]).read_text()))
        Path(other["image"]).write_bytes(b"wrong plate")
        self.reserve(k, other["approval"], rc=1)
        final = self.show(k)
        self.call("clear", k, "unknown")
        self.call("clear", k, "clear")
        self.reserve(k, final["approval"], rc=1)

    def test_requirements_guard_revisions_and_explain_depth(self):
        args = [
            "requirements",
            "badge",
            "--reason",
            "black must hide white backing",
            "--min-colour",
            "Logo=0.36",
        ]
        self.call(*args)
        self.assertIn(
            "opacity", self.call("memory", "--case", "BADGE")["requirements"]["checks"]
        )
        plan = self.call("test-plan", "magnetic grip cap on a drawer")
        self.assertTrue(
            {"grip", "load", "magnet", "insertion", "play", "release"}
            <= {t["feature"] for t in plan["tests"]}
        )
        before = [*self.before, "--case", "Badge", "--artwork"]
        weak = self.call(*before, "logo:A1:black:0:5:0.4:0.24", rc=2)
        self.assertIn("saved-colour-requirement", weak["issues"])
        row = self.call(*before, "logo:A1:black:0:5:0.4:0.48", rc=2)["regions"][0]
        self.assertEqual(
            (row["assignment"], row["depth"], row["measured_mm"]),
            ("match", "thin", 0.4),
        )
        self.assertEqual(row["coverage"], "present")
        missing = self.call(*before, "logo:A1:black:20:20:0.4:0.48", rc=2)["regions"][0]
        self.assertEqual(
            (missing["coverage"], missing["assignment"], missing["depth"]),
            ("unverified", "unknown", "unknown"),
        )
        other = self.call(*before, "logo:A2:#FF00FF:0:5:0.4:0.48", rc=2)["regions"][0]
        self.assertEqual((other["assignment"], other["depth"]), ("wrong", "unknown"))
        self.call(
            "requirements",
            "badge",
            "--reason",
            "owner measured",
            "--require",
            "grip=firm",
        )
        self.assertEqual(len(self.call("requirements", "badge")["history"]), 2)
        self.assertIn("design-case-changed", self.call(*self.before, rc=2)["issues"])

    def test_approval_expires_and_is_bound_to_design(self):
        key = self.call(*self.before, "--case", "prototype")["job"]["id"]
        self.call("clear", key, "clear")
        card = self.show(key)
        path = self.root / "jobs.json"
        records = json.loads(path.read_text())
        records[-1]["approval"]["created"] -= 901
        base.save(path, records)
        self.reserve(key, card["approval"], rc=1)
        renewed = self.show(key)
        self.reserve(key, card["approval"], rc=1)
        self.call(
            "requirements",
            "prototype",
            "--require",
            "fit=flush",
            "--reason",
            "Owner added an insert",
        )
        self.reserve(key, renewed["approval"], rc=1)

    def test_completion_uses_latest_owner_results(self):
        key = self.call(*self.before)["job"]["id"]
        self.call("report", key, rc=1)
        self.produce(key)
        initial = self.call("report", key)
        self.assertEqual(initial["physical_yield"], "unknown")
        self.assertIsNone(initial["measured_grams"])
        self.assertEqual(initial["studio_estimate"]["grams"], 2.29)
        self.call("review", key, "--used-g", "nan", "--note", "unweighed", rc=1)
        self.call(
            "review",
            key,
            "--used-g",
            "2.5",
            "--usable",
            "0",
            "--check",
            "function=fail",
            "--note",
            "wedged",
        )
        # Reading the earlier job stays possible after another preflight.
        self.call(*self.before)
        revised = self.call("report", key)
        self.assertEqual(revised["outcome"], "finished")
        self.assertEqual(revised["physical_yield"], 0)
        self.assertEqual(revised["measured_grams"], 2.5)
        self.assertEqual(
            revised["physical_review"]["checks"]["function"]["result"], "fail"
        )

    def test_owner_only_learning_and_retraction(self):
        k = self.call(*self.before)["job"]["id"]
        self.produce(k)
        self.pref.unlink()
        self.call(*self.query, rc=2)
        self.call(
            "review",
            k,
            "--usable",
            "1",
            "--clean",
            "yes",
            "--note",
            "insufficient",
            rc=1,
        )
        self.call("review", k, "--usable", "2", "--note", "too many", rc=1)
        self.call(
            "review",
            k,
            "--check",
            "function=pass",
            "--usable",
            "1",
            "--clean",
            "yes",
            "--note",
            "cooled",
        )
        self.assertEqual(
            self.call(*self.query)["selected"]["reason"], "successful-slot"
        )
        self.assertEqual(
            json.loads((self.root / "printlog.jsonl").read_text())["outcome"],
            "finished",
        )

        def advice(nozzle):
            return subprocess.check_output(
                [
                    sys.executable,
                    base.ROOT / "skills/print-send/scripts/printlog.py",
                    "advise",
                    "--printer",
                    base.PRIVATE,
                    "--plate",
                    "PEI",
                    "--bed-temp",
                    "60",
                    "--filament",
                    base.BLACK,
                    "--nozzle",
                    str(nozzle),
                ],
                env=self.env,
                text=True,
            )

        self.assertIn("OFF is reasonable", advice(0.4))
        self.assertNotIn("OFF is reasonable", advice(0.6))
        self.call("review", k, "--check", "function=fail", "--note", "later cracked")
        self.call(*self.query, rc=2)
        self.assertNotIn("OFF is reasonable", advice(0.4))

    def test_first_piece_then_first_plate_then_exact_repeat(self):
        args = [
            *self.before,
            "--case",
            "parts",
            "--setup",
            "lot 1",
            "--batch-size",
            "12",
        ]
        self.assertIn("first-piece-required", self.call(*args, rc=2)["issues"])
        pilot = self.call(*args, "--pilot")["job"]["id"]
        self.assertIn(
            "pilot-must-be-one-piece",
            self.show(pilot, "tab=3", rc=2)["summary"]["holds"],
        )
        self.produce(pilot, "tab=1")
        full = [*args, "--sample", pilot]
        self.assertIn("sample-needs-owner-pass", self.call(*full, rc=2)["issues"])
        self.call(
            "review",
            pilot,
            "--check",
            "function=pass",
            "--note",
            "cooled",
            "--usable",
            "1",
        )
        self.assertIn(
            "sample-setup-changed",
            self.call(*full, "--setup", "different", rc=2)["issues"],
        )
        for path in (self.cli, self.gui):
            path.write_text(base.plate() + "; filled plate\n")
        first = self.call(*full)
        self.assertEqual(first["batch"]["stage"], "first-plate")
        plate = first["job"]["id"]
        self.produce(plate, "tab=4")
        self.call(
            "review",
            plate,
            "--check",
            "function=pass",
            "--note",
            "unverified edges",
            "--usable",
            "4",
        )
        repeat = [*args, "--sample", plate]
        self.call(*repeat, rc=2)
        self.call(
            "review",
            plate,
            "--check",
            "plate=pass",
            "--note",
            "centre and edges passed",
        )
        report = self.call(*repeat)
        self.assertEqual(report["batch"]["stage"], "repeat")
        self.show(report["job"]["id"], "tab=3", rc=2)
        token = self.show(report["job"]["id"], "tab=4")["approval"]
        self.call("clear", report["job"]["id"], "clear")
        self.call(
            "review", plate, "--check", "plate=mixed", "--note", "one edge failed"
        )
        self.reserve(report["job"]["id"], token, rc=1)
        self.call("review", plate, "--check", "plate=pass", "--note", "corrected count")
        for path in (self.gui, self.cli):
            path.write_text(base.plate() + "; different plate\n")
        self.assertIn(
            "representative-plate-changed", self.call(*repeat, rc=2)["issues"]
        )
