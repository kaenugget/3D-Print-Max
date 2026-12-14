import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/print-send/scripts"))
import finishing
import slices

ROUND = dict(curved_walls=True, broad_top=True)


class FinishTests(unittest.TestCase):
    def test_auto(self):
        for material, iron, seam in [("pla", "topmost", "scarf"), ("petg", "no ironing", "scarf"),
                                     ("tpu", "no ironing", "aligned")]:
            result = finishing.make_plan("auto", ROUND, material, None)
            self.assertEqual(result["seam"], seam)
            self.assertEqual(result["settings"]["ironing_type"], iron)
            self.assertEqual(result["settings"]["fuzzy_skin"], "none")

    def test_one_layer_auto(self):
        trial = finishing.make_plan("auto", dict(ROUND, single_layer_trial=True), "pla", None)
        self.assertEqual(trial["settings"]["ironing_type"], "no ironing")
        self.assertEqual(trial["seam"], "aligned")

    def test_conflicts(self):
        with self.assertRaises(ValueError):
            finishing.make_plan("textured", ROUND, "pla", "scarf")
        with self.assertRaises(ValueError):
            finishing.make_plan("iron", dict(ROUND, broad_top=False), "pla", None)

    def test_receipt(self):
        trial = finishing.make_plan("auto", ROUND, "pla", None)
        cfg = trial["settings"].copy()
        info = dict(settings={k:[v] for k,v in cfg.items()}, rising_outer_wall_layers=[2], ironing_layers=[3])
        cfg["outer_wall_speed"] = ["60"]
        self.assertEqual(finishing.check(trial, cfg, info, []), [])
        info.update(ironing_layers=[], rising_outer_wall_layers=[])
        info["settings"]["outer_wall_speed"] = ["200"]
        issues = finishing.check(trial, cfg, info, [("1", 1, "fuzzy_skin", "external")])
        self.assertEqual(set(issues), {"finish-mismatch-outer_wall_speed", "finish-override-fuzzy_skin",
                                      "ironing-path-unverified", "scarf-ramp-unverified"})
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"review.json"
            record = dict(state="review", finish=trial, material="pla")
            path.write_text(json.dumps(record))
            self.assertEqual(finishing.read(path), trial)
            trial["settings"].clear()
            path.write_text(json.dumps(record))
            with self.assertRaises(ValueError):
                finishing.read(path)

    def test_ironing_and_layers(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"plate.gcode"
            f.write_text("M83\nM109 S210\n; total layer number: 3\n" + "".join(
                f"; CHANGE_LAYER\n; Z_HEIGHT: {z}\n; FEATURE: Ironing\nG1 X12 E{e}\n"
                for z, e in [(.2, 0), (.32, 0), (.48, 1)]))
            result = slices.inspect(f)
            self.assertEqual(result["ironing_layers"], [3])
            self.assertEqual(result["layer_steps"], dict(min_mm=.12, max_mm=.16, variable_after_first=True))
