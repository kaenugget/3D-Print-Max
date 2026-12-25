"""Offline fabrication tools. Optional Python packages are isolated in uv."""

import zipfile
import argparse, sys, tempfile, subprocess
from pathlib import Path

try:
    from core import encode, require
    from parts import calibrate, assemble
except ImportError as exc:
    sys.exit(f"{exc}. Install uv or the packages in {Path(__file__).parent / 'requirements.txt'}")


def parser():
    p = argparse.ArgumentParser(prog="printmax")
    sub = p.add_subparsers(dest="command", required=True)

    def tool(name, out=True, parent=sub):
        s = parent.add_parser(name)
        if out:
            s.add_argument("--out", required=True, type=Path, help="New output directory")
        return s

    from library import make, BUILDERS
    from filament_samples import NOTES

    sample = tool("sample")
    sample.add_argument("kind", choices=("support", "slide", "hooks", *NOTES, *BUILDERS))
    sample.set_defaults(run=make)

    for family, run, defaults in [
        (
            "calibrate",
            calibrate,
            dict(
                colour=dict(layer=0.12, first=0.2, target=0.24),
                fit=dict(diameter=6, depth=2, floor=1, wall=2),
                thread=dict(diameter=6, pitch=1.2),
                snap=dict(length=22, width=5, thickness=1.6),
            ),
        ),
        (
            "assemble",
            assemble,
            dict(
                split=dict(diameter=3, depth=5, wall=2, clearance=0.3),
                hinge=dict(diameter=3, wall=2, clearance=0.3, length=24),
                screw=dict(diameter=None, wall=2),
                insert=dict(diameter=None, depth=None, wall=2),
            ),
        ),
    ]:
        modes = sub.add_parser(family).add_subparsers(dest="kind", required=True)
        for name, params in defaults.items():
            s = tool(name, parent=modes)
            s.set_defaults(run=run, verify_a1=False)
            for key, v in params.items():
                s.add_argument(
                    "--" + key,
                    type=float,
                    required=v is None,
                    default=v,
                    help=f"mm (default {v})" if v is not None else "Required measured value in mm",
                )
            if family == "assemble" and name != "hinge":
                s.add_argument("model", type=Path)
                s.add_argument(
                    "--at", nargs=2, type=float, action="append", metavar=("X", "Y"), required=True
                )
            if name == "split":
                s.add_argument("--z", type=float, help="Cut Z, defaults to midpoint")
            if name == "colour":
                import printer_options
                printer_options.configure(s,swatch=True)
                s.add_argument(
                    "--verify-a1",
                    action="store_true",
                    help="Check two tools in a disposable Bambu Studio reference slice",
                )
            if name == "fit":
                s.add_argument("--offsets", default="-.10,0,.10,.20", help="Full diameter offsets")
            if name in ("thread", "snap"):
                s.add_argument(
                    "--clearances",
                    default=".15,.25,.35",
                    help="Radial thread clearance or snap clearance in mm",
                )
    from inspect_mesh import configure

    configure(tool)
    import builds
    builds.configure(tool)
    import in_place
    in_place.configure(tool)
    import proof
    proof.configure(tool)
    import design_review
    design_review.configure(tool)
    import photocheck
    photocheck.configure(tool)
    return p


def main():
    a = parser().parse_args()
    import printer_options
    machine=printer_options.bind(a)
    def run(folder):
        result=a.run(a,folder)
        if machine:
            result["hardware"]=machine
        return result
    if getattr(a, "out", None) is None:
        print(encode(run(None)))
        return
    require(not a.out.exists() and not a.out.is_symlink(), "Choose a new output directory")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=a.out.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        report = run(stage)
        report["command"] = [str(v) for v in sys.argv[1:]]
        output = encode(report)
        (stage / "report.json").write_text(output)
        require(not a.out.exists(), "Output exists")
        stage.rename(a.out)
        print(output)
        if report.get("holds"):
            sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except (
        zipfile.BadZipFile,
        subprocess.TimeoutExpired,
        ValueError,
        RuntimeError,
        ImportError,
        OSError,
        KeyError,
        IndexError,
        TypeError,
        AssertionError,
    ) as e:
        sys.exit(f"Unassessed. {e or type(e).__name__}")
