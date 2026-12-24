import json
import os
import unittest
import test_printmax as base


class Owner(unittest.TestCase):
    setUp = base.Max.setUp
    call = base.Max.call
    approval = base.Max.approval
    store = base.Max.store

    def run_job(self, outcome="ok"):
        job = self.call(*self.before, "--case", "grip sleeve", "--setup", "upright lot 1")["job"]["id"]
        self.call("clear", job, "clear")
        self.call(
            "reserve",
            job, "--approval", self.approval(job,45),
            "--idle",
            "--go",
            "--gui",
            self.gui,
            "--flow-cal",
            "auto",
            "--leveling",
            "on",
            "--bed-temp",
            "45",
        )
        self.call("active", job, "--observed-job", base.PRIVATE, "--device-state", "printing")
        self.call("review", job, "--check", "grip=pass", "--note", "early", rc=1)
        final = self.call("finish", job, outcome)
        self.assertEqual(final["physical_review"]["checks"], {})
        self.assertEqual(
            set(final["physical_review"]["pending"]), {"grip", "magnet", "exposure", "texture", "supports", "insertion", "play", "release"}
        )
        return job

    def test_outcomes(self):
        one, two = self.run_job(), self.run_job()
        logs = [self.root / k for k in ("jobs.json", "printlog.jsonl")]
        before = [p.read_bytes() for p in logs]
        for key in (one, two, one):
            r = self.call(
                "review",
                key,
                "--check",
                "grip=pass",
                "--check",
                "magnet=mixed",
                "--note",
                "PRIVATE OBSERVATION",
            )
            self.assertEqual(r["revisions"], 1)
            self.assertEqual(len(r["pending"]), 6)
        self.assertEqual(before, [p.read_bytes() for p in logs])
        self.assertNotIn("PRIVATE OBSERVATION", json.dumps(self.call("feedback", "--last-job")))

        def recall(setup="upright lot 1"):
            return self.call(*self.before, "--case", "grip sleeve", "--setup", setup)["learning"]["checks"]

        same = recall()
        self.assertEqual(same["grip"]["repeat"], {"pass": 2})
        self.assertIn("Repeated", same["grip"]["advice"])
        self.assertIn("failures", same["magnet"]["advice"])
        self.assertEqual(recall("upright lot 2")["grip"]["repeat"], {})
        self.call("review", one, "--check", "grip=fail", "--note", "Retention lost")
        self.assertEqual(recall()["grip"]["repeat"], {"pass": 1, "fail": 1})
        self.assertEqual(len(self.call("learn", "--feature", "grip")["jobs"]), 2)
        other = self.call(*self.before, "--case", "new connector", "--feature", "magnet")["learning"][
            "checks"
        ]
        self.assertEqual(other["magnet"]["other"], {"mixed": 2})
        self.assertEqual(other["magnet"]["repeat"], {})
        self.assertNotIn("grip", other)
        self.gui.write_text(base.plate() + "; different bytes")
        self.assertEqual(recall()["grip"]["repeat"], {})
        self.call("review", one, "--check", "grip=fail", "--check", "grip=pass", "--note", "no", rc=1)

    def test_failure(self):
        job = self.run_job("failed")
        self.call("review", job, "--check", "grip=pass", "--note", "no", rc=1)
        r = self.call("review", job, "--check", "adhesion=fail", "--note", "corner lifted")
        self.assertEqual(r["printer_outcome"], "failed")

    def test_legacy(self):
        log = self.root / "printlog.jsonl"
        entry = dict(job="Sleeve", printer="A1", time="00:51", outcome="ok")
        log.write_text(json.dumps(entry) + "\n")
        key = self.call("learn", "--printer", "A1")["jobs"][0]["id"]
        self.assertFalse(self.call("review", key, "--check", "grip=mixed", "--note", "loose")["slice_bound"])
        self.assertEqual(log.read_text(), json.dumps(entry) + "\n")
        log.write_text(log.read_text() * 2)
        self.call("review", key, rc=1)

    def test_sleeve_estimate(self):
        self.gui.write_text(base.plate(702, "1h 52m", 19.66))
        self.cli.write_text(base.plate(702, "2h 2m", 19.87))
        r = self.call(*self.before, rc=2)
        self.assertEqual(r["studio_estimate"], dict(layers=702, seconds=6720, grams=19.66))
        self.assertEqual(r["job"]["state"], "hold")
        self.assertIn("seconds", r["differences"])

    def test_discover(self):
        key = self.call(*self.before)["job"]["id"]
        path = self.root / "today" / "1200#42#abc" / "Metadata"
        path.mkdir(parents=True)
        for index, at in ((0, 500), (58, 50), (11, 600)):
            f = path / f".42.{index}.gcode"
            f.write_text(base.plate())
            os.utime(f, (at, at))
        (path / ".42.12.gcode").symlink_to(self.gui)
        (path / ".41.99.gcode").write_text("wrong")
        args = ["discover", "--root", self.root, "--pid", "42", "--job", key]
        self.assertEqual(self.call(*args)["file"], str(f))
        self.call(*args, "--since", "601", rc=1)
        f.write_text(base.plate(3))
        self.assertFalse(self.call(*args, rc=2)["job_matches"])
        os.utime(f, (500, 500))
        self.call(*args, rc=1)
