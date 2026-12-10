"""A child that ignores the kill. Upstream 30eba36 reports PASS; this fork raises NotKilled.

Run it against whichever ``revenant`` is on PYTHONPATH (see the README).
"""

import os
import sys
import tempfile
from pathlib import Path

from revenant.adapters.reference import ReferenceAdapter, main
from revenant.report import summary_line
from revenant.runner import sweep
from revenant.workloads import get_workload

if sys.argv[1:2] == ["child"]:
    os.environ.pop("REVENANT_KILL_AT", None)  # the adapter that never implements the kill
    raise SystemExit(main(sys.argv[2:]))


def argv_for(workdir: Path) -> list[str]:
    return [sys.executable, __file__, "child", "--workload", "linear", "--workdir", str(workdir)]


with tempfile.TemporaryDirectory() as root:
    result = sweep(ReferenceAdapter, get_workload("linear"), Path(root), argv_for=argv_for)
    print(summary_line(result))
