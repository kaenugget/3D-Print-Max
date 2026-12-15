import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/print-send/scripts"))
import correction


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Correction(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.a = argparse.Namespace(
            project=base / "source.3mf",
            out=base / "copy.3mf",
            wall_generator="arachne",
            seam=None,
            plate=1,
            support_report=None,
        )
        self.catalog = Mock()
        self.catalog.audit.return_value = {"status": "match"}
        self.slice = Mock(
            return_value=dict(
                errors=[], settings={"wall_generator": ["arachne"]}, sha256="test", targets={}, overrides=[]
            )
        )
        self.source()

    def source(self, metadata=""):
        with zipfile.ZipFile(self.a.project, "w") as z:
            z.writestr(correction.CONFIG, json.dumps({"wall_generator": "classic", "keep": "test"}))
            z.writestr("Metadata/model_settings.config", f"<config><object>{metadata}</object></config>")
            z.writestr("Metadata/plate_1.gcode", "obsolete")
            z.writestr("3D/test.model", b"original")

    def run_once(self):
        return correction.run(self.a, self.catalog, self.slice, digest)

    def test_copy_and_reslice(self):
        before = digest(self.a.project)
        self.assertFalse(self.run_once()["holds"])
        self.assertEqual(digest(self.a.project), before)
        self.slice.assert_called_once()
        with zipfile.ZipFile(self.a.out) as z:
            self.assertNotIn("Metadata/plate_1.gcode", z.namelist())
            self.assertEqual(z.read("3D/test.model"), b"original")
            self.assertEqual(
                json.loads(z.read(correction.CONFIG)), {"wall_generator": "arachne", "keep": "test"}
            )
        with self.assertRaises(ValueError):
            self.run_once()

    def test_reversion(self):
        self.slice.return_value["settings"]["wall_generator"] = ["classic"]
        self.assertIn("wall-generator-unverified", self.run_once()["holds"])
        self.assertFalse(self.a.out.exists())

    def test_override_and_audit(self):
        self.source('<metadata key="wall_generator" value="classic"/>')
        with self.assertRaises(ValueError):
            self.run_once()
        self.source()
        self.catalog.audit.return_value = {"status": "unknown"}
        with self.assertRaises(ValueError):
            self.run_once()
        self.slice.assert_not_called()
