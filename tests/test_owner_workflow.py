"""Offline owner workflow through the public CLI and isolated profiles."""

import json
import subprocess
import sys
import unittest
import zipfile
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
            f"fixture-{key}",
        )
        self.assertTrue(started["monitoring_requested"])
        self.assertFalse(started["monitoring_started"])
        self.assertEqual(
            self.call("finish", key, "finished")["physical_yield"], "unknown"
        )

    def test_adhesion_failure_holds_repeat(self):
        key = self.call(*self.before)["job"]["id"]
        self.produce(key)
        self.call("review", key, "--check", "adhesion=fail", "--note", "came loose")
        repeat = self.call(*self.before, rc=2)
        self.assertIn("stability-review-required", repeat["issues"])
        self.assertEqual(repeat["settings_review"]["previous_adhesion_issue"], key)

    def test_selected_layer_and_raw_gcode_fallback(self):
        k = self.call(*self.before)["job"]["id"]
        self.call("clear", k, "clear")
        result = self.show(k, "Sample=1", "--layer", "2")
        self.assertIsNone(result["model_image"])
        self.assertEqual(result["summary"]["layer_view"]["z_mm"], 0.4)
        self.assertTrue(Path(result["layer_image"]).is_file())
        self.show(k, "Sample=1", "--layer", "3", rc=1)
        page = Path(result["visual"]).read_text()
        self.assertIn("Layer 2 · Z 0.4 mm", page)
        self.assertIn('type="range" min="1" max="2" value="2"', page)
        for control in ("iso", "side", "home", "supports", "plus", "minus"):
            self.assertIn(f'id="{control}"', page)
        self.assertIn("script-src 'sha256-", page)

    def test_playback_layer_offsets_and_omissions(self):
        import plate_image
        import struct
        views = plate_image.Views(None, ["#000000"], 1)
        views.layer(.2)
        views.move("Support interface", 0, [((1, 2), (3, 4))], .4, .2)
        views.layer(.4)
        views.move("Outer wall", 0, [((1, 2), (4, 5))], .4, .4)
        starts, packed = views.playback(2)
        self.assertEqual(starts, [(0, .2), (9, .4)])
        self.assertEqual(struct.unpack_from("<hhhhB", packed), (20, 40, 60, 80, 1))
        self.assertEqual(packed[-1], 0)
        self.assertIsNone(views.playback(3))
        views.move("Outer wall", 0, [], .4, .4)
        self.assertIsNone(views.playback(2))

    def test_selected_studio_thumbnail(self):
        import plate_image
        png = plate_image.Plate(None, []).png()
        with zipfile.ZipFile(self.gui, "w") as archive:
            archive.writestr("Metadata/plate_1.gcode", base.plate())
            archive.writestr("Metadata/plate_2.png", png)
            archive.writestr("Metadata/plate_3.png", b"invalid")
        self.assertIsNone(plate_image.thumbnail(self.gui, 1))
        self.assertIsNone(plate_image.thumbnail(self.gui, 3))
        with zipfile.ZipFile(self.gui, "a") as archive:
            archive.writestr("Metadata/plate_1.png", png)
        k = self.call(*self.before)["job"]["id"]
        self.call("clear", k, "clear")
        result = self.show(k)
        self.assertEqual(Path(result["model_image"]).read_bytes(), png)
        self.assertEqual(Path(result["visual"]).read_text().count("data:image/png"), 3)

    def test_y_belt_help_is_offline_and_stays_held(self):
        key = self.call(*self.before)["job"]["id"]
        self.call("clear", key, "clear")
        msg = "The resonance frequency of the Y axis is low. The timing belt may be loose."
        held = self.show(key, "Vase=1", "--warning", msg, "--brief", rc=2)
        self.assertIsNone(held["approval"])
        help_row = held["summary"]["warning_help"][0]
        self.assertEqual(help_row["link_status"], "offline reference")
        self.assertTrue(help_row["url"].endswith("belt_tension#y-axis-belt-tensioning"))
        for field in ("report", "visual"):
            content = Path(held[field]).read_text()
            self.assertIn(help_row["url"], content)
            self.assertIn("Vibration Compensation", content)
        self.assertIsNone(self.show(key, rc=2)["approval"])

    def test_summary_warnings_hold_and_bind_visual(self):
        k = self.call(*self.before)["job"]["id"]
        self.call("clear", k, "clear")
        held = self.show(k, "Drawer=1", "--warning", "Belt <alert>", "--warning",
                         "Check plate", "--brief", rc=2)
        self.assertIsNone(held["approval"])
        for key in ("visual", "report"):
            html = Path(held[key]).read_text()
            self.assertIn("Belt &lt;alert&gt;", html)
            self.assertIn("Check plate", html)
        self.assertIn("On hold", Path(held["visual"]).read_text())
        self.assertIsNone(self.show(k, "Drawer=1", rc=2)["approval"])
        k = self.call(*self.before)["job"]["id"]
        self.assertIsNone(self.show(k, "Drawer=1", rc=2)["approval"])
        fresh = self.show(k, "Drawer=1", "--warnings-resolved", "Owner checked belt and plate")
        visual = Path(fresh["visual"])
        self.assertIn("Awaiting approval", visual.read_text())
        self.assertIn("data:image/png;base64,", visual.read_text())
        visual.write_text("altered")
        self.reserve(k, fresh["approval"], rc=1)

    def test_changed_settings_and_optional_trials(self):
        for height in ("0.2", "0.16"):
            for path in (self.cli, self.gui):
                path.write_text(base.plate().replace("; layer_height = 0.2",
                    f"; layer_height = {height}\n; fuzzy_skin = none"))
            key = self.call(*self.before)["job"]["id"]
            self.call("clear", key, "clear")
            result = self.show(key, "Piece=1", "--decision", "layer_height=Finer <detail>",
                               "--trial", "support", "--trial", "texture", "--trial", "brim")
            summary = result["summary"]
            html = Path(result["visual"]).read_text()
            self.assertEqual(len(summary["trials"]), 3)
            self.assertIn("Optional trials · not applied", html)
            self.assertIn("external fuzzy skin preset", html)
            if height == "0.2":
                self.assertFalse(summary["comparison"])
                self.assertNotIn("Changed for this print", html)
            else:
                self.assertIn("Changed for this print", html)
                self.assertIn("0.2 → 0.16", html)
                self.assertIn("Finer &lt;detail&gt;", html)
                self.assertNotIn("Finer <detail>", html)
                self.assertFalse(self.show(key, "Other=1")["summary"]["comparison"])

    def test_no_texture_on_joint_and_no_unrelated_changes(self):
        import preview_notes
        job = dict(printer="A", nozzle=.4, plate=1, case="a", name="a",
                   items={"a": 1}, routes={"0": "A1"}, sha="new",
                   requirements={"in_place": True}, metrics={"gui": {}},
                   brief={"settings": {"fuzzy_skin": ["none"], "brim_width": ["5"]}})
        self.assertIn("joint smooth", preview_notes.trials(job, ["texture"])[0])
        old = dict(job, sha="old", brief={"settings": {"brim_width": ["2"]}})
        for mismatch in (dict(sha="new"), dict(printer="B"), dict(plate=2), dict(nozzle=.6)):
            self.assertFalse(preview_notes.comparison(job, [old | mismatch], []))

    def test_three_highlights_with_remaining_changes_in_details(self):
        import print_card
        import preview_notes
        key = self.call(*self.before)["job"]["id"]
        self.call("clear", key, "clear")
        card = self.show(key)["summary"]
        settings = dict(brim_type=["outer_only"], brim_width=["5"], wall_loops=["4"],
                        enable_support=["1"], support_top_z_distance=["0.24"])
        current = dict(card, name="Pair", nozzle=.4, case="pair", sha="new",
                       brief={"settings": settings}, metrics={"gui": {"seconds": 660, "grams": 12}})
        old = dict(current, sha="old", brief={"settings": dict(brim_type=["no_brim"],
                   brim_width=["2"], wall_loops=["2"], enable_support=["0"],
                   support_top_z_distance=["0.2"])}, metrics={"gui": {"seconds": 600, "grams": 10}})
        card["comparison"] = preview_notes.comparison(current, [old], [])
        html = print_card.render(card, None, [])
        self.assertEqual(html.split("<section>")[1].split("</section>")[0].count("<li>"), 3)
        self.assertIn("+2 more in Details", html)
        self.assertIn("+1.0 min · +2.00 g", html)
        self.assertIn("Inspect the outer brim paths", preview_notes.trials(current, [])[0])

    def test_compact_stock_and_seam_review(self):
        import print_card
        key = self.call(*self.before)["job"]["id"]
        self.call("clear", key, "clear")
        card = self.show(key)["summary"]
        html = print_card.render(card, None, [])
        self.assertIn("Stock untracked", html)
        self.assertIn("Visible faces and scarf paths not assessed", html)
        card["inventory"] = dict(tracked=True, rolls=[dict(slot="A2", roll="PLA", after_g=42,
            remaining_g=50, confidence="estimated", slice_g=6, extra_g=2, margin_g=22, reserve_g=20)])
        card["cosmetic"] = dict(risks=["Check <front>"], path_errors=["Incomplete paths"],
                                scarf="External requested", advice=["Inspect in Studio"])
        html = print_card.render(card, None, [])
        self.assertIn("A2 ≈ 42 g left", html)
        self.assertIn("Check &lt;front&gt;", html)
        self.assertIn("Incomplete paths", html)
        self.assertLess(html.index("Incomplete paths"), html.index("<details>"))
        self.assertLess(html.index("Filament and reserve"), html.index("6 g slice + 2 g extra"))
        self.assertLess(html.index("Surface finish and seams"), html.index("External requested"))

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
