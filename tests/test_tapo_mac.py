"""Run explicitly on a Mac with Screen Recording access. Opens a synthetic test window."""

import json
import os
import plistlib
import subprocess
import sys
import shutil
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "skills/print-watch/scripts/tapo.swift"


@unittest.skipUnless(
    sys.platform == "darwin" and os.getenv("PRINTMAX_TEST_WINDOW") == "1", "opt-in macOS window"
)
class MacWindow(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        app = self.tmp / "Sample.app" / "Contents"
        exe = app / "MacOS" / "Sample"
        exe.parent.mkdir(parents=True)
        bundle = "org.printmax.fixture" + str(os.getpid())
        self.bundle = bundle
        (app / "Info.plist").write_bytes(
            plistlib.dumps(
                dict(
                    CFBundleIdentifier=bundle,
                    CFBundleExecutable="Sample",
                    CFBundleName="Sample",
                    CFBundlePackageType="APPL",
                )
            )
        )
        subprocess.run(["swiftc", ROOT / "tests/fixtures/tapo_window.swift", "-o", exe], check=True)
        self.helper = self.tmp / "capture.swift"
        self.helper.write_text(SOURCE.read_text().replace('"com.tplink.tapo"', json.dumps(bundle)))
        self.app = subprocess.Popen([exe, self.tmp])
        self.addCleanup(self.close_app)
        time.sleep(1.5)

    def close_app(self):
        if self.app.poll() is None:
            self.app.terminate()
            self.app.wait(timeout=5)

    def helper_call(self, *args, error=None):
        p = subprocess.run(["swift", self.helper, *args], capture_output=True, timeout=15)
        if error:
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(error, p.stderr.decode())
            self.assertEqual(p.stdout, b"")
        else:
            self.assertEqual(p.returncode, 0, p.stderr.decode())
        return p.stdout

    def action(self, action):
        (self.tmp / "action").write_text(action)
        time.sleep(0.4)

    def test_studio_picker_to_movie(self):
        self.helper.write_text(SOURCE.read_text().replace('"com.bambulab.bambu-studio"', json.dumps(self.bundle)))
        self.picker_to_movie("studio")

    def test_picker_to_movie(self):
        self.picker_to_movie("tapo")

    def picker_to_movie(self, source):
        scripts = self.tmp / "scripts"
        shutil.copytree(SOURCE.parent, scripts, ignore=shutil.ignore_patterns("__pycache__"))
        demo = (ROOT / "tests/fixtures/tapo_window.swift").read_text().split("let app =")[0]
        drag = (ROOT / "tests/fixtures/tapo_drag.txt").read_text()
        anchor = "panel.makeFirstResponder(view)"
        code = self.helper.read_text()
        self.assertIn(anchor, code)
        (scripts / "tapo.swift").write_text(demo + code.replace(anchor, anchor + "\n" + drag))
        env = dict(
            os.environ,
            PRINTMAX_HOME=str(self.tmp),
            PRINTMAX_CAMERA_URL="rtsp://invalid.invalid",
            PRINTPROOF_CAMERA_URL="",
            PYTHONDONTWRITEBYTECODE="1",
        )

        def run(*args, rc=0):
            r = subprocess.run(
                [sys.executable, scripts / "watch.py", *args],
                capture_output=True,
                text=True,
                env=env,
                timeout=25,
            )
            self.assertEqual(r.returncode, rc, r.stderr + r.stdout)
            return json.loads(r.stdout) if r.stdout else r.stderr

        session = run("start", "--" + source)
        key = session["id"]
        try:
            self.assertEqual(session["interval"], 30)
            self.assertEqual(session["source"], source)
            self.assertNotIn("signature", json.dumps(session))
            self.assertTrue(session["timer_running"])
            time.sleep(1.8)
            run("check", key)
            check = run("check", key)
            self.assertEqual(check["health"], "possibly-frozen")
            self.action("resize")
            self.assertIn("resized", run("check", key, rc=1))
            self.assertEqual(run("status", key)["missed"], 1)
            recovered = run("reselect", key, "--crop", "100,100,480,270")
            self.assertEqual(recovered["health"], "image-saved")
        finally:
            result = run("finish", key)
        self.assertGreaterEqual(result["photos"], 4)
        self.assertTrue(result["encoded"])
        subprocess.run(
            ["ffmpeg", "-v", "error", "-xerror", "-i", result["movie"], "-f", "null", "-"], check=True
        )

    def test_crop(self):
        self.assertEqual(json.loads(self.helper_call("status")), dict(width=680, height=465))
        b = self.helper_call("bind", "[100,100,480,270]").decode()
        self.helper_call("bind", "[0,0,680,465]", error="selection")
        frame = self.helper_call("photo", b)
        self.assertTrue(frame.startswith(b"\xff\xd8"))
        # The selected field is teal/white. Any pink window surround indicates a crop error.
        rgb = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                "pipe:0",
                "-vf",
                "scale=480:270",
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
                "pipe:1",
            ],
            input=frame,
        )
        self.assertEqual(len(rgb), 480 * 270 * 3)
        self.assertTrue(all(r - g < 55 for r, g in zip(rgb[::3], rgb[1::3])))
        self.assertGreater(rgb[(40 * 480 + 60) * 3], 220)
        self.assertLess(rgb[(40 * 480 + 390) * 3], 60)
        self.action("move")
        self.assertEqual(self.helper_call("photo", b), frame)
        self.action("blank")
        self.helper_call("photo", b, error="blank")
        self.action("away")
        self.helper_call("photo", b, error="changed substantially")
        self.action("resize")
        self.helper_call("photo", b, error="resized")
        self.close_app()
        self.helper_call("photo", b, error="Open Tapo")


if __name__ == "__main__":
    unittest.main()
