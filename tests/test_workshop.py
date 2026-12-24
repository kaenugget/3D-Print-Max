"""Exercise the real dispatcher with temporary outputs and synthetic, owned inputs."""

import json, subprocess, sys, shutil, unittest, tempfile, struct, math, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples/workshop"


def run(*args, fail=False):
    res = subprocess.run(
        [sys.executable, "-B", ROOT / "printmax", *map(str, args)], capture_output=True, text=True
    )
    if fail != bool(res.returncode) or "Traceback" in res.stderr:
        raise AssertionError((args, res.stderr, res.stdout[:500]))
    if not fail:
        return json.loads(res.stdout)


def vertices(path):
    raw = path.read_bytes()
    count = struct.unpack_from("<I", raw, 80)[0]
    assert len(raw) == 84 + count * 50
    edges = collections.Counter()
    points = set()
    for i in range(count):
        f = struct.unpack_from("<12fH", raw, 84 + i * 50)
        a, b, c = f[3:6], f[6:9], f[9:12]
        points.update([a, b, c])
        edges.update([(a, b), (b, c), (c, a)])
    assert all(a != b and n == edges[b, a] == 1 for (a, b), n in edges.items())
    return points


@unittest.skipUnless(shutil.which("uv"), "Install uv to test the optional mesh stack")
class Geometry(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.out = self.d / "out"

    def test_surface_orientation(self):
        model = EX / "first-layer/first-layer.stl"
        result = run("surface", model, "--show-face=+Z")
        self.assertTrue(result["surface"]["broad_top"])
        self.assertFalse(result["surface"]["curved_walls"])
        self.assertEqual(result["orientation"]["up"], "+Z")
        run("surface", model, "--upright", "--show-face=-Z", fail=True)
        job = run("layout", model, "--out", self.out, "--surface", "--show-face=-Z")
        self.assertEqual(job["plates"][0]["placements"][0]["orientation"]["surface"]["up"], "-Z")

    def test_cosmetic_detail(self):
        line = run("surface", EX / "linework/linework.stl","--upright")["surface"]
        self.assertIn("linework",line["kits"])
        for feature in ("narrow_solids","narrow_gaps"):
            witness=line["detail"][feature]["witnesses"][0]
            self.assertAlmostEqual(witness["mm"],.2,places=4)
            self.assertLess(abs(witness["xyz"][2]-witness["opposite_xyz"][2]),.001)
        floor = run("surface",EX/"first-layer/first-layer.stl","--upright")["surface"]
        self.assertNotIn("linework",floor["kits"])
        self.assertIn("contour",run("surface",EX/"contour/contour.stl","--upright")["surface"]["kits"])

    def test_layout_excludes_reserved_corner(self):
        from unittest.mock import patch
        import os
        root=self.d/"factory"
        (root/"machine").mkdir(parents=True)
        name="Bambu Lab P1S 0.6 nozzle"
        machine=dict(name=name,printer_model="Bambu Lab P1S",printer_variant="0.6",
                     nozzle_diameter=["0.6"],printable_area=["0x0","256x0","256x256","0x256"],
                     printable_height="250", min_layer_height=["0.12"],max_layer_height=["0.42"],
                     bed_exclude_area=["0x0","18x0","18x28","0x28"])
        (root/"machine"/(name+".json")).write_text(json.dumps(machine))
        with patch.dict(os.environ,PRINTMAX_FACTORY=str(root)):
            args=["layout",EX/"flow-tile/flow-tile.stl","--model","P1S","--nozzle",.6,"--upright"]
            result=run(*args,"--out",self.d/"ok","--copies",3)
            for placed in result["plates"][0]["placements"]:
                x,y=placed["xy_mm"]
                self.assertTrue(x>=23 or y>=33)
            run(*args,"--bed",256,256,256,"--out",self.d/"bad",fail=True)

    def test_nozzle_changes_feature_screen(self):
        file=EX/"linework/linework.stl"
        small=run("surface",file,"--upright","--nozzle",.2,"--first-layer",.1)["surface"]
        large=run("surface",file,"--upright","--nozzle",.8,"--first-layer",.4)["surface"]
        for key in ("narrow_solids","narrow_gaps"):
            self.assertGreater(large["detail"][key]["below_threshold"],small["detail"][key]["below_threshold"])
        run("layout",file,"--out",self.d/"large","--nozzle",.8,"--benchmark-a1",fail=True)
        run("surface",file,"--nozzle",.2,"--first-layer",.3,fail=True)

    def test_samples(self):
        for kind, count in (("hooks", 3), ("slide", 4), ("support", 1)):
            folder = self.d / kind
            run("sample", kind, "--out", folder)
            self.assertEqual(len(list(folder.glob("*.stl"))), count)
            for f in folder.glob("*.stl"):
                self.assertAlmostEqual(min(v[2] for v in vertices(f)), 0)
            run("sample", kind, "--out", folder, fail=True)

    def test_saved_mechanisms(self):
        result = subprocess.run(
            ["uv", "run", "--no-project", "--python", "3.11", "--with-requirements",
             str(ROOT / "skills/print-edit/scripts/workshop/requirements.txt"),
             "python", "-B", str(ROOT / "tests/mechanism_checks.py")],
            text=True, capture_output=True, check=True,
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["turn-button"]["tested_poses"], 152)
        self.assertEqual(report["keyhole"]["tested_poses"], 152)

    def test_detail_models(self):
        samples = json.loads((EX / "detail-slices.json").read_text())["samples"]
        samples.update(json.loads((EX / "mechanism-slices.json").read_text())["samples"])
        for kind, sample in samples.items():
            with self.subTest(kind=kind):
                out = self.d / kind
                result = run("sample", kind, "--out", out)
                self.assertEqual(result["physical_test"], "pending")
                self.assertEqual(result["instructions"], json.loads((EX/kind/"report.json").read_text())["instructions"])
                self.assertEqual({entry["file"] for entry in result["files"]}, set(sample["files"]))
                for name in sample["files"]:
                    points = vertices(out/name)
                    self.assertAlmostEqual(min(p[2] for p in points), 0)
                    self.assertEqual(points, vertices(EX/kind/name))

    def test_calibration(self):
        for k in ("fit", "thread", "snap", "colour"):
            folder = self.d / k
            receipt = run("calibrate", k, "--out", folder)
            for item in folder.glob("*.stl"):
                self.assertTrue(vertices(item))
            if k == "thread":
                self.assertEqual([t["radial_clearance_mm"] for t in receipt["trials"]], [0.15, 0.25, 0.35])
                vs = vertices(folder / "screw.stl")
                r = [math.hypot(x, y) for x, y, z in vs if z > 4]
                self.assertAlmostEqual(max(r), 3, 4)
                self.assertAlmostEqual(min(r), 2.4, 4)
            if k == "colour":
                back = vertices(folder / "backing.stl")
                art = vertices(folder / "artwork.stl")
                self.assertEqual([x["colour_layers"] for x in receipt["trials"]], [2, 3, 4])
                self.assertEqual(sorted(set(round(v[2], 2) for v in art)), [1.28, 1.4, 1.52, 1.76])
                self.assertTrue(all(p in back for p in art if p[2] < 1.7))
                self.assertTrue((folder / "colour.3mf").is_file())

    def test_inputs(self):
        for args in [
            ("calibrate", "snap", "--clearances", "1.5"),
            ("calibrate", "thread", "--pitch", "nan"),
            ("assemble", "screw", EX / "trace/traced.stl", "--diameter", 3, "--at", 2, 2),
            ("calibrate", "colour", "--layer", 0),
        ]:
            run(*args, "--out", self.out, fail=True)
            self.assertFalse(self.out.exists())
        self.out.mkdir()
        run("calibrate", "snap", "--out", self.out, fail=True)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_trace(self):
        args = [
            "trace",
            EX / "outline-fixture.png",
            "--thickness",
            6,
            "--reference",
            60,
            360,
            660,
            360,
            60,
            "--out",
            self.out,
        ]
        run(*args, "--check-height", 32, fail=True)
        self.assertFalse(self.out.exists())
        result = run(*args, "--check-height", 30)
        self.assertEqual(result["holes"], 2)
        self.assertEqual(result["file"]["size_mm"], [60, 30, 6])

    def test_hardware(self):
        for k in ("split", "screw", "insert", "hinge"):
            args = (
                []
                if k == "hinge"
                else [EX / "trace/traced.stl", "--at", 29, 6, "--diameter", 3]
                + ([] if k == "screw" else ["--depth", 3])
            )
            r = run("assemble", k, *args, "--out", self.d / k)
            for f in r["files"]:
                self.assertTrue(vertices(self.d / k / f["file"]))
            if k == "split":
                self.assertEqual([f["size_mm"][2] for f in r["files"]], [6, 6, 5.7])
            if k == "hinge":
                self.assertEqual(r["diametral_gap_mm"], 0.3)

    def test_diagnostics(self):
        r = run("analyze", EX / "fit/fit.stl", "--wall", 1.1)
        self.assertEqual(sorted(f["diameter_mm"] for f in r["round_features"]), [5.9, 6, 6.1, 6.2])
        self.assertGreater(r["walls"]["below_threshold"], 0)
        self.assertEqual(len(r["orientations"]), 6)
        self.assertEqual(r["orientations"][0]["up"], "+Z")

    def test_plate(self):
        args = [
            "layout",
            EX / "fit/fit.stl",
            EX / "snap/arm.stl",
            "--groups",
            "red",
            "blue",
            "--copies",
            4,
            "--upright",
            "--out",
            self.out,
        ]
        run(*args, "--bed", 12, 12, 12, fail=True)
        r = run(*args, "--bed", 80, 80, 80)
        self.assertEqual(sum(len(p["placements"]) for p in r["plates"]), 8)
        for p in r["plates"]:
            rects = []
            for m in p["placements"]:
                self.assertEqual(m["source"], int(p["group"] == "blue"))
                x, y = m["xy_mm"]
                w, h = m["footprint_mm"]
                self.assertTrue(x >= 5 and y >= 5 and x + w <= 75.0001 and y + h <= 75.0001)
                for a, b, c, d in rects:
                    self.assertTrue(
                        x >= c + 5.999 or y >= d + 5.999 or x + w <= a - 5.999 or y + h <= b - 5.999
                    )
                rects.append((x, y, x + w, y + h))


class Coverage(unittest.TestCase):
    def test_colour_measurement(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "colour.gcode"
            f.write_text(
                "; total layer number: 3\nM83\nM109 S190\n; LINE_WIDTH: 0.4\n"
                + "".join(
                    f"; CHANGE_LAYER\n; Z_HEIGHT: {z}\n; FEATURE: Top surface\nT{tool}\nG0 X0 Y2\nG1 X10 Y2 E1\n"
                    for z, tool in [(0.2, 0), (0.32, 1), (0.48, 1)]
                )
            )
            args = ["coverage", f, "--filament", 2, "--top", 0.48]
            r = run(*args, "--xy", 5, 2)
            self.assertEqual(r["points"][0]["assigned_mm"], 0.28)
            run(*args, "--xy", 5, 2, "--min-mm", 0.29, fail=True)
            run(*args, "--xy", 5, 8, fail=True)
