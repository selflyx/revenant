"""The demo's printed story is checked, so it cannot drift from what the code does."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_demo_charges_twice_once_twice_once(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "demo.py")], capture_output=True, text=True,
        cwd=tmp_path, timeout=120,
    )  # fmt: skip
    assert proc.returncode == 0, proc.stderr
    lines = [x.strip() for x in proc.stdout.splitlines()]
    verdicts = [x for x in lines if x.lower().startswith("charged")]
    assert verdicts == ["CHARGED 2 TIMES", "charged once", "CHARGED 2 TIMES", "charged once"]
