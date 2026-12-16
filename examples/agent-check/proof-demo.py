"""Create the same synthetic input used by printmax demo. Never print it."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills/print-send/scripts"))
from walkthrough import fixture

out = Path(sys.argv[1])
out.mkdir()
fixture(out)
