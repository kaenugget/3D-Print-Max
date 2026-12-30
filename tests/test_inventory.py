import json
import unittest

import test_printmax as fixture


class Inventory(unittest.TestCase):
    setUp = fixture.Max.setUp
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

    def start(self, stale=False):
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
                "printing",
            )
        return j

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
