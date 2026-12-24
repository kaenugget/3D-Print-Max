"""Talk to a subprocess using the official SDK over actual stdio."""

import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("mcp"), "Install the mcp extra for protocol checks")
class Protocol(unittest.IsolatedAsyncioTestCase):
    async def test_read_only_tools(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "private customer.gcode"
            shutil.copyfile(ROOT / "examples/agent-check/artwork.gcode.txt", source)
            private = folder / "owner-store"
            server = StdioServerParameters(
                command=sys.executable,
                args=["-B", str(ROOT / "printmax"), "mcp", "--slice", str(source)],
                env=dict(os.environ, PRINTMAX_HOME=str(private), PYTHONUTF8="1"),
            )
            async with stdio_client(server) as (r, w), ClientSession(r, w) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                self.assertTrue(all(t.annotations.readOnlyHint for t in tools))
                self.assertEqual(
                    {t.name for t in tools},
                    {
                        "list_slices",
                        "inspect_slice",
                        "check_fit",
                        "check_colour_depth",
                        "trial_settings",
                        "print_recipes",
                        "reference_kits",
                        "diagnose",
                        "coaster_demo",
                    },
                )

                async def tool(name, **args):
                    result = await session.call_tool(name, args)
                    self.assertFalse(result.isError, str(result))
                    self.assertNotIn("private customer", str(result))
                    return result.structuredContent or json.loads(result.content[0].text)

                self.assertEqual(len((await tool("reference_kits"))["models"]), 39)
                kit = await tool("reference_kits", kind="linework")
                self.assertEqual(kit["files"], ["linework.stl"])
                self.assertNotIn("report", kit)
                self.assertNotIn(str(ROOT), str(kit))
                self.assertEqual(len(kit["reference_slices"]["trials"]), 6)
                self.assertTrue((await session.call_tool("reference_kits", {"kind":"../"})).isError)
                files = await tool("list_slices")
                self.assertEqual(len(files["files"]), 1)
                info = await tool("inspect_slice", file_id="slice-1")
                self.assertEqual(info["file_sha256"], files["files"][0]["sha256"])
                self.assertEqual(info["layers"], 3)
                self.assertEqual(info["support_check"]["layers_checked"], 3)
                self.assertEqual(info["support_check"]["gcode_sha256"], info["gcode_sha256"])
                self.assertNotIn("view_png", str(info))
                depth = await tool(
                    "check_colour_depth",
                    file_id="slice-1",
                    xy=[[5, 2], [5, 6], [5, 9]],
                    top_mm=0.48,
                    filament=2,
                    min_mm=0.36,
                )
                self.assertEqual(depth["points"][0]["assigned_mm"], 0.28)
                self.assertEqual(depth["points"][1]["surface_filament"], 1)
                self.assertEqual(depth["points"][2]["status"], "unassessed")
                span = await tool(
                    "check_fit",
                    file_id="slice-1",
                    axis="y",
                    at=5,
                    z=0.48,
                    centre=4,
                    minimum=3.5,
                    maximum=3.7,
                )
                self.assertEqual(span["probes"][0]["width_mm"], 3.6)
                self.assertEqual((await tool("coaster_demo"))["before"][2]["status"], "mismatch")
                self.assertTrue(
                    (await tool("trial_settings", material="pla", goal="logo"))["experiment"]
                )
                trial = await tool("trial_settings", material="pla", goal="logo", model="P1S", nozzle=0.6)
                self.assertEqual(trial["machine"], "Bambu Lab P1S 0.6 nozzle")
                self.assertNotIn("A1",trial["process_target"])
                self.assertTrue((await tool("print_recipes"))["recipes"])
                self.assertTrue((await tool("diagnose", symptom="corners lifting"))["hypotheses"])
                for args in [{"file_id": "../file"}, {"file_id": "slice-1", "plate": 2}]:
                    self.assertTrue((await session.call_tool("inspect_slice", args)).isError)
                source.write_text("changed")
                self.assertTrue(
                    (await session.call_tool("inspect_slice", {"file_id": "slice-1"})).isError
                )
            self.assertFalse(private.exists())
