import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/print-send/scripts"))
import prepare
import slices


class Preparation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.source = self.folder / "opaque.3mf"
        with zipfile.ZipFile(self.source, "w") as z:
            z.writestr("Metadata/project_settings.config", json.dumps(dict(
                printer_settings_id="Printer", filament_colour=["#000000", "#00ff00", "#ff0000"],
                filament_settings_id=["black", "glow", "unused"], machine_start_gcode="custom")))
            z.writestr("Metadata/model_settings.config", '<config><object id="1"><metadata key="name" value="Loop"/><metadata key="extruder" value="2"/></object></config>')
            z.writestr("3D/3dmodel.model", '<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><metadata name="Author">secret</metadata><metadata name="License">Keep</metadata><resources><object id="1"><mesh/></object></resources></model>')
        self.parser = argparse.ArgumentParser()
        prepare.configure(self.parser.add_subparsers())

    def args(self, *more):
        return self.parser.parse_args(["prepare", str(self.source), "--out", str(self.folder/"out"), *more])

    def test_generic_share_keeps_rights_and_used_colour(self):
        original = self.source.read_bytes()
        check = dict(summary=dict(inverted_shells=0, manifold=True, degenerate_faces=0,
                                  uncertain_nesting=0, shells=1, overhang_area_mm2=0))
        call = prepare.call
        with patch.object(prepare, "call", side_effect=lambda script,cmd,*args,**kw:
                          json.dumps(check) if cmd=="check" else call(script,cmd,*args,**kw)):
            result = prepare.run(self.args("--share"))
        self.assertEqual(result["state"], "hold")
        report = json.loads(Path(result["report"]).read_text())
        self.assertEqual(report["project"]["scripts"], ["machine_start_gcode"])
        self.assertEqual(report["share"]["metadata_fields"], ["License"])
        self.assertEqual(report["share"]["palette"], ["#00FF00FF"])
        self.assertEqual(report["share"]["parts"], ["Loop"])
        self.assertEqual(report["share"]["config_entries"], [])
        self.assertEqual(original, self.source.read_bytes())
        self.assertEqual(original, (self.folder/"out/input.3mf").read_bytes())
        with self.assertRaises(ValueError):
            prepare.run(self.args())

    def test_reject_unbound_plate_and_implicit_project_edit(self):
        for args in (["--plate", "2", "--final", str(ROOT/"README.md")], ["--material", "pla"]):
            with self.assertRaises(ValueError):
                prepare.run(self.args(*args))

    def test_scarf_needs_explicit_override_and_matching_export(self):
        cfg = dict(slices.SEAMS["scarf"])
        actual = {k:[v] for k,v in cfg.items()}
        info = dict(settings=actual, targets={}, overrides=[])
        self.assertIn("scarf-ramp-unverified", slices.review_settings(cfg, info, seam="scarf")["issues"])
        info["rising_outer_wall_layers"] = [2]
        self.assertEqual(slices.review_settings(cfg, info, seam="scarf")["issues"], [])
        actual["seam_slope_type"] = ["none"]
        cfg["override_filament_scarf_seam_setting"] = "0"
        info["overrides"] = [("1", 1, "seam_position", "back")]
        self.assertEqual(set(slices.review_settings(cfg, info, seam="scarf")["issues"]), {
            "seam-unverified-seam_slope_type", "seam-unverified-override_filament_scarf_seam_setting",
            "seam-override-seam_position"})

    def test_solid_pattern_and_override(self):
        actual = dict(wall_generator=["arachne"], sparse_infill_density=["100%"],
                      sparse_infill_pattern=["cubic"])
        info = dict(settings=actual, targets={}, overrides=[("1", 0, "wall_generator", "classic")])
        result = slices.review_settings(dict(wall_generator="arachne"), info)
        self.assertEqual(result["issues"], ["solid-infill-pattern-review", "wall-generator-override"])
