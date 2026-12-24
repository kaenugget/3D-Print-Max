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

    def test_review_precedes_slice_even_without_finish(self):
        self.source = self.folder / "letter.stl"
        self.source.write_bytes(b"mock model")
        summary = dict(inverted_shells=0, manifold=True, degenerate_faces=0,
                       uncertain_nesting=0, shells=1, overhang_area_mm2=0)
        surface = dict(kits=["linework"], recommendations=["Check lettering"], up="+Z")
        placement = dict(surface=surface, stability_risk=False, projected_overhang_mm2=0)
        calls = []

        def fake(script, cmd, *args, **kwargs):
            calls.append(cmd)
            if cmd == "check":
                self.assertIn("256,256,250",args)
                self.assertIn("0.6",args)
                return json.dumps(dict(summary=summary))
            self.assertEqual(script, prepare.CLI)
            self.assertEqual(cmd, "layout")
            self.assertIn("--surface", args)
            return json.dumps(dict(plates=[dict(placements=[dict(orientation=placement)])]))

        def run_trial(*args):
            self.assertEqual(calls, ["check", "layout"])
            self.assertEqual(args[-1], {"wall_generator": "classic"})
            raise ValueError("Missing slicer")

        choice = dict(settings=dict(wall_generator="classic"), supports=["off"], notes=[])
        ref=dict(factory_machine=dict(name="Bambu Lab P1S 0.6 nozzle", nozzle_mm=.6,
                    build_volume_mm=[256,256,250],excluded_area=[]),
                 factory_process=dict(initial_layer_print_height="0.3"),bed_type="Textured PEI Plate")
        with (patch.object(prepare, "call", side_effect=fake),
              patch.object(prepare,"mesh_reference",return_value=ref),
              patch.object(prepare.finish_memory, "lookup", return_value=choice),
              patch.object(prepare, "recipe", side_effect=run_trial)):
            result = prepare.run(self.args("--spool", "one", "--material", "pla"))
        self.assertEqual(result["state"], "hold")
        self.assertEqual(result["cosmetic_review"]["kits"], ["linework"])
        self.assertEqual(self.source.read_bytes(), b"mock model")

    def test_no_spool_settings_on_existing_project(self):
        with self.assertRaisesRegex(ValueError, "Keep the project"):
            prepare.run(self.args("--spool", "one"))
        self.assertFalse((self.folder / "out").exists())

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
