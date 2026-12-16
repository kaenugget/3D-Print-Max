"""Exercise the portable distribution in disposable profiles with no real client or printer."""

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/print-send/scripts"))
import model_check
import skill_install
import skill_update


class Distribution(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "my data"
        self.env = dict(
            os.environ,
            HOME=str(self.root),
            USERPROFILE=str(self.root),
            PYTHONUTF8="1",
            PRINTMAX_HOME=str(self.db),
            PRINTMAX_FACTORY=str(self.root / "empty"),
            PRINTMAX_STUDIO=str(self.root / "empty"),
        )
        self.first = self.root / ".agents/skills"
        self.second = self.root / ".claude/skills"

    def cli(self, *args, folder=None, rc=0):
        script = folder / "print-send/scripts/printmax.py" if folder else ROOT / "printmax"
        proc = subprocess.run(
            [sys.executable, "-B", script, *args],
            cwd=self.root,
            env=self.env,
            text=True,
            encoding="utf-8",
            check=False,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, rc, proc.stderr or proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)
        return proc.stdout if not rc else proc.stderr

    def test_autodetection(self):
        with (
            patch.object(Path, "home", return_value=self.root),
            patch("shutil.which", return_value=None),
        ):
            with self.assertRaises(ValueError):
                skill_install.targets([])
            for folder in (".cursor", ".config/opencode", ".gemini", ".cline", ".claude", ".codex"):
                (self.root / folder).mkdir(parents=True)
            found = skill_install.targets([])
            self.assertEqual(set(found), {self.first, self.second, self.root / ".cline/skills"})
            self.assertCountEqual(found[self.first], ["codex", "opencode", "cursor"])
        self.cli("install", "codex", "opencode", "cursor", "cline", "--dry-run")
        self.assertFalse(self.first.exists())
        self.cli("uninstall", "auto", rc=1)
        self.cli("install", "nobody", rc=1)

    def test_memory_between_assistants(self):
        self.cli("install", "codex", "claude")

        def client(folder, *args):
            return json.loads(self.cli(*args, folder=folder))

        client(
            self.first,
            "owner",
            "--mode",
            "expert",
            "--hardware",
            "disc",
            "--kind",
            "magnet",
            "--diameter-mm",
            "5.98",
            "--height-mm",
            "2",
        )
        client(
            self.first,
            "onboard",
            "--spool",
            "roll",
            "--brand",
            "Test",
            "--colour",
            "black",
            "--material",
            "pla",
            "--slot",
            "A1",
            "--nozzle",
            "0.4",
            "--model",
            "A1",
            "--printer",
            "Desk",
            "--range",
            "200",
            "230",
            "--condition",
            "dry",
        )
        client(
            self.first,
            "filament",
            "record",
            "roll",
            "temperature",
            "pass",
            "--value",
            "215",
            "--note",
            "private wording",
        )
        client(
            self.first,
            "trial",
            "colour",
            "--slice",
            str(ROOT / "examples/agent-check/artwork.gcode.txt"),
            "--setup",
            "sample",
            "--result",
            "fail",
            "--setting",
            "depth_mm",
            "--value",
            ".28",
            "--note",
            "private wording",
        )
        before = skill_install.fingerprint(self.db)
        brief = client(self.second, "memory")
        self.assertNotIn("labels", brief)
        self.assertEqual(brief["mode"], "expert")
        self.assertEqual(brief["local_store"], client(self.first, "memory")["local_store"])
        self.assertEqual(client(self.second, "memory", "--list")["labels"]["spools"], ["roll"])
        args = ("memory", "--spool", "roll", "--case", "colour", "--hardware", "disc")
        data = client(self.second, *args)
        self.assertNotIn("private wording", json.dumps(data))
        self.assertEqual(data["hardware"]["diameter_mm"], 5.98)
        self.assertEqual(data["trials"][0]["failed"], 1)
        self.assertEqual(data["spool"]["owner_reported_settings"], {"nozzle_temperature": 215})
        self.assertEqual(before, skill_install.fingerprint(self.db))
        client(self.second, "filament", "record", "roll", "temperature", "fail", "--note", "poor result")
        self.assertFalse(client(self.first, *args)["spool"]["owner_reported_settings"])
        self.env["PRINTMAX_HOME"] = str(self.root / "different")
        self.assertNotEqual(brief["local_store"], client(self.second, "memory")["local_store"])
        self.assertFalse(client(self.second, "memory")["counts"]["spools"])
        self.assertTrue(client(self.first, "library", "snap")["files"])

    def test_rollback(self):
        grouped = {self.first: ["codex"], self.second: ["claude"]}
        rename = Path.rename

        def fail_once(src, dst):
            if dst == self.second / "print-model":
                raise OSError("Injected rename failure")
            return rename(src, dst)

        with (
            contextlib.redirect_stdout(io.StringIO()),
            patch.object(Path, "rename", fail_once),
            self.assertRaisesRegex(OSError, "Injected"),
        ):
            skill_install.apply(grouped)
        for folder in grouped:
            self.assertFalse(list(folder.iterdir()))

    def wheel(self, version="0.8.0", extra=None):
        path = self.root / "local.whl"
        with zipfile.ZipFile(path, "w") as z:
            for name, paths in skill_install.snapshot(ROOT / "skills").items():
                for rel, src in paths.items():
                    dest = "printmax_cli/skills/" + name + "/" + rel
                    if name == "print-send" and rel == "VERSION":
                        z.writestr(dest, version)
                    else:
                        z.write(src, dest)
            if extra:
                # Write a portable placeholder, then put the literal bytes in both ZIP headers.
                original = ("printmax_cli/skills/print-guide/" + extra).encode()
                marker = b"x" * len(original)
                z.writestr(marker.decode(), "no")
        if extra:
            payload = path.read_bytes()
            self.assertEqual(payload.count(marker), 2)
            path.write_bytes(payload.replace(marker, original))
        return ["--wheel", str(path), "--sha256", hashlib.sha256(path.read_bytes()).hexdigest()]

    def test_update_all_or_none(self):
        self.cli("install", "codex", "claude")
        self.cli("owner", "--mode", "expert")
        before = skill_install.fingerprint(self.db)
        wheel = self.wheel()
        marker = self.first / "print-send/VERSION"
        original = marker.read_bytes()
        self.cli("update", *wheel[:-1], "0" * 64, rc=1)
        self.cli("update", *wheel, "--check")
        self.assertEqual(marker.read_bytes(), original)
        notes = self.second / "print-fit/local.md"
        notes.write_text("private")
        self.cli("update", *wheel, rc=1)
        self.assertEqual(marker.read_bytes(), original)
        notes.unlink()
        self.cli("update", *wheel, folder=self.first)
        self.assertEqual(self.cli("--version", folder=self.second).strip(), "0.8.0")
        self.cli("update", *self.wheel("0.7.0"))
        self.assertEqual(marker.read_text(), "0.8.0")
        self.cli("uninstall", "codex", "claude")
        self.assertEqual(before, skill_install.fingerprint(self.db))

    def test_release_policy(self):
        def release(tag, beta, digest=True):
            version = tag.replace("-beta.", "b")
            return {
                "tag_name": "v" + tag,
                "draft": False,
                "prerelease": beta,
                "assets": [
                    {
                        "state": "uploaded",
                        "name": f"three_d_print_max-{version}-py3-none-any.whl",
                        "digest": "sha256:" + "1" * 64 if digest else None,
                    }
                ],
            }

        releases = [
            release("0.9.0-beta.2", True),
            release("0.8.0", False),
            release("0.9.0-beta.10", True),
            dict(release("1.0.0", False), draft=True),
        ]
        with patch.object(skill_update, "fetch", return_value=json.dumps(releases)):
            self.assertEqual(skill_update.latest(False)[0], "0.9.0-beta.10")
            self.assertEqual(skill_update.latest(True)[0], "0.8.0")
        with (
            patch.object(
                skill_update, "fetch", return_value=json.dumps([release("1.0.0", False, False)])
            ),
            self.assertRaises(ValueError),
        ):
            skill_update.latest(False)
        for extra in ("../../escape", "case\\file", "C:drive", "NUL.txt", "con.x.md", "COM3", "a\0b"):
            with self.subTest(name=extra), tempfile.TemporaryDirectory() as tmp:
                wheel = self.wheel(extra=extra)
                with self.assertRaisesRegex(ValueError, "archive path"):
                    skill_update.unpack(Path(wheel[1]).read_bytes(), wheel[3], Path(tmp) / "skills")
        self.assertFalse((self.root / "escape").exists())

    def test_chat_and_scoring(self):
        out = self.root / "chat.md"
        self.cli("chat-pack", "--out", out)
        self.cli("chat-pack", "--out", out, rc=1)
        packet = json.loads(self.cli("benchmark", "--export"))
        self.assertEqual(out.read_text(encoding="utf-8"), packet["guide"])
        self.assertNotIn("expected", packet["questions"]["mapping"])
        answers = {k: case[2] for k, case in model_check.CASES.items()}

        def save(model):
            p = self.root / model
            p.write_text(
                json.dumps(
                    {
                        "model": model,
                        "answers": answers,
                        "suite": packet["suite"],
                        "guide_sha256": packet["guide_sha256"],
                    }
                )
            )
            return p

        first = save("first")
        answers.pop("depth")
        answers["mapping"] = "A"
        other = save("second")
        run = subprocess.run(
            [sys.executable, "-B", ROOT / "printmax", "benchmark", "--answers", first, other],
            text=True,
            check=False,
            capture_output=True,
            env=self.env,
        )
        self.assertEqual(run.returncode, 2, run.stderr)
        full, partial = json.loads(run.stdout)["results"]
        self.assertEqual(full["correct"], full["total"])
        self.assertEqual(partial["correct"], full["total"] - 2)
        self.assertEqual(partial["missing"], 1)
        self.assertFalse(self.db.exists())
        with self.assertRaises(ValueError):
            model_check.unique([("x", "A"), ("x", "B")])

    def test_local_grading_uses_synthetic_questions(self):
        self.db.mkdir()
        (self.db / "owner.json").write_text("not-for-export")
        with patch.object(model_check.http.client, "HTTPConnection") as connect:
            reply = connect.return_value.getresponse.return_value
            reply.status = 200

            def respond(answers):
                reply.read.return_value = json.dumps(
                    {"choices": [{"message": {"content": json.dumps(answers)}}]}
                )

            respond({k: v[2] for k, v in model_check.CASES.items()})
            result = model_check.infer("test", 11434, True)
            self.assertEqual(result["correct"], len(model_check.CASES))
            connect.assert_called_once_with("127.0.0.1", 11434, timeout=180)
            method, endpoint, body, _headers = connect.return_value.request.call_args.args
            self.assertEqual((method, endpoint), ("POST", "/v1/chat/completions"))
            self.assertIn("response_format", json.loads(body))
            self.assertNotIn("not-for-export", body)
            self.assertNotIn("expected", body)
            respond({})
            with self.assertRaises(ValueError):
                model_check.infer("test", 11434, False)
