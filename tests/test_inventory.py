import json
import unittest
from unittest import mock

import test_printmax as fixture
import inventory
import stock_inputs


class Inventory(unittest.TestCase):
    def setUp(self):
        fixture.Max.setUp(self)
        # In-process reads and saves must never reach the owner's real ledger.
        home = mock.patch.object(inventory.printlog, "HOME", str(self.root))
        home.start()
        self.addCleanup(home.stop)

    call = fixture.Max.call
    store = fixture.Max.store
    approval = fixture.Max.approval

    def load(self, grams=100, key="roll", slot="A1", colour="black"):
        self.call(
            "shop",
            "spool",
            key,
            "--material",
            "PLA",
            "--colour",
            colour,
            "--grams",
            str(grams),
            "--per-kg",
            "20",
        )
        self.call("inventory", "load", fixture.PRIVATE, slot, key, "--startup", "1")

    def stock(self):
        return self.call("inventory", "status")

    def start(self, stale=False, *, extra=(), active_rc=0):
        j = self.call(*self.before)["job"]["id"]
        self.call("clear", j, "clear")
        approval = self.approval(j)
        if stale:
            self.call("inventory", "manual", "purge", "roll", "1")
        self.call(
            "reserve",
            j,
            "--approval",
            approval,
            "--gui",
            self.gui,
            "--leveling",
            "on",
            "--flow-cal",
            "auto",
            "--bed-temp",
            "60",
            "--idle",
            "--go",
            rc=1 if stale else 0,
        )
        if not stale:
            self.call(
                "active",
                j,
                "--observed-job",
                fixture.PRIVATE,
                "--device-state",
                "printing", *extra, rc=active_rc,
            )
        return j

    def test_shared_plate_one_run(self):
        self.load()
        printer = fixture.PRIVATE
        cmd = ["shop", "runs", printer]
        args = ["--run", "Device-1", "--source", "lid", "--source", "stand"]
        first = self.start(extra=args)
        self.assertEqual(self.call(*cmd)["runs"][0]["sources"], ["lid", "stand"])
        self.call("finish", first, "finished", "--hours", "2")
        before = self.stock()["rolls"]["roll"]["remaining_g"]
        self.assertAlmostEqual(before, 96.71)
        self.assertEqual(self.call(*cmd, "--run", " device-1 ")["runs"][0]["job"], first)
        self.call("shop", "log", "other", "--printer", printer.upper(), "--hours", "2",
                  "--used", "roll=3", "--result", "pass", "--run", "device-1", rc=1)
        second = self.start(extra=args, active_rc=1)
        self.assertEqual(self.call(*cmd)["runs"][-1]["state"], "reserved")
        self.call("active", second, "--observed-job", printer, "--device-state", "printing",
                  "--run", "Device-2", "--source", "lid", "--source", "stand")
        self.call("finish", second, "finished", "--hours", "2")
        self.assertEqual(self.call("shop", "hours", printer)["logged_h"], 4)
        self.assertAlmostEqual(self.stock()["rolls"]["roll"]["remaining_g"], 93.42)

    def test_shared_plate_manual_duplicates(self):
        self.load()
        for printer in ("desk", "shop"):
            self.call("shop", "printer", printer, "--model", "A1", "--bed", "256", "256", "256",
                      "--nozzle", ".4", "--interval", "50", "--since", "0")
        common = ["--hours", "2", "--used", "roll=1", "--result", "mixed", "--source", "tabs"]
        self.call("shop", "log", "first", "--printer", "desk", *common, rc=1)
        for job, machine, rc in [("one", "desk", 0), ("two", "DESK", 1), ("three", "shop", 0)]:
            self.call("shop", "log", job, "--printer", machine, *common, "--run", "001", rc=rc)
        self.assertEqual(self.stock()["rolls"]["roll"]["remaining_g"], 98)
        self.assertEqual(self.call("shop", "hours", "desk")["logged_h"], 2)

    def test_filter_hours(self):
        self.load()
        cmd = ["shop", "hours", fixture.PRIVATE]
        meter = [*cmd, "--meter", "Mintion"]
        self.call(*meter, "--interval", "700", "--since", "699.99")
        self.call(*cmd, "--meter", "nozzle", "--interval", "200")
        before = self.call(*self.before, "--brief")["print_hours"]
        self.assertEqual(before["meters"]["mintion"]["state"], "due_during_plate")
        job = self.start()
        self.call(*meter, "--reset", rc=1)
        self.call("finish", job, "failed", "--hours", "-1", rc=1)
        result = self.call("finish", job, "failed", "--hours", "1.5")["print_hours"]
        self.assertEqual(result["logged_h"], 1.5)
        self.assertEqual(result["meters"]["mintion"]["state"], "due")
        self.assertEqual(self.call(*cmd), result)
        self.call(*meter, "--interval", "700", rc=1)
        self.call(*meter, "--reset")
        corrected = self.call(*cmd, "--job", job, "--hours", "2")
        self.assertEqual(corrected["meters"]["mintion"]["remaining_h"], 700)
        self.assertEqual(corrected["meters"]["nozzle"]["used_h"], 2)
        self.assertEqual(corrected["logged_h"], 2)

    def test_hours_estimated_and_missing(self):
        import print_hours
        db = dict(events=[], jobs={})
        jobs = [dict(id="a", printer="Desk", state="stopped", active_epoch=100, finish_epoch=5500),
                dict(id="b", printer="Desk", state="finished"),
                dict(id="c", printer="Desk", state="never-sent"),
                dict(id="d", printer="Other", state="finished", print_hours=10)]
        db["events"].append(dict(action="hours-meter", printer="desk", name="filter",
                                 excluded=[], since=0, interval=700, at="2026-01-01"))
        result = print_hours.summary(db, jobs, " desk ")
        self.assertEqual(result["elapsed_estimate_h"], 1.5)
        self.assertEqual(result["estimated_jobs"], ["a"])
        self.assertEqual(result["unknown_jobs"], ["b"])
        self.assertIsNone(result["meters"]["filter"]["remaining_h"])

    def test_manual_hours_and_service_are_independent(self):
        self.load()
        self.call("shop", "printer", "desk", "--model", "A1", "--bed", "256", "256", "256",
                  "--nozzle", ".4", "--interval", "50", "--since", "10")
        self.call("shop", "hours", "desk", "--meter", "filter", "--interval", "700")
        self.call("shop", "log", "manual1", "--printer", "desk", "--hours", "2", "--used",
                  "roll=5", "--result", "fail")
        self.call("shop", "service", "desk", "--note", "routine")
        result = self.call("shop", "hours", "DESK")
        self.assertEqual(result["meters"]["filter"]["remaining_h"], 698)

    def test_alias_cannot_evade_stock_or_active_send(self):
        self.load(1)
        alias = "  " + fixture.PRIVATE.upper() + "  "
        args = self.before.copy()
        args[args.index("--printer") + 1] = alias
        report = self.call(*args, "--brief", rc=2)
        self.assertLess(report["inventory"]["rolls"][0]["margin_g"], 0)
        self.call("inventory", "weigh", "roll", "--gross", "300", "--tare", "200")
        job = self.start()
        self.assertIn("Existing send unresolved", self.call(*args, rc=1))
        self.assertEqual(self.call("status", "--printer", alias)["id"], job)

    def test_duplicate_printers_hold_even_exact_input(self):
        self.load()
        path = self.root / "shop.json"
        db = json.loads(path.read_text())
        db["slots"][fixture.PRIVATE.upper()] = {}
        path.write_text(json.dumps(db))
        original = path.read_bytes()
        self.assertIn("Ambiguous printer", self.call(*self.before, rc=1))
        self.assertIn("Ambiguous printer", self.call("inventory", "load", fixture.PRIVATE, "A2", "roll", rc=1))
        self.assertEqual(path.read_bytes(), original)

    def test_slot_mapping_reuses_display_name(self):
        self.load()
        self.call("inventory", "load", "  My   Printer ", "A2", "roll")
        self.call("inventory", "load", "MY\tPRINTER", "A3", "roll")
        self.assertEqual(self.stock()["slots"]["My Printer"], {"A3": "roll"})

    def test_alias_added_after_preview_blocks_reservation(self):
        self.load()
        job = self.call(*self.before)["job"]["id"]
        self.call("clear", job, "clear")
        approval = self.approval(job)
        path = self.root / "shop.json"
        db = json.loads(path.read_text())
        db["slots"][fixture.PRIVATE.upper()] = {}
        path.write_text(json.dumps(db))
        history = self.root / "jobs.json"
        before = history.read_bytes()
        error = self.call("reserve", job, "--approval", approval, "--gui", self.gui,
                          "--leveling", "on", "--flow-cal", "auto", "--bed-temp", "60",
                          "--idle", "--go", rc=1)
        self.assertIn("Ambiguous printer", error)
        self.assertEqual(history.read_bytes(), before)

    def test_registered_printer_alias(self):
        options = ["--model", "A1", "--bed", "256", "256", "256", "--nozzle", ".4",
                   "--interval", "100", "--since", "5"]
        self.call("shop", "printer", "My Printer", *options)
        self.assertIn("already registered", self.call("shop", "printer", "my   PRINTER", *options, rc=1))
        self.call("shop", "service", " MY printer ", "--note", "checked")

    def test_padded_slot_cannot_replace_active_mapping(self):
        self.load()
        self.load(key="other", slot="A2")
        self.start()
        path = self.root / "shop.json"
        before = path.read_bytes()
        self.call("inventory", "load", fixture.PRIVATE, " a1 ", "other", rc=1)
        self.assertEqual(path.read_bytes(), before)

    def test_invalid_roll_records_hold_without_mutation(self):
        self.load()
        path = self.root / "shop.json"
        baseline = path.read_text()
        for field, value in (("remaining_g", True), ("reserve_g", -10), ("startup_g", float("inf")),
                             ("confidence", "<script>"), ("colour", None)):
            with self.subTest(field=field):
                db = json.loads(baseline)
                db["spools"]["roll"][field] = value
                path.write_text(json.dumps(db))
                before = path.read_bytes()
                self.assertIn("Invalid roll data", self.call(*self.before, rc=1))
                self.assertEqual(path.read_bytes(), before)
        path.write_text('{"slots":{},' + baseline.lstrip()[1:])
        self.assertIn("Duplicate JSON field", self.call("shop", "status", rc=1))
        db = json.loads(baseline)
        db["slots"][fixture.PRIVATE]["A2"] = "roll"
        path.write_text(json.dumps(db))
        self.assertIn("duplicate roll", self.call("inventory", "status", rc=1))

    def test_weights_require_exact_positive_tools(self):
        self.assertTrue(stock_inputs.valid_weights([0, 1.5], {"1"}))
        for invalid in (True, -1, float("inf"), float("nan"), "1", None, 0):
            self.assertFalse(stock_inputs.valid_weights([invalid], {"0"}))
        self.assertFalse(stock_inputs.valid_weights([1, 2], {"0"}))
        self.assertFalse(stock_inputs.valid_weights([1], {"0", "-1"}))

    def test_backup_needs_its_own_allowances_and_must_be_idle(self):
        roll = dict(material="PLA", colour="black", remaining_g=30, per_kg=20,
                    reserve_g=20, startup_g=2)
        db = dict(spools={"main": roll, "exact": roll.copy(), "short": dict(roll, remaining_g=29.99),
                          "busy": roll.copy(), "uncertain": dict(roll, confidence="uncertain")},
                  slots={"Desk": {"A1": "main"}}, printers={}, jobs={}, events=[])
        history = [dict(printer="Other", state="active", inventory={"rolls": [{"roll": "busy"}]})]
        before = json.dumps([db, history])
        plan = inventory.plan(db, "desk", .4, {"0": dict(slot="A1", material="PLA", colour="black")},
                              {"filament_grams": [8]}, "auto", history)
        self.assertEqual(plan["rolls"][0]["backup_candidates"], ["exact"])
        self.assertEqual(plan["rolls"][0]["margin_g"], 0)
        self.assertEqual(json.dumps([db, history]), before)

    def test_invalid_usage_metadata_cannot_replace_ledger(self):
        self.load()
        path = self.root / "shop.json"
        before = path.read_bytes()
        db = inventory.read()
        for field, bad in (("at", "invalid"), ("action", None), ("result", " ")):
            with self.subTest(field=field):
                db["jobs"]["damaged"] = dict(action="manual", result="manual", at="2026-12-01", used={})
                db["jobs"]["damaged"][field] = bad
                with self.assertRaisesRegex(ValueError, "Invalid usage record"):
                    inventory.save(db)
                self.assertEqual(path.read_bytes(), before)

    def test_only_ten_latest_matching_samples_count(self):
        self.load()
        args = self.before.copy()
        args[-1] = "0: a1 :PLA:black"
        row = self.call(*args)["inventory"]["rolls"][0]
        self.assertEqual(row["slot"], "A1")
        path = self.root / "shop.json"
        db = json.loads(path.read_text())
        for i in range(25):
            db["jobs"][str(i)] = dict(context=row["context"], result="finished",
                                      actual={"roll": 10 if i < 15 else 3}, slice={"roll": 1})
        plan = inventory.plan(db, fixture.PRIVATE, .4,
                              {"0": dict(slot="A1", material="PLA", colour="black")},
                              {"filament_grams": [1]}, row["context"][-1], [])
        self.assertEqual(plan["rolls"][0]["samples"], 10)
        self.assertEqual(plan["rolls"][0]["extra_g"], 2)

    def test_invalid_history_cannot_release_busy_roll(self):
        self.load()
        self.start()
        path = self.root / "jobs.json"
        records = json.loads(path.read_text())
        for bad in (records + records, [dict(records[0], state="actve")]):
            path.write_text(json.dumps(bad))
            before = path.read_bytes()
            self.assertIn("Invalid job", self.call(*self.before, rc=1))
            self.assertIn("Invalid job", self.call("inventory", "manual", "other", "roll", "1", rc=1))
            self.assertEqual(path.read_bytes(), before)

    def test_damaged_rows_hold_with_index_and_no_mutation(self):
        self.load()
        job = self.start()
        self.call("finish", job, "stopped", "--through-layer", "1")
        history = json.loads((self.root / "jobs.json").read_text())
        db = inventory.read()
        db["jobs"].clear()
        baseline = json.dumps(db)
        row = history[0]["inventory"]["rolls"][0]
        damaged = [("slice_g", -1), ("extra_g", float("nan")), ("remaining_g", True), ("reserve_g", None),
                   ("after_g", float("inf")), ("tool", "-1"), ("slot", " "), ("roll", 3)]
        cases = [(k, dict(inventory=dict(tracked=True, rolls=[dict(row, **{k: v})]))) for k, v in damaged]
        cases += [("duplicate", dict(inventory=dict(tracked=True, rolls=[row, dict(row, tool="1")]))),
                  ("inventory", dict(inventory=None)), ("finished_at", dict(finished_at="soon")),
                  ("through_layer", dict(through_layer=-1)),
                  ("layer_e", dict(layer_e={"0": {"1": -5, "2": 10}})),
                  ("Unknown roll", dict(inventory=dict(tracked=True, rolls=[dict(row, roll="gone")])))]
        earlier = dict(id="earlier", printer="Other", state="ready")
        for word, change in cases:
            with self.subTest(word=word, change=change):
                with self.assertRaisesRegex(ValueError, f"{word}.*index 1"):
                    inventory.reconcile(db, [earlier, dict(history[0], **change)])
                self.assertEqual(json.dumps(db), baseline)
        unfinished = {k: v for k, v in history[0].items() if k != "finished_at"}
        with self.assertRaisesRegex(ValueError, "finished_at.*index 0"):
            inventory.reconcile(db, [unfinished])

    def test_missing_active_inventory_cannot_free_rolls(self):
        self.load()
        db = inventory.read()
        for state in ("reserved", "active"):
            job = dict(id="job", printer=fixture.PRIVATE.upper(), state=state)
            for change in ({}, dict(inventory={}), dict(inventory=dict(tracked=True, rolls=[]))):
                with self.subTest(state=state, change=change):
                    with self.assertRaisesRegex(ValueError, "index 0"):
                        inventory.reconcile(db, [dict(job, **change)])
            inventory.reconcile(db, [dict(job, inventory=dict(tracked=False, rolls=[], holds=[]))])
            inventory.reconcile(db, [dict(job, printer="Untracked")])
        inventory.reconcile(db, [dict(id="old", printer=fixture.PRIVATE, state="finished")])

    def test_held_conflict_does_not_block_history(self):
        self.load()
        row = self.call(*self.before)["inventory"]["rolls"][0]
        rows = [row, dict(row, tool="1")]
        job = dict(id="job", printer=fixture.PRIVATE, state="hold", inventory=dict(tracked=True, rolls=rows))
        stock_inputs.validate_history([job])
        with self.assertRaisesRegex(ValueError, "duplicate slot"):
            stock_inputs.validate_history([dict(job, state="active")])

    def test_invalid_ledger_is_never_saved(self):
        self.load()
        path = self.root / "shop.json"
        before = path.read_bytes()
        db = json.loads(before)
        db["spools"]["roll"]["remaining_g"] = -1
        with self.assertRaisesRegex(ValueError, "Invalid roll data"):
            inventory.save(db)
        self.assertEqual(path.read_bytes(), before)

    def test_legacy_padded_slots(self):
        self.load()
        self.load(key="other", slot="A2")
        path = self.root / "shop.json"
        db = json.loads(path.read_text())
        db["slots"][fixture.PRIVATE] = {" a1 ": "roll"}
        path.write_text(json.dumps(db))
        self.assertEqual(self.stock()["slots"][fixture.PRIVATE], {"A1": "roll"})
        self.call(*self.before)
        db["slots"][fixture.PRIVATE]["A1"] = "other"
        path.write_text(json.dumps(db))
        before = path.read_bytes()
        with self.assertRaises(ValueError) as caught:
            stock_inputs.read_ledger(path)
        self.assertIn("Ambiguous slot 'A1'", str(caught.exception))
        self.assertIn(repr(fixture.PRIVATE), str(caught.exception))
        self.assertEqual(path.read_bytes(), before)

    def test_production_rejects_duplicate_history_fields(self):
        self.load()
        (self.root / "jobs.json").write_text(
            '[{"id":"x","printer":"P","state":"active","state":"finished"}]')
        spec = self.root / "plan.json"
        spec.write_text(json.dumps(dict(sets=1, inventory=True, spools={"roll": {}})))
        self.assertIn("Duplicate JSON field", self.call("production", spec, rc=1))

    def test_short_and_stale(self):
        self.load(23)
        r = self.call(*self.before, "--brief", rc=2)
        self.assertAlmostEqual(r["inventory"]["rolls"][0]["margin_g"], -0.29)
        self.call("inventory", "weigh", "roll", "--gross", "300", "--tare", "200")
        self.start(stale=True)
        self.assertEqual(self.stock()["rolls"]["roll"]["remaining_g"], 99)

    def test_complete(self):
        self.load()
        j = self.start()
        self.call("inventory", "manual", "x", "roll", "1", rc=1)
        self.call("inventory", "weigh", "roll", "--gross", "340", "--tare", "200", rc=1)
        self.call("finish", j, "finished")
        self.call("finish", j, "finished", rc=1)
        self.assertEqual(self.stock()["rolls"]["roll"]["remaining_g"], 96.71)
        self.call("inventory", "measure", j, "roll", "4")
        self.call("inventory", "measure", j, "roll", "4", rc=1)
        self.assertEqual(self.stock()["rolls"]["roll"]["remaining_g"], 96)
        self.assertEqual(self.stock()["month"]["cost"], 0.08)

    def test_stop(self):
        self.load()
        j = self.start()
        self.call("finish", j, "failed")
        self.assertIn(j, self.stock()["month"]["unknown_usage"])
        self.call(*self.before, rc=2)
        self.call("inventory", "measure", j, "roll", "1.2")
        self.assertEqual(
            self.stock()["month"]["rolls"]["roll"]["failed_or_stopped_g"], 1.2
        )
        self.call(*self.before)

    def test_slot_change(self):
        self.load()
        self.call("inventory", "load", fixture.PRIVATE, "A2", "roll")
        self.assertIn("no assigned", str(self.call(*self.before, rc=2)))
        self.load(key="white", colour="white")
        self.assertIn("colour mismatch", str(self.call(*self.before, rc=2)))

    def test_tare(self):
        self.load()
        self.call("inventory", "weigh", "roll", "--gross", "300", "--tare", "200")
        self.call("inventory", "weigh", "roll", "--gross", "199", rc=1)
        self.call("inventory", "weigh", "roll", "--gross", "289")
        self.assertEqual(self.stock()["rolls"]["roll"]["remaining_g"], 89)
        row = self.call(*self.before)["inventory"]["rolls"][0]
        self.assertRegex(row["last_weighed"], r"^\d{4}-\d{2}-\d{2} ")

    def test_learning(self):
        self.load()
        for g in ("5.29", "5.29", "6.29"):
            j = self.start()
            self.call("finish", j, "ok")
            self.call("inventory", "measure", j, "roll", g)
        r = self.call(*self.before)
        self.assertAlmostEqual(r["inventory"]["rolls"][0]["extra_g"], 3)

    def test_partial(self):
        self.load()
        j = self.start()
        self.call("finish", j, "stopped", "--through-layer", "1")
        detail = self.call("inventory", "detail", j)
        self.assertAlmostEqual(detail["used"]["roll"], 2.145)
        self.assertEqual(self.stock()["rolls"]["roll"]["confidence"], "uncertain")
        self.call("inventory", "measure", j, "roll", "2.5")
        self.assertEqual(self.stock()["rolls"]["roll"]["remaining_g"], 97.5)
        self.assertFalse(self.stock()["month"]["unknown_usage"])

    def test_two_tools(self):
        self.load()
        self.load(key="pink", slot="A2", colour="#FF00FF")
        data = (
            fixture.plate(grams="2, 4")
            .replace("#000000", "#000000;#FF00FF")
            .replace("G0 X0", "T0\nG0 X0")
            .replace("G0 X5", "T1\nG0 X5")
            .replace("M83", "M83\nG1 E8")
        )
        self.gui.write_text(data)
        self.cli.write_text(data)
        result = self.call(
            *self.before, "--map", "1:A2:PLA:#FF00FF:" + fixture.BLACK, rc=2
        )
        self.assertEqual(result["gui"]["startup_positive_e_mm"], {"0": 8})
        self.assertEqual([r["extra_g"] for r in result["inventory"]["rolls"]], [1, 0])
        self.assertEqual([r["after_g"] for r in result["inventory"]["rolls"]], [97, 96])

    def test_batch(self):
        self.load(26)
        spec = self.root / "plan.json"
        spec.write_text(
            json.dumps(
                dict(
                    sets=2,
                    inventory=True,
                    spools={"roll": {}},
                    hours=4,
                    per_set={"piece": 1},
                    options={
                        "plate": [
                            dict(
                                file=self.gui.name, spools=["roll"], output={"piece": 1}
                            )
                        ]
                    },
                )
            )
        )
        result = self.call("production", spec, rc=2)
        self.assertEqual(result["options"][0]["achievable"]["sets"], 1)

    def test_move_preserves_allowances_and_accepts_zero(self):
        self.load()
        load = ("inventory", "load", fixture.PRIVATE)
        self.call(*load, "A2", "roll", "--reserve", "35")
        moved = self.call(*load, "A1", "roll")["stock"]
        self.assertEqual((moved["reserve_g"], moved["startup_g"]), (35, 1))
        reset = self.call(*load, "A1", "roll", "--startup", "0", "--reserve", "0")["stock"]
        self.assertEqual((reset["reserve_g"], reset["startup_g"]), (0, 0))
