"""Local stdio tools. Only explicitly supplied slices can be measured."""

import argparse
import hashlib
import tempfile
import zipfile
from pathlib import Path

import community
import settings
import slices
import walkthrough
import workbench


def configure(sub):
    p = sub.add_parser("mcp", help="Run the optional read-only MCP server over stdio")
    p.add_argument(
        "--slice",
        action="append",
        type=Path,
        default=[],
        help="Allow this specific sliced file. Repeat for more.",
    )


def bind(path):
    if (
        path.is_symlink()
        or not path.is_file()
        or not path.name.lower().endswith((".gcode", ".gcode.txt", ".3mf"))
    ):
        raise ValueError("Select a regular G-code or sliced 3MF file")
    path = path.resolve()
    if path.stat().st_size > 256 << 20:
        raise ValueError("Slice exceeds 256 MiB")
    return path, digest(path)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def server(paths, check):
    try:
        from mcp.server.fastmcp import FastMCP
        from mcp.types import ToolAnnotations
    except ImportError as exc:
        raise ValueError(
            'Install the optional MCP extra or use uv run --with "mcp>=1.23,<2" python printmax mcp'
        ) from exc
    allowed = {f"slice-{i}": bind(p) for i, p in enumerate(paths, 1)}
    app = FastMCP(
        "3D Print Max",
        instructions="Read-only measurements and trial suggestions. Never approve a send.",
    )
    hints = ToolAnnotations(
        readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
    )

    def measure(file_id, plate, read):
        if file_id not in allowed or plate < 1:
            raise ValueError("Choose a listed slice ID and a positive plate number.")
        path, original = allowed[file_id]
        try:
            if path.is_symlink() or path.resolve() != path or digest(path) != original:
                raise ValueError
            if zipfile.is_zipfile(path):
                with zipfile.ZipFile(path) as z:
                    if (
                        z.namelist().count(f"Metadata/plate_{plate}.gcode") != 1
                        or sum(i.file_size for i in z.infolist()) > 512 << 20
                    ):
                        raise ValueError
            elif plate != 1 or path.suffix.lower() == ".3mf":
                raise ValueError
            result = read(path)
            if digest(path) != original:
                raise ValueError
            return dict(file_id=file_id, file_sha256=original, plate=plate, **result)
        except Exception:  # noqa: BLE001 - avoid sharing local parser errors or private file paths over MCP
            raise ValueError(
                "Unassessed. Check the slice and plate. Restart after changing files."
            ) from None

    @app.tool(annotations=hints)
    def list_slices() -> dict:
        """List the IDs and file hashes provided at startup in argument order."""
        return {"files": [{"id": k, "sha256": value[1]} for k, value in allowed.items()]}

    @app.tool(annotations=hints)
    def inspect_slice(file_id: str, plate: int = 1) -> dict:
        """Summarize a Bambu plate and locate floating starts and unsupported spans. Check support holds."""

        def read(path):
            import support_review
            doc = slices.inspect(path, plate, foundations=True)
            result = {
                k: doc[k] for k in ("layers", "seconds", "grams", "layer_steps", "errors", "targets")
            }
            result["planned_pause_count"] = len(doc["pause_commands"])
            result["support_check"] = support_review.summary(doc["foundations"])
            result["gcode_sha256"] = doc["sha256"]
            return result

        return measure(file_id, plate, read)

    @app.tool(annotations=hints)
    def check_colour_depth(
        file_id: str,
        xy: list[tuple[float, float]],
        top_mm: float,
        filament: int,
        min_mm: float,
        plate: int = 1,
    ) -> dict:
        """Measure contiguous colour in 1-50 bed XY points at top Z. Use 1-based project filament, not AMS ID."""
        return measure(
            file_id,
            plate,
            lambda path: slices.coverage_depth(
                argparse.Namespace(
                    file=path, plate=plate, xy=xy, top=top_mm, filament=filament, min_mm=min_mm
                )
            ),
        )

    @app.tool(annotations=hints)
    def check_fit(
        file_id: str,
        axis: str,
        at: float,
        z: float,
        centre: float,
        minimum: float,
        maximum: float,
        kind: str = "gap",
        plate: int = 1,
    ) -> dict:
        """Measure one gap or material span along axis x or y at a perpendicular coordinate and Z, all in mm."""

        def read(path):
            probe = {
                "axis": axis,
                "at": at,
                "z": z,
                "centre": centre,
                "min": minimum,
                "max": maximum,
                "kind": kind,
            }
            doc = slices.inspect(path, plate, {"probes": [probe]})
            return {
                "probes": doc["probes"],
                "errors": doc["errors"],
                "gcode_sha256": doc["sha256"],
                "limits": "Sampled bead widths only. Check the fit on the cooled part.",
            }

        return measure(file_id, plate, read)

    @app.tool(annotations=hints)
    def trial_settings(material: str, goal: str = "", model: str | None = None, nozzle: float | None = None) -> dict:
        """List trials for pla, petg or tpu. Supply a listed goal to get a small experiment or include both Studio model and nozzle diameter in mm."""
        if material not in settings.FILAMENTS or goal and goal not in settings.GOALS:
            raise ValueError("Choose a listed product and goal.")
        return settings.run(argparse.Namespace(material=material, goal=goal, nozzle=nozzle, model=model))

    @app.tool(annotations=hints)
    def print_recipes(tested_only: bool = True) -> dict:
        """Compare setup and evidence from the bundled recipe index. Include unverified trials only by request."""
        return {"recipes": community.recipes(tested=tested_only)}

    @app.tool(annotations=hints)
    def reference_kits(kind: str = "") -> dict:
        """List printable kits or get one kit's instructions and stock slice evidence by name."""
        if not kind:
            return dict(models=workbench.MODELS)
        if kind not in workbench.MODELS:
            raise ValueError("Choose a listed kit.")
        try:
            kit = workbench.run(argparse.Namespace(cmd="library", kind=kind))
            kit.pop("report")
            kit["files"] = [Path(f).name for f in kit["files"]]
            return kit
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError("Cannot verify the installed kit. Check the installation.") from None

    @app.tool(annotations=hints)
    def diagnose(symptom: str) -> dict:
        """Rank possible causes from the built-in defect guide using a short description."""
        if not 1 <= len(symptom.strip()) <= 500:
            raise ValueError("Supply a short description.")
        return workbench.run(argparse.Namespace(cmd="diagnose", symptom=[symptom]))

    @app.tool(annotations=hints)
    def coaster_demo() -> dict:
        """Measure synthetic before and after slices. The 0.36 mm target belongs to this example only."""
        result = {"synthetic": True, "target_mm": 0.36}
        with tempfile.TemporaryDirectory() as tmp:
            for stage in ("before", "after"):
                regions = walkthrough.fixture(Path(tmp), fixed=stage == "after")
                result[stage] = walkthrough.measure(Path(tmp), regions, check)
        return result

    return app
