import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/print-send/scripts"))
import settings


class Settings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, PRINTMAX_FACTORY=tmp.name, PRINTMAX_STUDIO=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.parser = argparse.ArgumentParser()
        settings.configure(self.parser.add_subparsers())

    def call(self, *args):
        return settings.run(self.parser.parse_args(["settings", *args]))

    def test_matrix(self):
        for m in settings.FILAMENTS:
            goals = self.call("--material", m)["goals"]
            for g in settings.GOALS:
                if g in goals:
                    r = self.call(g, "--material", m)
                    self.assertTrue(r["inspect"] and r["experiment"])
                    self.assertNotIn("factory_filament", r)
                else:
                    with self.assertRaises(ValueError):
                        self.call(g, "--material", m)

    def test_missing(self):
        self.assertIn("unresolved", self.call("grip", "--material", "TPU", "--model", "A1", "--nozzle", ".4"))
        for extra in [("--model", "A1"), ("--nozzle", ".2")]:
            with self.assertRaises(ValueError):
                self.call("logo", "--material", "pla", *extra)

    def test_inheritance_and_ambiguity(self):
        def write(kind, name, **fields):
            folder = self.root / kind
            folder.mkdir(exist_ok=True)
            (folder / (name + ".json")).write_text(json.dumps(dict(name=name, **fields)))

        def get():
            return self.call("everyday", "--material", "petg-hf", "--model", "A1", "--nozzle", "0.4")

        machine = ["Bambu Lab A1 0.4 nozzle"]
        write("machine",machine[0],printer_model="Bambu Lab A1",printer_variant="0.4",
              nozzle_diameter=["0.4"],printable_area=["0x0","256x0","256x256","0x256"],
              printable_height="256",min_layer_height=["0.08"],max_layer_height=["0.28"])
        write(
            "filament",
            "base",
            nozzle_temperature=["240"],
            nozzle_temperature_initial_layer=["230"],
            textured_plate_temp=["70"],
            textured_plate_temp_initial_layer=["70"],
            filament_max_volumetric_speed=["18"],
        )
        write("filament", "Bambu PETG HF @BBL A1", inherits="base", compatible_printers=machine)
        write(
            "process",
            "0.20mm Standard @BBL A1",
            compatible_printers=machine,
            layer_height="0.2", initial_layer_print_height="0.2",
            wall_loops="2",
            sparse_infill_density="15%",
            top_shell_layers="5",
            bottom_shell_layers="3",
        )
        self.assertNotIn("unresolved", get())
        self.assertEqual(get()["factory_filament"]["nozzle_temperature_initial_layer"], "230")
        write(
            "filament",
            "Bambu PETG HF @BBL A1M",
            inherits="base",
            compatible_printers=["Bambu Lab A1 mini 0.4 nozzle"],
        )
        self.assertNotIn("unresolved", get())
        write("filament", "Bambu PETG HF @alternate", inherits="base", compatible_printers=machine)
        self.assertIsNone(get()["factory_filament"])
