import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
FF = shutil.which("ffmpeg")
PROBE = shutil.which("ffprobe")


@unittest.skipUnless(FF and PROBE, "Movie tests use real ffmpeg and ffprobe")
class WatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = dict(
            os.environ,
            PRINTMAX_HOME=temp.name,
            PRINTMAX_NO_DESKTOP="1",
            PRINTMAX_CAMERA_URL="",
            PRINTPROOF_CAMERA_URL="",
            PYTHONDONTWRITEBYTECODE="1",
        )
        self.image = self.home / "fake.jpg"
        self.picture("blue", self.image)
        self.job = "0123456789abcdef"
        (self.home / "jobs.json").write_text(
            json.dumps([dict(id=self.job, printer="Desk", state="active", clear_until=0)])
        )
        (self.home / "printlog.jsonl").write_text(json.dumps(dict(job_id=self.job, outcome="sent")) + "\n")

    def picture(self, colour, path, size="160x120"):
        subprocess.run(
            [
                FF,
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=c={colour}:s={size}",
                "-frames:v",
                "1",
                str(path),
            ],
            check=True,
        )

    def cli(self, *args, rc=0):
        run = subprocess.run(
            [sys.executable, "-B", ROOT / "printmax", *args],
            capture_output=True,
            text=True,
            env=self.env,
            timeout=25,
        )
        self.assertEqual(run.returncode, rc, run.stdout + run.stderr)
        self.assertNotIn("SECRET", run.stdout + run.stderr)
        return json.loads(run.stdout) if run.stdout else run.stderr

    def video(self, path):
        info = json.loads(
            subprocess.check_output([PROBE, "-v", "error", "-show_streams", "-of", "json", path])
        )
        self.assertEqual(len(info["streams"]), 1)
        stream = info["streams"][0]
        self.assertEqual(stream["codec_name"], "h264")
        self.assertGreaterEqual(int(stream["nb_frames"]), 2)
        return stream

    def simulate(self):
        # Intercept all camera requests locally. Leave real movie encoding in place.
        stub = self.home / "ffmpeg"
        stub.write_text("""#!/bin/sh
dest=''
camera=0
for arg in "$@"; do
  case "$arg" in rtsp:*) camera=1 ;; esac
  dest="$arg"
done
if [ "$camera" = 1 ]; then
  cp "$PRINTMAX_HOME/fake.jpg" "$dest"
else
  exec "$TEST_FFMPEG" "$@"
fi
""")
        stub.chmod(0o700)
        self.env.update(
            TEST_FFMPEG=FF,
            PATH=str(self.home) + os.pathsep + self.env["PATH"],
            PRINTMAX_CAMERA_URL="rtsp://user:SECRET@simulation.invalid/video",
        )

    def test_pending_swap_survives_timeout(self):
        start = self.cli("watch", "start", "--manual")
        key = start["id"]
        args = ["watch", "observe", key, "--state", "paused", "--layer", "1", "--source", "dialog"]
        self.assertTrue(self.cli(*args, "--swap", "external to AMS")["alert"])
        state = Path(start["directory"]) / "state.json"
        data = json.loads(state.read_text())
        data["last_observation"]["paused_at"] -= 3601
        state.write_text(json.dumps(data))
        self.assertEqual(self.cli(*args)["reason"], "pause-timeout")
        self.cli("watch", "continue", key, rc=2)
        resumed = self.cli("watch", "continue", key, "--same-job")
        self.assertEqual(resumed["last_observation"]["pending_action"]["instruction"], "external to AMS")
        self.assertEqual(self.cli(*args)["reason"], "native-swap")
        self.assertEqual(self.cli("watch", "observe", key, "--state", "warning")["reason"], "inspect-dialog")
        self.assertIsNone(self.cli("watch", "observe", key, "--state", "printing")["pending_action"])
        self.cli("watch", "finish", key)
        self.cli("watch", "continue", key, "--same-job", rc=1)

    def test_notification_preference(self):
        self.cli("watch","updates","quiet")
        job = self.cli("watch","start","--manual")
        self.assertEqual(job["updates"],"quiet")
        key = job["id"]
        pic = self.cli("watch","check",key,"--image",self.image)["photo"]
        for i in range(1,4):
            row = self.cli("watch","observe",key,"--state","printing","--layer",str(i),
                           "--photo",pic,"--visibility","obstructed")
            self.assertEqual(row["notify"], i == 3)
        self.assertEqual(row["photo_to_show"],pic)
        self.assertEqual(self.cli("watch","status",key)["last_alert"]["reason"],"camera")
        self.cli("watch","finish",key)
        other = self.cli("watch","start","--manual","--updates","detailed")
        self.assertEqual(other["updates"],"detailed")
        self.cli("watch","finish",other["id"])

    def test_independent_timer(self):
        self.simulate()
        slow = os.getenv("PRINTMAX_REAL_INTERVAL") == "1"
        args = ["watch", "start", "--job", self.job]
        if not slow:
            args += ["--interval", "1"]
        session = self.cli(*args)
        try:
            self.assertEqual(session["interval"], 30 if slow else 1)
            self.assertTrue(self.cli(*args)["timer_running"])
            self.cli("watch", "check", self.job)
            time.sleep(31 if slow else 1.2)
            status = self.cli("watch", "status", self.job)
            self.assertGreaterEqual(status["photos"], 3)
            self.assertEqual(status["inspections"], 1)
            photos = list(Path(session["directory"]).glob("*-timer-*.jpg"))
            self.assertGreaterEqual(len(photos), 2)
            self.assertNotIn("SECRET", (Path(session["directory"]) / "state.json").read_text())
        finally:
            result = self.cli("finish", self.job, "ok")
            time.sleep(1.1)
        self.assertEqual(result["state"], "ok")
        combined = self.cli("report", self.job)
        self.assertGreaterEqual(combined["monitoring"]["archive_only_frames"], 2)
        self.assertEqual(combined["monitoring"]["observations"], 0)
        self.assertTrue(combined["monitoring"]["coverage"]["alert"])
        self.assertFalse(self.cli("watch", "status", self.job)["timer_running"])
        self.video(result["watch"]["movie"])
        self.cli("watch", "check", self.job, rc=1)

    def test_observe_photos_and_finish(self):
        key = self.cli("watch", "start", "--manual")["id"]
        frame = self.cli("watch", "check", key, "--image", self.image)
        args = [
            "watch",
            "observe",
            key,
            "--state",
            "printing",
            "--layer",
            "2",
            "--photo",
            frame["photo"],
            "--visibility",
            "obstructed",
        ]
        self.assertEqual(self.cli(*args)["view"], "limited")
        self.cli("watch", "check", key, "--image", self.home / "jobs.json", rc=1)
        self.cli(*args, rc=1)
        self.cli("watch", "check", key, "--image", self.image)
        closed = self.cli("watch", "observe", key, "--state", "finished")
        self.video(closed["recording"]["movie"])
        self.assertIsNone(closed["next_check_seconds"])
        report = self.cli("watch","report",key)
        self.assertEqual(report["observations"], 2)
        self.assertEqual(report["visible"], 0)
        self.assertEqual(report["physical_yield"], "unknown")
        self.assertTrue(report["selected_frames"][0]["frame_verified"])
        self.assertEqual(report["archive_only_frames"], 1)
        Path(frame["photo"]).write_bytes(b"changed")
        self.assertIsNone(self.cli("watch","report",key)["selected_frames"][0]["file"])
        self.assertEqual(json.loads((self.home / "jobs.json").read_text())[0]["state"], "active")

    def test_camera_only_images(self):
        key = self.cli("watch", "start", "--manual")["id"]
        a = self.cli("watch", "check", key, "--image", self.image)
        self.assertFalse(a["timer_running"])
        png = self.home / "other.png"
        self.picture("red", png, "120x160")
        b = self.cli("watch", "check", key, "--image", png)
        self.assertEqual(a["photo"], b["previous"])
        self.assertRegex(Path(b["photo"]).name, r"^\d{8}T\d{6}\.\d{6}Z-check-[a-f0-9]+\.jpg$")
        result = self.cli("watch", "finish", key)
        self.assertEqual(result["photos"], 2)
        movie = Path(result["movie"])
        self.video(movie)
        # Decode the two centre pixels in order, catching loss of the final frame.
        rgb = subprocess.check_output(
            [
                FF,
                "-loglevel",
                "error",
                "-i",
                movie,
                "-vf",
                "fps=1,crop=2:2,format=rgb24",
                "-f",
                "rawvideo",
                "pipe:1",
            ]
        )
        self.assertGreater(rgb[2], 200)
        self.assertGreater(rgb[-3], 200)
        unchanged = movie.stat().st_mtime_ns
        self.cli("watch", "finish", key)
        self.assertEqual(movie.stat().st_mtime_ns, unchanged)

    def test_failed_image_and_retry(self):
        key = self.cli("watch", "start", "--manual")["id"]
        self.cli("watch", "check", key, "--image", self.home / "jobs.json", rc=1)
        png = self.home / "frame.png"
        self.picture("red", png)
        original = self.env["PATH"]
        self.env["PATH"] = ""
        for src in (png, self.image):
            self.cli("watch", "check", key, "--image", src)
        result = self.cli("watch", "finish", key, rc=2)
        self.assertEqual(result["missed"], 1)
        self.assertEqual(result["photos"], 2)
        self.assertIsNone(result["movie"])
        self.env["PATH"] = original
        self.video(self.cli("watch", "finish", key)["movie"])

    def test_inspection_timeout_finalizes_locally(self):
        self.simulate()
        session = self.cli("watch", "start", "--job", self.job)
        path = Path(session["directory"])
        try:
            self.cli("watch", "check", self.job)
            self.cli("watch", "check", self.job)
            with (path / ".lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                state = path / "state.json"
                data = json.loads(state.read_text())
                data["heartbeat"] -= 1250
                state.write_text(json.dumps(data))
            time.sleep(1.25)
            info = self.cli("watch", "status", self.job)
            self.assertEqual(info["reason"], "inspection-timeout")
            self.assertEqual(info["last_alert"]["reason"],"interrupted")
            self.assertTrue(info["coverage"]["alert"])
            self.video(info["movie"])
            self.assertEqual(json.loads((self.home / "jobs.json").read_text())[0]["state"], "active")
        finally:
            self.cli("watch", "finish", self.job)

    def test_failure_keeps_photo_and_job_log_separate(self):
        self.simulate()
        self.cli("watch", "start", "--job", self.job, "--checks-only")
        a = self.cli("watch", "check", self.job)
        self.image.unlink()
        self.cli("watch", "check", self.job, rc=1)
        status = self.cli("watch", "status", self.job)
        self.assertEqual(status["photos"], 1)
        self.assertEqual(status["missed"], 1)
        self.assertTrue(Path(a["photo"]).is_file())
        self.assertIsNone(self.cli("finish", self.job, "failed")["watch"]["movie"])
        self.assertNotIn("photo", (self.home / "printlog.jsonl").read_text())

    def test_single_inspection(self):
        a = self.cli("watch", "check", "--image", self.image)
        self.assertTrue(Path(a["photo"]).is_file())
        self.assertFalse(a["timer_running"])
        status = self.cli("watch", "status", a["id"])
        self.assertIsNone(status["movie"])
        self.assertEqual(status["reason"], "single-check")
        self.cli("watch", "finish", "../../outside", rc=1)
        self.cli("watch", "start", "--job", "bbbbbbbbbbbbbbbb", rc=1)


if __name__ == "__main__":
    unittest.main()
