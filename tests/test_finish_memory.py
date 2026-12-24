"""Only an explicit owner observation can seed a matching mesh project."""

import argparse
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/print-send/scripts")
)
import finish_memory as memory
import onboarding
import slices


class Memory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "spools.json"
        self.fields = dict(
            material="pla",
            nozzle=0.4,
            condition="dry",
            printer="Desk",
            slot="A2",
            colour="black",
        )
        self.live = dict(
            context_id="one",
            holds=[],
            reference=dict(machine=memory.MACHINE),
            selected=dict(preset="Test"),
        )
        self.entry = dict(setup=self.fields, history=[], context_id="one")
        self.options = argparse.Namespace(
            spool="roll",
            material="pla",
            printer=None,
            confirm=None,
            slot=None,
            colour=None,
            wall_generator=None,
            finish=None,
            seam=None,
        )
        self.surface = dict(up="+Z", kits=["linework", "contour", "seam"])
        self.doc = dict(
            errors=[],
            sha256="a" * 64,
            targets={0: [[210], [210]]},
            overrides=[],
            support_layers=[2],
            object_layer_steps=dict(min_mm=0.2, max_mm=0.2),
            rising_outer_wall_layers=[2],
            settings={
                k: [v]
                for k, v in dict(
                    printer_settings_id=memory.MACHINE,
                    curr_bed_type=memory.BED,
                    nozzle_diameter="0.4",
                    layer_height="0.2",
                    filament_type="PLA",
                    filament_colour="#000000",
                    filament_settings_id="Test",
                    wall_generator="classic",
                    enable_support="1",
                    support_type="tree(auto)",
                    support_top_z_distance="0.24",
                    support_interface_top_layers="2",
                    **slices.SEAMS["scarf"],
                ).items()
            },
        )

    def save(self, test, **changes):
        args = dict(
            test=test,
            slice=Path("unused"),
            plate=1,
            orientation="+Z",
            note="cooled",
            remember=True,
            result="pass",
            value=None,
        )
        args.update(changes)
        with patch.object(slices, "inspect", return_value=copy.deepcopy(self.doc)):
            return onboarding.record(argparse.Namespace(**args), self.entry, self.live)

    def use(self, supports=("tree", "normal")):
        self.file.write_text(json.dumps({"roll": self.entry}))
        with (
            patch.object(onboarding, "FILE", self.file),
            patch.object(onboarding, "resolve", return_value=self.live),
        ):
            return memory.lookup(self.options, self.surface, list(supports))

    def test_support_only_steps_do_not_invalidate_model_layers(self):
        src = self.file.with_name("steps.gcode")
        src.write_text("""; total layer number: 3
M109 S210
M83
; CHANGE_LAYER
; Z_HEIGHT: 0.2
; FEATURE: Outer wall
G1 X5 E1
; CHANGE_LAYER
; Z_HEIGHT: 0.36
; FEATURE: Support interface
G1 X10 E1
; CHANGE_LAYER
; Z_HEIGHT: 0.4
; FEATURE: Outer wall
G1 X15 E1
""")
        doc = slices.inspect(src)
        self.assertEqual(doc["errors"], [])
        self.assertTrue(doc["layer_steps"]["variable_after_first"])
        self.assertEqual(doc["object_layer_steps"]["min_mm"], 0.2)
        self.doc.update(
            {
                "layer_steps": doc["layer_steps"],
                "object_layer_steps": doc["object_layer_steps"],
            }
        )
        self.doc["settings"].update(
            support_style=["tree_slim"], support_object_xy_distance=["0.35"]
        )
        self.save("support")
        self.assertEqual(self.use()["settings"]["support_style"], "tree_slim")
        self.entry["history"][-1]["reuse"]["extras"]["machine_start_gcode"] = "commands"
        with self.assertRaises(ValueError):
            self.use()

    def test_allowlist(self):
        self.doc["settings"].update(
            machine_start_gcode=["anything"], nozzle_temperature=["280"]
        )
        for test in ("linework", "seam", "contour", "support-channel"):
            self.save(test)
        out = self.use()
        self.assertEqual(out["supports"], ["tree"])
        self.assertEqual(
            out["settings"],
            dict(
                wall_generator="classic",
                layer_height="0.2",
                support_type="tree(auto)",
                support_top_z_distance="0.24",
                support_interface_top_layers="2",
                **slices.SEAMS["scarf"],
            ),
        )
        self.assertEqual(len(out["evidence"]), 4)

    def test_explicit_options_and_geometry(self):
        for test in ("linework", "seam", "support"):
            self.save(test)
        self.options.seam = "back"
        self.options.wall_generator = "arachne"
        self.assertEqual(self.use(["off"])["settings"], {})
        self.options.seam = None
        self.options.wall_generator = None
        self.surface["kits"] = []
        self.assertEqual(self.use(["normal"])["settings"], {})
        self.surface["up"] = "-Z"
        self.assertEqual(self.use()["settings"], {})

    def test_require_intent_and_physical_pass(self):
        self.save("seam", remember=False)
        self.assertEqual(self.use()["settings"], {})
        for kw in (
            dict(slice=None),
            dict(orientation=None),
            dict(result="mixed"),
            dict(result="fail"),
        ):
            with self.assertRaises(ValueError):
                self.save("seam", **kw)
        for test in ("gears", "first-layer", "texture"):
            with self.assertRaises(ValueError):
                self.save(test)
        self.assertEqual(len(self.entry["history"]), 1)

    def test_recalibration_or_new_result_invalidates(self):
        for test in ("support", "support-channel"):
            self.save(test)
            self.assertTrue(self.use()["settings"])
            self.save("support", result="mixed", remember=False)
            self.assertEqual(self.use()["settings"], {})
        self.save("linework")
        self.save("dynamics", value=0.023, remember=False)
        self.assertEqual(self.use()["settings"], {})

    def test_printer_bound_profile_height(self):
        self.fields.update(model="P1S",nozzle=.6)
        self.live["reference"]=dict(machine="Bambu Lab P1S 0.6 nozzle",bed_type=memory.BED,
                                    factory_process={"layer_height":"0.3"},
                                    factory_machine={"layer_heights_mm":[.18,.24,.3]})
        self.options.reference=copy.deepcopy(self.live["reference"])
        self.doc["settings"].update(printer_settings_id=["Bambu Lab P1S 0.6 nozzle"],
                                    nozzle_diameter=["0.6"],layer_height=["0.3"])
        self.doc["object_layer_steps"]=dict(min_mm=.3,max_mm=.3)
        self.save("linework")
        self.assertEqual(self.use()["settings"],{"wall_generator":"classic"})
        self.options.reference["machine"]="Bambu Lab P1S 0.4 nozzle"
        with self.assertRaises(ValueError):
            self.use()

    def test_changed_context(self):
        self.save("linework")
        for key, value in (
            ("holds", ["unknown"]),
            ("context_id", "changed"),
            ("selected", None),
        ):
            with patch.dict(self.live, {key: value}), self.assertRaises(ValueError):
                self.use()
        for key, value in (
            ("condition", "suspect"),
            ("material", "petg"),
            ("nozzle", 0.6),
        ):
            with patch.dict(self.fields, {key: value}), self.assertRaises(ValueError):
                self.use()
        self.options.printer = "Desk"
        self.options.colour = "white"
        self.options.slot = "A2"
        with self.assertRaises(ValueError):
            self.use()

    def test_incompatible_heights(self):
        self.save("linework")
        self.doc["settings"]["layer_height"] = ["0.12"]
        with self.assertRaises(ValueError):
            self.save("contour")
        self.doc["object_layer_steps"] = dict(min_mm=0.12, max_mm=0.12)
        self.save("contour")
        self.assertEqual(self.use()["settings"], {"layer_height": "0.12"})

    def test_bad_evidence(self):
        for record, test in (
            (dict(overrides=[("1", 0, "layer_height", "0.2")]), "contour"),
            (dict(rising_outer_wall_layers=[]), "seam"),
            (dict(support_layers=[]), "support"),
        ):
            with patch.dict(self.doc, record), self.assertRaises(ValueError):
                self.save(test)
        for key, value in (
            ("curr_bed_type", "unknown"),
            ("support_top_z_distance", "0"),
            ("filament_colour", "white"),
            ("filament_settings_id", "Other"),
        ):
            with (
                patch.dict(self.doc["settings"], {key: [value]}),
                self.assertRaises(ValueError),
            ):
                self.save("support")
