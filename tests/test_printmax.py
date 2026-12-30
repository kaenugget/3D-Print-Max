import json
import shutil
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "skills" / skill / "scripts") for skill in ("print-send", "print-edit")]
import adhesion
import profiles

MACHINE = "Bambu Lab A1 0.4 nozzle"
BLACK = "Generic PLA @BBL A1 - black"
BASE = "Generic PLA @BBL A1"
PRIVATE = "secret-192.168.1.2-12345"


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def plate(layers=2, duration="14m 58s", grams=2.29, actual=190):
    header = f"""; total layer number: {layers}
; model printing time: 12m; total estimated time: {duration}
; total filament weight [g] : {grams}
; printer_settings_id = {MACHINE}
; filament_settings_id = "{BLACK}"
; filament_type = PLA
; filament_colour = #000000
; nozzle_temperature_initial_layer = 190
; nozzle_temperature = 190
; nozzle_diameter = 0.4
; layer_height = 0.2
; initial_layer_print_height = 0.2
; curr_bed_type = PEI
M104 S220
M109 S{actual}
M83
"""
    return header + "".join(
        f"""; CHANGE_LAYER
; Z_HEIGHT: {i / 5}
; FEATURE: Outer wall
; LINE_WIDTH: 0.4
G0 X0 Y0
G1 X0 Y10 E1
G0 X5 Y0
G1 X5 Y10 E1
"""
        for i in range(1, layers + 1)
    )


class Max(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.env = dict(
            os.environ,
            PRINTMAX_HOME=d.name,
            PRINTMAX_FACTORY=d.name,
            PRINTMAX_STUDIO=d.name,
            PYTHONDONTWRITEBYTECODE="1",
            PRINTMAX_CAMERA_URL="",
            PRINTPROOF_CAMERA_URL="",
        )
        self.pref = self.root / "preferences.json"
        save(
            self.pref,
            [dict(model="Bambu Lab A1", material="PLA", colour="black", preset=BLACK, temperature=190)],
        )
        self.user = self.root / "user/me/filament"
        self.cli = self.root / "cli.gcode"
        self.gui = self.root / "gui.gcode"
        self.project = self.root / "job.3mf"
        self.cli.write_text(plate())
        self.gui.write_text(plate())
        save(self.root / "machine/template.json", {"machine_start_gcode": "factory"})
        save(self.root / "machine/parent.json", {k: "factory" for k in profiles.MACHINE[1:]})
        save(self.root / "machine" / f"{MACHINE}.json", dict(inherits="parent", include=["template"]))
        save(
            self.root / "filament" / f"{BASE}.json",
            dict(
                compatible_printers=[MACHINE],
                filament_type=["PLA"],
                nozzle_temperature=["220"],
                nozzle_temperature_initial_layer=["220"],
                filament_start_gcode=["factory"],
                filament_end_gcode=["factory"],
            ),
        )
        for suffix, temp in [("", 190), (" copy", 215), (" 2", 190)]:
            save(
                self.user / (BLACK + suffix + ".json"),
                dict(
                    inherits=BASE,
                    nozzle_temperature=[str(temp)],
                    nozzle_temperature_initial_layer=[str(temp)],
                ),
            )
        self.settings = dict(
            printer_settings_id=MACHINE,
            filament_settings_id=[BLACK],
            nozzle_temperature=["190"],
            nozzle_temperature_initial_layer=["190"],
            curr_bed_type="PEI",
            **{k: "factory" for k in profiles.MACHINE},
            **{k: ["factory"] for k in profiles.FILAMENT},
        )
        self.store()
        self.context = ["--printer", PRIVATE, "--model", "A1", "--nozzle", "0.4"]
        self.before = [
            "preflight",
            *self.context,
            "--job",
            PRIVATE,
            "--project",
            self.project,
            "--gui",
            self.gui,
            "--cli",
            self.cli,
            "--map",
            "0:A1:PLA:black",
        ]
        self.query = ["presets", *self.context, "--slot", "A1", "--material", "PLA", "--colour", "black"]

    def store(self):
        with zipfile.ZipFile(self.project, "w") as z:
            z.writestr("Metadata/project_settings.config", json.dumps(self.settings))
            with zipfile.ZipFile(ROOT/"examples/workshop/verified-colour/colour.3mf") as template:
                z.writestr("3D/3dmodel.model", template.read("3D/3dmodel.model"))

    def approval(self, job, temp=60, *extra):
        return self.call("preview", job, "--gui", self.gui, "--item", "test piece=1",
                         "--bed-temp", str(temp), "--leveling", "on", "--flow-cal", "auto", *extra)["approval"]

    def call(self, *args, rc=0):
        p = subprocess.run(
            [sys.executable, ROOT / "printmax", *args], env=self.env, capture_output=True, text=True
        )
        self.assertEqual(p.returncode, rc, p.stdout[:450] + p.stderr)
        return json.loads(p.stdout) if p.stdout else p.stderr

    def test_spool_exception_requires_selection_even_after_success(self):
        rule = json.loads(self.pref.read_text())[0]
        chosen = self.call(*self.query)["selected"]
        save(self.pref, [dict(rule, manual_only=True)])
        (self.root / "printlog.jsonl").write_text(
            json.dumps(dict(printer=PRIVATE, outcome="ok", mappings=[chosen])) + "\n"
        )
        report = self.call(*self.query, rc=2)
        self.assertIsNone(report["selected"])
        self.assertTrue(report["manual_exceptions"])
        self.assertEqual(self.call(*self.query, "--confirm", BLACK)["selected"]["reason"], "confirmed")

    def test_pick(self):
        result = self.call(*self.query)
        self.assertEqual(len(result["candidates"]), 3)
        self.assertTrue(result["selected"]["temperature_only"])
        self.assertEqual(result["selected"]["temperatures"], [190, 190])
        self.assertFalse(self.call(*self.query, "--nozzle", "0.6", rc=2)["selected"])
        self.pref.unlink()
        self.assertFalse(self.call(*self.query, rc=2)["selected"])

    def test_missing_or_cyclic(self):
        save(self.user / (BLACK + ".json"), {"inherits": BLACK})
        self.assertIn(BLACK, self.call(*self.query, rc=2)["unresolved"])
        self.assertEqual(self.call("audit", self.project, rc=2)["status"], "review")

    def test_all_eight(self):
        audit = self.call("audit", self.project)
        self.assertEqual(len(audit["checks"]), 16)
        self.assertTrue(audit["installed_changes"]["filament0"]["temperature_only"])
        self.settings["machine_start_gcode"] = "factory\nG1 X123"
        self.store()
        self.assertEqual(
            self.call("audit", self.project, rc=2)["checks"]["machine0.project.machine_start_gcode"],
            "changed",
        )

    def test_installed_script_changed(self):
        save(self.user / (BLACK + ".json"), dict(inherits=BASE, filament_start_gcode=["changed"]))
        audit = self.call("audit", self.project, rc=2)
        self.assertEqual(audit["checks"]["filament0.installed.filament_start_gcode"], "changed")
        self.assertFalse(audit["installed_changes"]["filament0"]["temperature_only"])

    def test_failed_does_not_teach(self):
        job = self.call(*self.before)["job"]["id"]
        self.call("clear", job, "clear")
        self.call(
            "reserve",
            job, "--approval", self.approval(job),
            "--gui",
            self.gui,
            "--leveling",
            "on",
            "--flow-cal",
            "auto",
            "--bed-temp",
            "60",
            "--idle",
            "--go",
        )
        self.call("active", job, "--observed-job", PRIVATE, "--device-state", "preparing")
        self.call("finish", job, "failed")
        self.pref.unlink()
        self.assertIsNone(self.call(*self.query, rc=2)["selected"])

    def test_duplicate_profile(self):
        save(self.root / "user/other/filament" / f"{BLACK}.json", dict(inherits=BASE))
        self.assertIn("preset-unconfirmed", self.call(*self.before, rc=2)["issues"])

    def test_physical_print_targets(self):
        self.gui.write_text(plate(actual=220))
        result = self.call(*self.before, rc=2)
        self.assertIn("deposition-temperature", result["issues"])
        self.assertIn("targets", result["differences"])
        self.assertEqual(result["job"]["state"], "hold")

    def test_missing_temperature(self):
        self.gui.write_text(plate().replace("M104 S220", "").replace("M109 S190", ""))
        self.assertIn("unknown-deposition-state", self.call(*self.before, rc=2)["issues"])

    def test_grip(self):
        self.cli.write_text(plate(40))
        self.gui.write_text(plate(66, "19m 6s", 2.19))
        diff = self.call(*self.before, rc=2)
        self.assertEqual(diff["differences"], ["layers", "seconds", "grams", "layer_schedule"])
        self.assertEqual(diff["gui"]["seconds"], 1146)
        self.assertEqual(diff["cli"]["seconds"], 898)
        self.assertNotIn(PRIVATE, json.dumps(self.call("feedback", "--last-job")))

    def test_zip_override(self):
        for i, path in enumerate([self.cli, self.gui]):
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("Metadata/plate_1.gcode", plate())
                z.writestr(
                    "Metadata/model_settings.config",
                    f'<config><object id="1"><metadata key="wall_loops" value="{i + 1}"/></object></config>',
                )
        self.assertEqual(self.call(*self.before, rc=2)["differences"], ["overrides"])

    def test_artwork_intent_and_brief(self):
        ok = self.call(*self.before, "--artwork", "logo:A1:#000000:0:5:0.4", "--brief")
        self.assertEqual(ok["artwork"][0]["status"], "match")
        self.assertEqual(ok["studio"]["grams"], 2.29)
        self.call("clear", ok["job"]["id"], "clear")
        for point in ["logo:A1:black:3:5:0.4", "logo:A1:black:0:5:0.2", "logo:A1:black:0:5:1"]:
            hold = self.call(*self.before, "--artwork", point, rc=2)
            self.assertIn("artwork-unassessed", hold["issues"])
            self.assertFalse(hold["job"]["plate_confirmation_current"])
        omitted = self.call(*self.before, "--brief", rc=2)
        self.assertIn("artwork-retry-missing", omitted["issues"])
        self.assertIn("artwork-required", omitted["issues"])
        self.call(*self.before, "--artwork", "logo:A1:black:nan:2:3", rc=1)

    def test_two_active_spools_swapped_regions_and_mixed_beads(self):
        gcode = (plate().replace("#000000", "#FFFFFF;#FF00FF")
                 .replace("G0 X0", "T0\nG0 X0").replace("G0 X5", "T1\nG0 X5"))
        args = [*self.before[:-1], "0:A1:PLA:white:" + BLACK, "--map", "1:A2:PLA:#FF00FF:" + BLACK]
        for data, x, expected in [(gcode, 5, "match"), (gcode, 0, "mismatch"),
                                  (gcode.replace("X5", "X0"), 0, "unassessed")]:
            self.gui.write_text(data)
            self.cli.write_text(data)
            # This fixture has one temperature profile, so other preflight checks still hold.
            result = self.call(*args, "--artwork", f"petal:A2:#ff00ff:{x}:5:0.4", rc=2)
            self.assertEqual(result["artwork"][0]["status"], expected)

    def test_goal_and_depth_persist(self):
        args = [*self.before, "--intent", "a black logo on coasters"]
        self.assertIn("artwork-required", self.call(*args, rc=2)["issues"])
        point = "stroke:A1:black:0:5:0.4"
        thin = self.call(*args, "--artwork", point + ":0.48", rc=2)
        self.assertEqual(thin["artwork"][0]["depth"]["assigned_mm"], 0.4)
        self.assertIn("artwork-thin", thin["issues"])
        self.assertIn("artwork-retry-missing", self.call(*self.before, "--artwork", point, rc=2)["issues"])
        for path in (self.gui, self.cli):
            path.write_text(plate(layers=3))
        revised = [*args, "--artwork", "stroke:A1:black:0:5:0.6:0.48", "--relocate", "raised top"]
        review = self.call(*revised, rc=2)["self_review"]
        self.assertTrue(review["required"])
        result = self.call(*revised, "--review-key", review["key"], "--geometry", "top 0.6 mm",
                           "--function", "3 continuous layers")
        self.assertEqual(result["job"]["state"], "ready")

    def test_review_bound_to_both_artifacts(self):
        hold = self.call(*self.before, "--generated", rc=2)
        self.assertIn("self-review-required", hold["issues"])
        reviewed = [*self.before, "--review-key", hold["self_review"]["key"], "--geometry",
                    "saved dimensions 10 by 5", "--function", "paths span the face"]
        self.assertEqual(self.call(*reviewed)["self_review"]["status"], "reviewed")
        self.gui.write_text(plate() + "; changed export\n")
        self.assertIn("self-review-required", self.call(*reviewed, rc=2)["issues"])
        self.assertIn("self-review-required", self.call(*self.before, rc=2)["issues"])

    def test_enclosed_magnet(self):
        report = self.call(*self.before, "--intent", "embedded magnet", rc=2)
        self.assertIn("pocket-spec-required", report["issues"])
        self.assertIn("pocket-spec-required", self.call(*self.before, rc=2)["issues"])

    def test_implicit_artwork_and_background_only(self):
        for path in (self.gui, self.cli):
            path.write_text(plate().replace("#000000", "#FFFFFF"))
        args = [*self.before[:-1], "0:A1:PLA:white:" + BLACK]
        no_points = self.call(*args, "--intent", "baby pink flowers on a white base", rc=2)
        self.assertIn("artwork-required", no_points["issues"])
        background = self.call(*args, "--intent", "magenta logo on a white coaster",
                               "--artwork", "background:A1:white:0:5:0.4", rc=2)
        self.assertIn("design-required", background["issues"])
        self.assertIn("design-required", self.call(*args, "--artwork", "background:A1:white:0:5:0.4", rc=2)["issues"])

    def test_fit_with_artwork(self):
        spec = self.root / "fit.json"
        save(spec, dict(probes=[dict(axis="x",at=5,z=.2,centre=2,kind="gap",min=4.59,max=4.61)]))
        r = self.call(*self.before, "--artwork", "logo:A1:black:0:5:0.4", "--fit-spec",spec,rc=2)
        self.assertEqual(r["fit_probes"][0]["status"], "within-range")
        self.assertEqual(r["artwork"][0]["status"], "match")
        self.assertEqual(r["issues"],["self-review-required"])

    @unittest.skipUnless(shutil.which("uv"), "Optional workshop")
    def test_design_rechecked(self):
        for path in (self.gui,self.cli):
            path.write_text(plate().replace("LINE_WIDTH: 0.4","LINE_WIDTH: 0.15"))
        path=self.root/"design.json"
        regions=[dict(role="logo",slot="A1",tool=0,colour="black",min_mm=.36,
                      polygon=[[x-.02,0],[x+.02,0],[x+.02,10],[x-.02,10]]) for x in (0,5)]
        save(path,dict(regions=regions))
        args=[*self.before,"--design",path]
        r=self.call(*args,rc=2)
        self.assertEqual(r["issues"],["self-review-required"])
        verified=[*args,"--review-key",r["self_review"]["key"],"--geometry","opened 2 parts","--function","both strokes visible"]
        job=self.call(*verified)["job"]
        self.assertEqual(job["state"],"ready")
        self.call("clear",job["id"],"clear")
        regions[0]["min_mm"]=.6
        save(path,dict(regions=regions))
        self.call("reserve",job["id"],"--gui",self.gui,"--leveling","on","--flow-cal","auto","--bed-temp","60","--idle","--go",rc=1)
        held=self.call(*verified,rc=2)
        self.assertIn("thin-colour",held["issues"])
        self.assertIn("self-review-required",held["issues"])
        self.assertIn("design-required",self.call(*self.before,rc=2)["issues"])

    def test_magenta_fill_printed_white(self):
        for path in [self.gui, self.cli]:
            path.write_text(plate().replace("#000000", "#FFFFFF"))
        args = [*self.before[:-1], "0:A1:PLA:white:" + BLACK]
        hold = self.call(*args, "--artwork", "pink fill:A2:#FF00FF:0:5:0.4",
                         "--artwork", "border:A1:white:5:5:0.4", "--brief", rc=2)
        fill, border = hold["artwork"]
        self.assertEqual(fill["observed"]["slice_colour"], "#FFFFFF")
        self.assertEqual(fill["status"], "mismatch")
        self.assertEqual(border["status"], "match")
        self.assertEqual(hold["job"]["state"], "hold")
        self.assertIn("artwork-mismatch", hold["issues"])

    def test_wall_generator_reversion(self):
        for wall in ("arachne", "classic"):
            self.settings["wall_generator"] = wall
            self.store()
            for path in (self.gui, self.cli):
                path.write_text(plate() + f"; wall_generator = {wall}\n")
            result = self.call(*self.before, "--wall-generator", "arachne", rc=0 if wall == "arachne" else 2)
            if wall == "arachne":
                job = result["job"]["id"]
                self.call("clear", job, "clear")
            else:
                self.assertIn("wall-generator-unverified", result["issues"])
                self.call("reserve", job, "--gui", self.gui, "--idle", "--go",
                          "--leveling", "on", "--flow-cal", "auto", "--bed-temp", "60", rc=1)

    def test_finish_preflight(self):
        import finishing
        trial = finishing.make_plan("smooth", dict(curved_walls=False, broad_top=True), "pla", None)
        report = self.root / "finish.json"
        save(report, dict(finish=trial, material="pla", state="review"))
        for speed in ("60", "200"):
            self.settings.update(trial["settings"], outer_wall_speed=[speed])
            self.store()
            emitted = dict(trial["settings"], outer_wall_speed=speed)
            for path in (self.gui, self.cli):
                path.write_text(plate() + "".join(f"; {k} = {v}\n" for k,v in emitted.items()))
            result = self.call(*self.before, "--finish-report", report, "--brief", rc=2)
            self.assertIn("surface-review-required", result["issues"])
            if speed == "60":
                self.assertNotIn("finish-mismatch-outer_wall_speed", result["issues"])
            self.assertEqual(result["settings_review"]["finish"], trial)
            if speed == "200":
                self.assertIn("finish-mismatch-outer_wall_speed", result["issues"])

    def test_same_layer_swap(self):
        self.settings["filament_settings_id"] = [BLACK] * 5
        self.store()
        for path in (self.gui, self.cli):
            path.write_text(plate(1).replace("G0 X5", "T1\n; FEATURE: Bridge\nM400 U1\nG0 X5"))
        r = self.call(*self.before[:-1], "0:external:PLA:black", "--map", "1:A1:PLA:black", rc=2)
        self.assertIn("mixed-external-feeds-review", r["issues"])
        self.assertIn("possible-duplicate-pause", r["issues"])
        self.assertEqual(r["changes"]["bridges"], [1])
        self.assertEqual(r["changes"]["deposition_order"][1]["from_slot"], "external")
        self.assertEqual(r["settings_review"]["unused_project_entries"], [2, 3, 4])

    def test_monitor_handoff(self):
        self.call("watch","policy","pause-confirmed")
        job=self.call(*self.before)["job"]["id"]
        self.call("clear",job,"clear")
        self.call("reserve",job,"--approval",self.approval(job),"--gui",self.gui,"--leveling","on","--flow-cal","auto","--bed-temp","60","--idle","--go")
        active=self.call("active",job,"--observed-job",PRIVATE,"--device-state","printing","--run","run-1","--observe-only")
        self.assertEqual(active["watch_policy"],"observe-only")
        watch=self.call("watch","start","--job",job,"--manual")
        self.assertEqual(watch["binding"],[PRIVATE,PRIVATE,"run-1"])
        self.assertEqual(self.call("watch","prompt",job)["policy"],"observe-only")
        self.assertEqual(self.call("finish",job,"finished")["state"],"finished")
        self.assertEqual(self.call("watch","policy")["policy"],"pause-confirmed")

    def test_send(self):
        job = self.call(*self.before)["job"]["id"]
        reserve = [
            "reserve",
            job, "--approval", self.approval(job),
            "--gui",
            self.gui,
            "--leveling",
            "on",
            "--flow-cal",
            "auto",
            "--bed-temp",
            "60",
            "--idle",
            "--go",
        ]
        self.call(*reserve, rc=1)
        self.call("clear", job, "clear")
        self.call("event", job, "file-picker-failed")
        self.assertTrue(self.call(*self.before)["job"]["plate_confirmation_current"])
        reserve[3] = self.approval(job)
        self.gui.write_text(plate() + "; change")
        self.call(*reserve, rc=1)
        self.gui.write_text(plate())
        self.call(*reserve)
        self.call(*reserve, rc=1)
        self.call(*self.before, rc=1)
        self.call("active", job, "--observed-job", "other", "--device-state", "printing", rc=1)
        self.call("active", job, "--observed-job", PRIVATE, "--device-state", "printing")
        self.call("finish", job, "ok")
        result = self.call("feedback", "--last-job")
        self.assertNotIn(PRIVATE, json.dumps(result))
        self.assertIn("file-picker-failed", result["interventions_and_failures"])
        self.pref.unlink()
        found = self.call(*self.query)
        self.assertEqual(found["selected"]["reason"], "successful-slot")
        self.assertEqual(found["previous_calibration"]["flow_cal"], "auto")
        self.call(*self.query, "--slot", "A2", rc=2)
        self.assertFalse(self.call(*self.before)["job"]["plate_confirmation_current"])

    def test_profile_changed_after_clear(self):
        job = self.call(*self.before)["job"]["id"]
        self.call("clear", job, "clear")
        key = self.approval(job)
        save(self.user / (BLACK + ".json"), dict(inherits=BASE, nozzle_temperature=["220"]))
        self.call(
            "reserve",
            job, "--approval", key,
            "--gui",
            self.gui,
            "--leveling",
            "on",
            "--flow-cal",
            "auto",
            "--bed-temp",
            "60",
            "--idle",
            "--go",
            rc=1,
        )

    def test_history_expiry(self):
        job = self.call(*self.before)["job"]["id"]
        self.call("clear", job, "clear")
        path = self.root / "jobs.json"
        records = json.loads(path.read_text())
        records[-1]["clear_until"] = 1
        save(path, records)
        self.assertFalse(self.call("status", "--printer", PRIVATE)["plate_confirmation_current"])
        self.call(*self.before, "--job", "other")
        self.call("clear", job, "clear", rc=1)

    def test_camera_stream_fallback(self):
        executable = self.root / "ffmpeg"
        executable.write_text("""#!/bin/sh
for arg in "$@"; do
 case "$arg" in
  *stream1) echo secret >&2; exit 1 ;;
 esac
done
echo data > "$arg"
""")
        executable.chmod(0o700)
        self.env["PATH"] = str(self.root) + os.pathsep + self.env["PATH"]
        save(self.root / "camera.json", dict(host=PRIVATE, user="person", password="secret"))
        p = subprocess.run(
            [sys.executable, ROOT / "skills/print-watch/scripts/camera.py", "snapshot"],
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("fallback stream 2", p.stdout)
        self.assertNotIn("secret", p.stdout + p.stderr)

    def test_tool_specific(self):
        self.gui.write_text(plate().replace("G1 X5", "T1\nM104 S211\nG1 X5"))
        targets = self.call("inspect", self.gui)["targets"]
        self.assertEqual(targets["0"], [[190], []])
        self.assertEqual(targets["1"], [[211], [211]])

    def test_archived_custom_events(self):
        with zipfile.ZipFile(self.project, "a") as z:
            z.writestr(
                "Metadata/custom_gcode_per_layer.xml", '<custom_gcodes><layer top_z="1" /></custom_gcodes>'
            )
        self.assertEqual(self.call("audit", self.project, rc=2)["checks"]["custom_layer_events"], "review")

    def test_fit(self):
        spec = self.root / "spec.json"
        probe = dict(axis="x", at=5, z=0.2, centre=2, kind="gap", min=4.59, max=4.61)
        bump = dict(probe, kind="material", centre=5, min=0.39, max=0.41)
        save(spec, dict(probes=[probe, bump]))
        self.call("fit", self.gui, "--spec", spec)
        save(spec, dict(probes=[probe, dict(bump, centre=3)], simplified=True))
        result = self.call("fit", self.gui, "--spec", spec, rc=2)
        held = self.call(*self.before, "--fit-spec", spec, rc=2)
        self.assertIn("simplified-fit-review", held["issues"])
        self.assertIn("fit-unverified", held["issues"])
        self.assertIn("fit-spec-required", self.call(*self.before, rc=2)["issues"])
        self.assertIn("stiffness", result["warning"])
        self.assertEqual(result["probes"][1]["status"], "missing-or-blocked")

    def test_adhesion(self):
        report = dict(
            summary=dict(size_mm=[20, 20, 90], bed_contact_mm2=383.5, height_to_base_ratio=4.5), issues=[]
        )
        adhesion.assess(report, "PLA", "Textured PEI")
        self.assertFalse(report["issues"])
        adhesion.assess(report, "PLA", "Textured PEI", "poor", "observed")
        self.assertTrue(report["issues"])
        report["summary"]["bed_contact_mm2"] = 150
        adhesion.assess(report, "PLA", "Textured PEI", "unknown", "configured")
        self.assertTrue(report["issues"])
        adhesion.assess(report, "PLA", "Textured PEI", "unknown", "observed")
        self.assertFalse(report["issues"])

    def test_camera(self):
        (self.root / "printlog.jsonl").write_text(json.dumps({"note": "room camera " + PRIVATE}))
        (self.root / "camera.json").write_text("{")
        p = subprocess.run(
            [sys.executable, ROOT / "skills/print-watch/scripts/camera.py", "snapshot"],
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 1)
        self.assertIn("history", p.stdout)
        self.assertNotIn(PRIVATE, p.stdout + p.stderr)
        self.assertIn("invalid JSON", p.stdout)


if __name__ == "__main__":
    unittest.main()
