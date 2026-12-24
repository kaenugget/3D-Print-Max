import argparse
import datetime as dt
import json
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/print-watch/scripts"))
import observations as obs


class Adaptive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.now = dt.datetime.now(dt.timezone.utc).replace(hour=12, minute=30, second=29)
        p = argparse.ArgumentParser()
        obs.configure(p.add_subparsers())
        self.p = p
        self.data = {}

    def step(self, *fields):
        args = self.p.parse_args(["observe", "0123456789abcdef", *fields])
        row = obs.evaluate(args, self.path, self.data, self.now)
        self.data["last_observation"] = row
        return row

    def test_plan(self):
        def delay(state, n, *more):
            return self.step("--state", state, "--layer", str(n), *more)["next_check_seconds"]

        self.assertEqual(delay("printing", 2, "--total", "702", "--pause-layer", "31"), 60)
        self.assertEqual(delay("printing", 7, "--remaining", "6600"), 60)
        self.assertEqual(delay("printing", 28), 60)
        self.assertEqual(delay("paused", 31, "--source", "dialog"), 180)
        self.now += dt.timedelta(minutes=13)
        self.assertEqual(delay("printing", 32), 5)
        self.assertEqual(delay("printing", 691, "--remaining", "43"), 43)
        self.assertEqual(delay("printing", 702), 60)
        self.assertIsNone(delay("finished", 702))

    def test_pause(self):
        self.step("--state", "paused", "--layer", "31", "--pause-layer", "31")
        self.now += dt.timedelta(minutes=60)
        self.assertEqual(self.step("--state", "paused", "--layer", "31")["reason"], "pause-timeout")
        self.assertEqual(self.step("--state", "paused", "--layer", "33")["reason"], "unexpected-pause")
        self.assertTrue(self.step("--state", "warning", "--source", "dialog")["alert"])
        with self.assertRaises(ValueError):
            self.step("--state", "finished", "--source", "unavailable")

    def test_overlay(self):
        name = self.now.strftime("%Y%m%dT%H%M%S.%fZ-check-123.jpg")
        self.data.update(last_check=name, _overlay=self.now.astimezone().strftime("%H:%M:%S"))
        photo = self.path / name
        photo.touch()
        self.data["_check_digest"] = hashlib.sha256(b"").hexdigest()

        def view(vis, *args):
            return self.step("--state", "printing", "--visibility", vis, "--photo", str(photo), *args)

        self.assertEqual(view("obstructed")["view"], "limited")
        self.assertEqual(view("clear")["view"], "visible")
        self.assertEqual(view("clear")["adhesion"], "unassessed")
        self.assertEqual(
            view("clear", "--clock", (self.now - dt.timedelta(days=1)).isoformat())["camera_clock"],
            "clock-mismatch",
        )
        self.now += dt.timedelta(minutes=4)
        self.assertEqual(view("clear")["camera_clock"], "old-photo")
        self.data["last_check_health"] = "possibly-frozen"
        self.assertEqual(view("clear")["view"], "unverified")
        with self.assertRaises(ValueError):
            view("clear", "--photo", "different.jpg")

    def test_observe_closes_only_matching_watch(self):
        def cli(*args):
            return json.loads(
                subprocess.check_output(
                    [sys.executable, "-B", ROOT / "printmax", "watch", *args],
                    env=dict(
                        os.environ,
                        PRINTMAX_HOME=str(self.path),
                        PRINTMAX_CAMERA_URL="",
                        PRINTPROOF_CAMERA_URL="",
                    ),
                )
            )

        key = cli("start", "--manual")["id"]
        second = cli("start", "--manual")["id"]
        cli("observe", key, "--state", "printing", "--total", "702", "--layer", "702")
        self.assertIsNone(cli("status", key)["stopped"])
        self.assertTrue(cli("observe", key, "--state", "finished")["recording"]["stopped"])
        self.assertIsNone(cli("status", second)["stopped"])
        cli("finish", second)
        self.assertFalse((self.path / "printlog.jsonl").exists())
        self.assertEqual(
            len((self.path / "watches" / key / "observations.jsonl").read_text().splitlines()), 2
        )

    def test_blind_streak_notification_modes_and_first_resume(self):
        self.data["updates"] = "quiet"
        def check(n, state="printing", visible=False, *extra):
            self.now += dt.timedelta(seconds=60)
            name = self.now.strftime("%Y%m%dT%H%M%S.%fZ-check-123abc.jpg")
            pic = self.path/name
            pic.write_bytes(name.encode())
            self.data.update(last_check=name, _check_digest=hashlib.sha256(pic.read_bytes()).hexdigest(),
                             _overlay=self.now.astimezone().strftime("%H:%M:%S"))
            return self.step("--state",state,"--photo",str(pic),"--visibility","clear" if visible else "obstructed",
                             "--total","702","--layer",str(n),"--pause-layer","31",*extra)
        self.assertFalse(check(1)["notify"])
        self.assertFalse(check(2)["alert"])
        row = check(3)
        self.assertTrue(row["notify"] and row["alert"])
        self.assertIn("camera-limited", row["events"])
        self.assertEqual(check(4)["unseen"],4)
        self.assertEqual(check(13,"printing",True,"--sign","spaghetti")["next_check_seconds"],5)
        self.data["updates"]="smart"
        self.assertTrue(check(14,"printing",True,"--stable")["notify"])
        self.assertFalse(check(15,"printing",True)["notify"])
        self.assertTrue(check(31,"paused",True)["alert"])
        check(31,"unknown")
        row = check(32,"printing",True)
        self.assertEqual((row["reason"], row["next_check_seconds"]),("post-resume",5))
        self.assertEqual(check(33,"printing",True)["next_check_seconds"],60)
        self.assertEqual(check(34,"printing",True,"--stable")["next_check_seconds"],600)
        self.data["updates"]="detailed"
        self.assertTrue(check(35,"printing",True)["photo_to_show"])
        self.assertEqual(check(702,"finished")["physical_yield"], "unknown")

    def test_timer_photos_cannot_hide_missed_inspections(self):
        import watch_report as reports
        from unittest.mock import patch
        data = dict(mode="timer", heartbeat=100, due_at=160, photos=400)
        with patch.object(reports, "desktop", return_value="requested"):
            self.assertFalse(reports.watchdog(self.path,data,159))
            self.assertTrue(reports.watchdog(self.path,data,166))
            self.assertFalse(reports.watchdog(self.path,data,220))
        self.assertEqual(len((self.path/"alerts.jsonl").read_text().splitlines()),1)
        self.assertTrue(reports.health(data,159,False)["recorder_missing"])
        self.assertEqual(reports.health(data,184,True)["overdue_seconds"],24)
