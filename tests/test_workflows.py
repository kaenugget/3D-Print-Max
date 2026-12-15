import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/print-send/scripts"))
import operations
import slices


def call(*args, rc=0):
    p = subprocess.run(
        [sys.executable, "-B", ROOT / "printmax", *map(str, args)],
        capture_output=True,
        text=True,
        timeout=90,
    )
    if p.returncode != rc or "Traceback" in p.stderr:
        raise AssertionError((p.returncode, p.stderr, p.stdout[:500]))
    return json.loads(p.stdout) if p.stdout else p.stderr


class Workflows(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.job = self.home / "job.gcode"
        self.spec = self.home / "plan.json"
        self.raw = """; total layer number: 3
; model printing time: 8m; total estimated time: 10m
; total filament weight [g] : 10
; print_sequence = by layer
; filament_colour = #000000
; filament_type = PLA
M83
M109 S210
""" + "".join(
            f"""; CHANGE_LAYER
; Z_HEIGHT: {z}
; OBJECT_ID: {marker}
; FEATURE: Outer wall
; LINE_WIDTH: 0.4
G0 X{x} Y0
G1 X{x} Y10 E1
"""
            for z, marker, x in [(0.2, 1, 0), (0.4, 2, 5), (0.6, 2, 0)]
        )
        self.job.write_text(self.raw)

    def test_progress(self):
        r = call("progress", self.job, "--layer", 2)
        self.assertEqual(r["objects"][0]["phase"], "past-last-deposition")
        self.assertEqual(r["objects"][1]["phase"], "within-layer-range")
        self.assertEqual(r["objects"][0]["skip_group"], "unknown")
        self.job.write_text(self.raw.replace("by layer", "by object"))
        r = call(
            "progress", self.job, "--layer", 2, "--expect-sha256", r["sha256"], rc=2
        )
        self.assertIn("slice-changed", r["holds"])
        self.assertIn("unknown-or-sequential-order", r["holds"])
        self.job.write_text(self.raw.replace("; OBJECT_ID: 1", ""))
        self.assertIn(
            "incomplete-object-markers",
            call("progress", self.job, "--layer", 1, rc=2)["holds"],
        )

    def test_labels(self):
        project = self.home / "plate.3mf"
        with zipfile.ZipFile(project, "w") as z:
            z.writestr("Metadata/plate_1.gcode", self.raw)
            z.writestr(
                "Metadata/model_settings.config",
                """<config><object id="4"><metadata key="name" value="tab"/><part><metadata key="name" value="rim"/></part><part><metadata key="name" value="body"/></part></object><plate><metadata key="plater_id" value="1"/>"""
                + "".join(
                    f'<model_instance><metadata key="object_id" value="4"/><metadata key="identify_id" value="{i}"/></model_instance>'
                    for i in [1, 2]
                )
                + "</plate></config>",
            )
            z.writestr(
                "Metadata/slice_info.config",
                '<config><plate><metadata key="index" value="1"/><metadata key="label_object_enabled" value="true"/></plate></config>',
            )
        r = call("progress", project, "--layer", 3)
        self.assertEqual(len(r["objects"]), 2)
        self.assertEqual(r["objects"][0]["skip_group"], ["rim", "body"])

    def test_support(self):
        self.job.write_text(
            self.raw.replace("Outer wall", "Support")
            + "".join(f"; {k} = 1\n" for k in slices.SUPPORT)
        )
        lock = call("support-lock", self.job, "--out", self.spec)
        self.assertEqual(lock["support_layers"], [1, 2, 3])
        cfg = {k: "1" for k in slices.SUPPORT}
        info = slices.inspect(self.job)
        self.assertFalse(operations.verify_support(self.spec, cfg, info, [])["holds"])
        cfg["support_style"] = "default"
        info["settings"]["support_style"] = ["default"]
        info["support_layers"] = []
        problems = operations.verify_support(self.spec, cfg, info, [])["holds"]
        self.assertIn("support-mismatch-support_style", problems)
        self.assertIn("support-paths-missing", problems)
        call("support-lock", self.job, "--out", self.spec, rc=1)

    def test_pocket(self):
        row = dict(
            name="tab",
            method="enclosed",
            xy=[[0, 5]],
            floor=0.2,
            roof=0.4,
            pause_layer=2,
        )
        self.spec.write_text(json.dumps([row]))
        self.job.write_text(self.raw.replace("G0 X5", "M400 U1\nG0 X5"))
        r = call("pockets", self.job, "--spec", self.spec)
        self.assertEqual(r["pockets"][0]["first_cover_layers"], [3])
        self.job.write_text(
            self.raw.replace("; Z_HEIGHT: 0.6", "; Z_HEIGHT: 0.6\nM400 U1")
        )
        self.assertTrue(call("pockets", self.job, "--spec", self.spec, rc=2)["holds"])
        self.job.write_text(self.raw.replace("X0", "X5"))
        self.spec.write_text(
            json.dumps([dict(row, method="press-fit", pause_layer=None)])
        )
        self.assertIn(
            "unverified-floor-or-roof-tab",
            call("pockets", self.job, "--spec", self.spec, rc=2)["holds"],
        )
        self.job.write_text(self.raw.rsplit("G0 X0", 1)[0] + "G0 X5 Y0\nG1 X5 Y10 E1\n")
        self.assertFalse(call("pockets", self.job, "--spec", self.spec)["holds"])

    def test_two_inserts(self):
        second = self.raw.split("; CHANGE_LAYER")[1]
        self.job.write_text(
            self.raw.replace("G0 X5", "M400 U1\nG0 X5").replace(
                "number: 3", "number: 5"
            )
            + "; CHANGE_LAYER"
            + second.replace("0.2", "0.8")
            .replace("X0", "X5")
            .replace("G0 X5", "M400 U1\nG0 X5")
            + "; CHANGE_LAYER"
            + second.replace("0.2", "1.0")
        )
        a = dict(
            name="early",
            method="enclosed",
            xy=[[0, 5]],
            floor=0.2,
            roof=0.4,
            pause_layer=2,
        )
        b = dict(a, name="late", floor=0.6, roof=0.8, pause_layer=4)
        self.spec.write_text(json.dumps([a, b]))
        self.assertFalse(call("pockets", self.job, "--spec", self.spec)["holds"])
        self.spec.write_text(json.dumps([a, dict(b, hardware_mm=1)]))
        self.assertIn(
            "hardware-too-tall-late",
            call("pockets", self.job, "--spec", self.spec, rc=2)["holds"],
        )
        self.spec.write_text(json.dumps([a, b]))
        self.job.write_text(self.job.read_text() + "; fuzzy_skin = external\n")
        self.assertIn(
            "fuzzy-skin-or-unknown-overrides",
            call("pockets", self.job, "--spec", self.spec, "--require-smooth", rc=2)[
                "holds"
            ],
        )

    def test_batch(self):
        plan = dict(
            sets=5,
            hours=1,
            change_minutes=5,
            hourly=6,
            spent=1,
            per_set={"tab": 2},
            pending={"tab": 2},
            spools={"A": dict(grams=46, reserve=6, per_kg=10)},
            options={
                k: [dict(file=self.job.name, spools=["A"], output={"tab": n})]
                for k, n in [("one", 2), ("two", 4)]
            },
        )
        self.spec.write_text(json.dumps(plan))
        result = call("production", self.spec)
        self.assertIn("A colour", result["unverified_spool_fields"])
        self.assertEqual(
            result["options"][0]["requested"]["schedule"][0][
                "labelled_extrusion_mm_per_run"
            ]["0"]["Outer wall"],
            3,
        )
        self.assertEqual(result["cheapest"], "two")
        self.assertEqual(result["options"][0]["requested"]["seconds"], 2400)
        self.assertAlmostEqual(result["options"][0]["requested"]["total"], 4.3)
        self.assertEqual(result["options"][1]["achievable"]["sets"], 4)
        self.assertTrue(result["options"][1]["if_pending_succeeds"]["fits"])
        plan["hours"] = 0
        self.spec.write_text(json.dumps(plan))
        self.assertIsNone(call("production", self.spec, rc=2)["fastest"])

    @unittest.skipUnless(shutil.which("uv"), "mesh stack")
    def test_recovery_and_revision(self):
        plate = ROOT / "examples/workshop/flow-tile/flow-tile.stl"
        part = dict(
            per_set=2,
            good=2,
            pending=1,
            spool="dark",
            failed_ids=["x", "x"],
            file=str(plate),
        )
        self.spec.write_text(
            json.dumps(
                dict(
                    sets=5,
                    parts={
                        "A": part,
                        "B": dict(
                            part, good=4, pending=0, failed_ids=[], spool="other"
                        ),
                    },
                )
            )
        )
        out = self.home / "recover"
        r = call("recover", self.spec, "--out", out)
        self.assertEqual([r["parts"][k]["replace"] for k in "AB"], [7, 6])
        self.assertEqual(len(r["plates"]), 2)
        self.spec.write_text(
            json.dumps(
                dict(
                    sets=1,
                    parts={"A": part},
                    slice=dict(file=self.job.name, sha256="bad"),
                )
            )
        )
        call("recover", self.spec, "--out", self.home / "stale", rc=1)
        src = out / "plate-1.3mf"
        v = call("revision", src, "--previous", src, "--out", self.home / "r")
        self.assertEqual(v["changed"], [])
        self.assertEqual(len(v["parts"]["Current"]), 7)
        self.assertEqual((self.home / "r/current.3mf").read_bytes(), src.read_bytes())
        self.assertEqual(len(v["views"]), 4)
        call(
            "revision",
            src,
            "--previous",
            out / "plate-2.3mf",
            "--allow",
            "A.001",
            "--out",
            self.home / "conflict",
            rc=2,
        )
        call("recover", self.spec, "--out", out, rc=1)

    @unittest.skipUnless(shutil.which("uv"), "mesh stack")
    def test_joint(self):
        path = ROOT / "examples/workshop/flow-tile/flow-tile.stl"
        self.spec.write_text(
            json.dumps(
                dict(
                    fixed=str(path),
                    moving=str(path),
                    pivot=[0, 0, 0],
                    travel_mm=8,
                    steps=4,
                    angles=[0, 180],
                )
            )
        )
        r = call("joint", self.spec, "--out", self.home / "fit", rc=2)
        self.assertEqual(r["poses"][0]["samples"][0]["overlap_mm3"], 0)
        self.assertGreater(r["poses"][0]["samples"][-1]["overlap_mm3"], 0)
        self.assertEqual(len(r["poses"]), 2)
