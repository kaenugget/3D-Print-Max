"""Portable printer and nozzle checks using a miniature Studio installation."""

import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/print-send/scripts"))
import finishing
import hardware
import onboarding
import prepare
import settings
import slices


class Printers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bbl = self.root / "profiles/BBL"
        self.enterContext(
            patch.dict(
                os.environ, PRINTMAX_FACTORY=str(self.bbl), PRINTMAX_STUDIO=tmp.name, PRINTMAX_HOME=tmp.name
            )
        )
        self.name = "Bambu Lab P1S 0.6 nozzle"
        self.process = "0.30mm Standard @BBL X1C 0.6 nozzle"
        self.machine = dict(
            printer_model="Bambu Lab P1S",
            printer_variant="0.6",
            nozzle_diameter=["0.6"],
            printable_area=["0x0", "256x0", "256x256", "0x256"],
            printable_height="250",
            min_layer_height=["0.12"],
            max_layer_height=["0.42"],
            default_print_profile=self.process,
        )
        self.rules = dict(
            layer_height="0.3",
            initial_layer_print_height="0.3",
            wall_loops="2",
            sparse_infill_density="15%",
            top_shell_layers="3",
            bottom_shell_layers="3",
            compatible_printers=[self.name],
            support_top_z_distance="0.2",
        )
        self.spool = dict(
            nozzle_temperature=["215"],
            nozzle_temperature_initial_layer=["220"],
            filament_max_volumetric_speed=["12"],
            textured_plate_temp=["55"],
            textured_plate_temp_initial_layer=["60"],
            compatible_printers=[self.name],
        )
        self.write("machine", self.name, self.machine)
        self.write("process", self.process, self.rules)
        self.write("filament", "template", self.spool)
        self.write("filament/P1S", "Generic PLA", dict(include=["template"]))

    def write(self, kind, name, data, folder=None):
        f = (folder or self.bbl) / kind / (name + ".json")
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_text(json.dumps(dict(name=name, **data)))

    def cli(self, *args, rc=0):
        cp = subprocess.run(
            [sys.executable, "-B", str(ROOT / "printmax"), *args], text=True, capture_output=True
        )
        self.assertEqual(cp.returncode, rc, cp.stderr or cp.stdout[:300])
        return json.loads(cp.stdout)

    def ref(self):
        return settings.reference("p1s", 0.6, "pla", "0.20mm Standard")

    def test_declared_machine_beats_name_and_shared_process(self):
        self.write(
            "filament",
            "Generic PLA @P1S",
            dict(self.spool, compatible_printers=["Bambu Lab P1S 0.4 nozzle"]),
        )
        r = self.cli("settings", "everyday", "--material", "pla", "--model", "P1S", "--nozzle", ".6")
        self.assertEqual(r["factory_process"]["name"], self.process)
        self.assertEqual(r["factory_filament"]["name"], "Generic PLA")
        self.assertEqual(r["factory_machine"]["build_volume_mm"], [256, 256, 250])
        self.assertEqual(r["factory_machine"]["layer_heights_mm"], [0.3])
        self.assertFalse(r["community_trials"])
        supports = self.cli("supports", "pla", "--model", "P1S", "--nozzle", ".6")
        self.assertEqual(supports["trials"], [])
        self.assertEqual(supports["factory_support"]["support_top_z_distance"], "0.2")

    def test_alias_and_non_bambu_machine_with_hot_plate(self):
        self.write(
            "machine",
            "Bambu Lab X1 Carbon 0.6 nozzle",
            dict(self.machine, printer_model="Bambu Lab X1 Carbon"),
        )
        self.assertEqual(hardware.machine_name("X1C", 0.6), "Bambu Lab X1 Carbon 0.6 nozzle")
        vendor = self.bbl.parent / "Other"
        vendor.with_suffix(".json").write_text("{}")
        name = "Other MINI 0.6 nozzle"
        self.write("machine", name, dict(self.machine, printer_model="Other MINI"), vendor)
        self.write("process", self.process, dict(self.rules, compatible_printers=[name]), vendor)
        self.write(
            "filament",
            "Generic PLA @Other",
            dict(
                self.spool,
                compatible_printers=[name],
                textured_plate_temp=None,
                hot_plate_temp=["45"],
                hot_plate_temp_initial_layer=["45"],
            ),
            vendor,
        )
        self.assertEqual(
            hardware.inventory("Other MINI")["printers"], [dict(model="Other MINI", nozzles_mm=[0.6])]
        )
        ref = settings.reference("Other MINI", 0.6, "pla", "0.20mm Standard")
        self.assertEqual(ref["bed_type"], "High Temp Plate")
        self.assertNotIn("unresolved", ref)

    def test_mismatched_ambiguous_and_missing_presets(self):
        self.assertIn("unresolved", settings.reference("P1S", 0.4, "pla", "0.20mm Standard"))
        self.assertIn("unresolved", settings.reference("P1S", 0.6, "pla", "0.20mm Strength"))
        self.write("process", self.process, dict(self.rules, layer_height="0.2"))
        self.assertIsNone(self.ref()["factory_process"])
        self.write("process", self.process, dict(self.rules, initial_layer_print_height="0.6"))
        self.assertIsNone(self.ref()["factory_process"])
        self.write("filament", "Generic PLA", self.spool)
        self.assertIsNone(self.ref()["factory_filament"])
        for model, nozzle in [
            ("P1S", None),
            ("../machine", 0.6),
            ("P1S", 0.8),
            ("P1S", float("nan")),
            ("Unknown", 0.4),
        ]:
            with self.assertRaises(ValueError):
                prepare.mesh_reference(
                    argparse.Namespace(printer_model=model, nozzle=nozzle, material="pla", spool=None)
                )

    def test_machine_identity_nozzle_count_and_bed(self):
        for mutation in (
            dict(printer_model="Bambu Lab P1P"),
            dict(nozzle_diameter=["0.4"]),
            dict(nozzle_diameter=["0.6", "0.6"]),
            dict(printable_height="inf"),
            dict(printable_area=["0x0", "20x0", "20x20", "5x20"]),
        ):
            self.write("machine", self.name, dict(self.machine, **mutation))
            self.assertIn("unresolved", self.ref())
            self.assertIn(self.name, hardware.inventory()["unsupported"])

    def test_plan_uses_whole_layers_and_rejects_foreign_slice(self):
        args = ["plan", "coaster logo", "--json", "--model", "P1S", "--nozzle", ".6"]
        self.assertEqual(self.cli(*args)["swatches"][0], dict(layers=1, mm=0.3))
        result = self.cli(*args, "--slice", ROOT / "examples/agent-check/artwork.gcode.txt", rc=1)
        self.assertFalse(result["review"]["hardware_match"])
        self.assertIn("machine-nozzle", result["budget"]["reasons"])

    def test_calibration_copy_and_spool_hardware(self):
        ref = self.ref()
        out = self.root / "kit"
        steps = [
            dict(method="sample", status="pending", test=n)
            for n in ("first-layer", "swatch", "verified-colour")
        ]
        onboarding.packet(out, dict(steps=steps, reference=ref))

        def levels(name):
            data = (out / name).read_bytes()
            return sorted(
                {round(r[i], 4) for r in struct.iter_unpack("<12fH", data[84:]) for i in (5, 8, 11)}
            )

        self.assertEqual(levels("first-layer/first-layer.stl"), [0, 0.3])
        self.assertEqual(levels("swatch/swatch.stl"), [0, 0.3, 0.6, 0.9, 1.2, 1.5])
        self.assertEqual(levels("verified-colour/artwork.stl"), [1.5, 1.8, 2.1, 2.7])
        self.assertEqual(levels("verified-colour/backing.stl"), [0, 1.5, 1.8, 2.1])
        self.assertFalse(list(out.rglob("*.3mf")))
        f = self.root / "rolls.json"
        f.write_text(json.dumps(dict(roll=dict(setup=dict(model="P1S", nozzle=0.6)))))
        with patch.object(onboarding, "FILE", f):
            a = argparse.Namespace(printer_model=None, nozzle=None, spool="roll", material="pla")
            self.assertEqual(prepare.mesh_reference(a)["machine"], self.name)

    def test_project_and_finish_do_not_override_hardware(self):
        f = self.root / "source.3mf"
        cfg = dict(self.machine, printer_settings_id=self.name, initial_layer_print_height="0.3")
        with zipfile.ZipFile(f, "w") as z:
            z.writestr("Metadata/project_settings.config", json.dumps(cfg))
        self.assertEqual(prepare.audit_archive(f)["hardware"]["first_layer_mm"], 0.3)
        plan = finishing.make_plan("smooth", dict(curved_walls=False), "pla", None, self.name)
        self.assertNotIn("outer_wall_speed", plan["settings"])
        self.assertIn("finish-hardware-mismatch", finishing.check(plan, cfg, dict(settings={}), []))

    def test_vendor_duration_and_startup_heater(self):
        f = self.root / "sample.gcode"
        for op, mismatch in [
            ("M104 S0 T0", False),
            ("M104 S220 T0", True),
            ("M104 S0 T1", True),
            ("M109 S0 T0", True),
        ]:
            f.write_text(
                "; printer_settings_id = Bambu Lab H2S 0.4 nozzle\n; nozzle_diameter = 0.4\n"
                "; estimated printing time (normal mode) = 11m 13s\n" + op + "\n"
            )
            info = slices.inspect(f, budget=True)
            self.assertEqual(info["seconds"], 673)
            self.assertEqual("explicit-heater-selection" in info["errors"], mismatch)
            self.assertIn("missing-or-inconsistent-layers", info["errors"])

    def test_h2s_tower_must_repeat_same_target(self):
        f = self.root / "tower.gcode"
        for name, prior, issue in (("H2S", 220, False), ("H2S", 200, True), ("H2D", 220, True)):
            f.write_text(
                f"; printer_settings_id = Bambu Lab {name} 0.4 nozzle\n; nozzle_diameter = 0.4\n"
                f"M104 S{prior}\n; CHANGE_LAYER\n; FEATURE: Prime tower\nM104 T0 S220 N0\n"
            )
            self.assertEqual("explicit-heater-selection" in slices.inspect(f)["errors"], issue)
