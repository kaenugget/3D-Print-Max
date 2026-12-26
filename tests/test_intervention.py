import argparse
import datetime as dt
import hashlib

import math
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
for folder in ("watch", "send"):
    sys.path.insert(0, str(ROOT / f"skills/print-{folder}/scripts"))
import observations
import intervention
import slices


class Run(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.path = self.home / "0000000000000001"
        self.path.mkdir()
        self.now = dt.datetime.now(dt.timezone.utc)
        self.data = dict(
            binding=["A1", "samples", "R1"], stopped=None, observe_only=False
        )
        self.live = SimpleNamespace(
            printer="A1",
            device_job="samples",
            run="R1",
            layer=14,
            device_state="printing",
            plate_relative=True,
            control_visible=True,
        )
        self.parser = argparse.ArgumentParser()
        observations.configure(self.parser.add_subparsers())
        self.assertEqual(intervention.policy(self.home), "observe-only")
        intervention.policy(self.home, "pause-confirmed")

    def observe(self, layer, sign=None, visibility="clear", state="printing", extra=()):
        name = self.now.strftime("%Y%m%dT%H%M%S.%fZ-check.jpg")
        f = self.path / name
        f.write_bytes(name.encode())
        self.data.update(
            last_check=name, _check_digest=hashlib.sha256(f.read_bytes()).hexdigest()
        )
        args = self.parser.parse_args(
            [
                "observe",
                self.path.name,
                "--state",
                state,
                "--layer",
                str(layer),
                "--total",
                "81",
                "--photo",
                str(f),
                "--visibility",
                visibility,
                "--clock",
                self.now.isoformat(),
                "--printer",
                "A1",
                "--device-job",
                "samples",
                "--run",
                "R1",
                *(["--sign", sign] if sign else []),
                *extra,
            ]
        )
        result = observations.evaluate(args, self.path, self.data, self.now)
        self.data["last_observation"] = result
        return result

    def gate(self):
        return intervention.decide(
            self.home, self.path, self.data, self.live, self.now, None
        )

    def pair(self, sign="spaghetti"):
        self.assertEqual(self.observe(13, sign)["next_check_seconds"], 5)
        self.assertFalse(self.gate()["eligible"])
        self.now += dt.timedelta(seconds=5)
        self.observe(14, sign)

    def test_tall_watch_and_early_concern(self):
        self.data["stability_watch"] = True
        self.assertEqual(self.observe(16, extra=["--stable"])["next_check_seconds"], 300)
        self.assertEqual(self.observe(41)["next_check_seconds"], 120)
        self.assertEqual(self.observe(61)["next_check_seconds"], 60)
        row = self.observe(62, extra=["--concern", "sway"])
        self.assertEqual(row["next_check_seconds"], 5)
        self.assertTrue(row["alert"])
        self.assertEqual(self.data["_evidence"], [])
        self.assertFalse(self.gate()["eligible"])

    def test_uncertain_pause_keeps_checking(self):
        self.pair("detachment")
        self.assertTrue(self.gate()["eligible"])
        row = self.observe(14, state="unknown")
        self.assertEqual(row["next_check_seconds"], 5)
        self.assertFalse(self.data["pause_attempt"]["verified"])
        self.assertFalse(self.gate()["eligible"])

    def test_once_and_verify(self):
        self.pair()
        self.assertTrue(self.gate()["eligible"])
        self.assertFalse(self.gate()["eligible"])
        self.assertTrue(self.observe(14)["alert"])
        self.assertEqual(
            self.observe(14, state="paused")["reason"], "paused-after-attempt"
        )
        self.assertTrue(self.data["pause_attempt"]["verified"])
        self.data.pop("pause_attempt")
        self.pair()
        self.assertEqual(self.gate()["reason"], "already-claimed")

    def test_refusals(self):
        self.pair("detachment")
        for k, bad in dict(
            printer="A2",
            device_job="other",
            run="R2",
            device_state="paused",
            control_visible=False,
            plate_relative=False,
            layer=15,
        ).items():
            old = getattr(self.live, k)
            setattr(self.live, k, bad)
            r = self.gate()
            self.assertFalse(r["eligible"])
            self.assertTrue(r["alert"] and r["keep_watching"])
            setattr(self.live, k, old)
        self.data["last_observation"]["pause_layers"] = [14]
        self.assertFalse(self.gate()["eligible"])
        self.data["last_observation"]["pause_layers"] = []
        intervention.policy(self.home, "observe-only")
        self.assertFalse(self.gate()["eligible"])
        intervention.policy(self.home, "pause-confirmed")
        self.now += dt.timedelta(seconds=11)
        self.assertFalse(self.gate()["eligible"])

    def test_tampered_or_unconfirmed(self):
        self.pair()
        self.data["_evidence"][0]["clock"] = self.data["_evidence"][1]["clock"]
        self.assertFalse(self.gate()["eligible"])
        self.pair()
        (self.path / self.data["last_check"]).write_bytes(b"changed")
        self.assertFalse(self.gate()["eligible"])
        self.pair()
        self.live.run = "wrong"
        self.assertFalse(self.gate()["eligible"])
        self.live.run = "R1"
        self.observe(14, visibility="obstructed")
        self.assertFalse(self.gate()["eligible"])

    def test_watch_only(self):
        self.observe(4, visibility="obstructed", extra=["--observe-only"])
        self.pair("nozzle-blob")
        self.assertFalse(self.gate()["eligible"])
        self.assertEqual(
            intervention.prompt(self.home, self.data, self.path.name)["policy"],
            "observe-only",
        )
        self.assertEqual(intervention.policy(self.home), "pause-confirmed")
        self.assertEqual(
            self.observe(81, state="finished")["physical_yield"], "unknown"
        )

    def test_startup(self):
        self.assertEqual(
            self.observe(4, visibility="obstructed")["next_check_seconds"], 60
        )
        self.assertEqual(self.observe(15, extra=["--stable"])["next_check_seconds"], 60)
        self.assertEqual(self.observe(16)["next_check_seconds"], 600)
        self.assertEqual(
            self.observe(17, visibility="obstructed")["next_check_seconds"], 60
        )
        self.assertEqual(self.observe(18)["next_check_seconds"], 60)
        self.assertEqual(self.observe(19, state="paused")["next_check_seconds"], 60)

    def test_first_layer(self):
        def circle(x, r, kind):
            return f"; FEATURE: {kind}\nG0 X{x + r} Y0\n" + "".join(
                f"G1 X{x + r * math.cos(i * math.pi / 32):.5f} Y{r * math.sin(i * math.pi / 32):.5f} E1 F1200\n"
                for i in range(1, 65)
            )

        job = self.home / "rings.gcode"
        code = (
            "; total layer number: 1\nM83\nM109 S200\n; CHANGE_LAYER\n; Z_HEIGHT: 0.2\n"
        )
        for center in (30, 80):
            code += circle(center, 10, "Outer wall") + circle(center, 11, "Outer wall")
        job.write_text(code + circle(30, 14, "Brim"))
        report = slices.inspect(job)["footprint"]
        self.assertEqual(
            [r["separate_brim"] for r in report["narrow_rings"]],
            ["observed", "unverified"],
        )
        self.assertEqual(report["outer_feed_mm_s"], [20])
