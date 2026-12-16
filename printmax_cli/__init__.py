"""Run the same CLI as an unpacked checkout."""
from pathlib import Path
import runpy
import sys


def run():
    folder = Path(__file__).resolve().parent / "skills/print-send/scripts"
    sys.path.insert(0, str(folder))
    runpy.run_path(str(folder / "printmax.py"), run_name="__main__")
