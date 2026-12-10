"""The window after an effect lands and before anything records it, and the no-false-PASS rule."""

import subprocess
import sys

import pytest

from revenant.adapters.reference import ReferenceAdapter
from revenant.adapters.reference_reconcile import ReconcileAdapter
from revenant.adapters.reference_sqlite import SqliteOutboxAdapter
from revenant.cli import main
from revenant.crash import killed_returncode
from revenant.ledger import Ledger
from revenant.runner import NotKilled, sweep
from revenant.sink import EffectSink
from revenant.tools import ChargeCard, invoke
from revenant.workloads import WORKLOAD_NAMES, get_workload

CHARGE = {"customer": "c1", "amount_cents": 4999}


def _argv_for(module, workload):
    return lambda workdir: [
        sys.executable, "-m", f"revenant.adapters.{module}",
        "--workload", workload, "--workdir", str(workdir),
    ]  # fmt: skip


def _sweep(cls, workload, tmp_path, mode):
    return sweep(
        cls, get_workload(workload), tmp_path, mode=mode, jobs=4,
        argv_for=_argv_for(cls.name, workload),
    )  # fmt: skip


@pytest.mark.parametrize("workload", WORKLOAD_NAMES)
def test_a_ledger_alone_repeats_the_effect(tmp_path, workload):
    result = _sweep(ReferenceAdapter, workload, tmp_path, "effect")
    assert not result.passed
    assert all(len(b.effects.duplicated) == 1 for b in result.boundaries)


def test_the_outbox_alone_repeats_it_too(tmp_path):
    assert not _sweep(SqliteOutboxAdapter, "linear", tmp_path, "effect").passed


@pytest.mark.parametrize("mode", ["boundary", "mid", "effect"])
@pytest.mark.parametrize("workload", WORKLOAD_NAMES)
def test_a_receipt_lookup_keeps_effects_exactly_once(tmp_path, workload, mode):
    result = _sweep(ReconcileAdapter, workload, tmp_path, mode)
    assert result.passed, result.failing()
    assert result.duplicated == 0


def test_reconcile_still_performs_an_effect_that_never_landed(tmp_path):
    sink = EffectSink(tmp_path / "effects.jsonl")
    tool = ChargeCard()
    with Ledger(tmp_path / "ledger.db") as ledger:
        ledger.begin(tool.idempotency_key(CHARGE), {"tool": tool.name, "args": CHARGE})
        assert invoke(tool, CHARGE, sink, ledger, reconcile=True).executed
        assert len(sink) == 1


def test_a_child_that_ignores_the_kill_is_an_error_not_a_pass(tmp_path):
    # Upstream reported "killed at 12/12 boundaries ... verdict: PASS" for this child.
    code = (
        "import os, sys; os.environ.pop('REVENANT_KILL_AT', None);"
        "from revenant.adapters.reference import main; sys.exit(main(sys.argv[1:]))"
    )
    with pytest.raises(NotKilled, match="was not killed"):
        sweep(
            ReferenceAdapter, get_workload("linear"), tmp_path,
            argv_for=lambda wd: [sys.executable, "-c", code,
                                 "--workload", "linear", "--workdir", str(wd)],
        )  # fmt: skip


def test_a_child_that_just_crashes_is_an_error_too(tmp_path):
    with pytest.raises(NotKilled, match="exit 3"):
        sweep(
            ReferenceAdapter, get_workload("linear"), tmp_path,
            argv_for=lambda wd: [sys.executable, "-c", "raise SystemExit(3)"],
        )


def test_die_runs_no_cleanup(tmp_path):
    marker = tmp_path / "cleaned_up"
    code = (
        "import atexit, pathlib, sys; from revenant.crash import die\n"
        "mark = pathlib.Path(sys.argv[1])\n"
        "atexit.register(mark.touch)\n"
        "try:\n    die()\nfinally:\n    mark.touch()\n"
    )
    proc = subprocess.run([sys.executable, "-c", code, str(marker)], check=False)
    assert proc.returncode == killed_returncode()
    assert not marker.exists()


def test_cli_effect_mode_exit_codes(capsys):
    run = ["run", "--workload", "linear", "--mode", "effect", "--jobs", "3", "--adapter"]
    assert main([*run, "reference"]) == 1
    assert "duplicated: 3" in capsys.readouterr().out
    assert main([*run, "reference_reconcile"]) == 0


@pytest.mark.parametrize(
    "extra", [["--mode", "effect", "--kill-at", "99"], ["--reconcile"], ["--naive-tools"]]
)
def test_cli_usage_errors(extra):
    with pytest.raises(SystemExit) as exc:
        main(["run", "--adapter", "reference", "--workload", "linear", *extra])
    assert exc.value.code == 2


@pytest.mark.parametrize("workload", WORKLOAD_NAMES)
def test_langgraph_needs_the_lookup_as_well(workload, capsys):
    pytest.importorskip("langgraph")
    run = ["run", "--adapter", "langgraph_sqlite", "--workload", workload,
           "--mode", "effect", "--jobs", "4"]  # fmt: skip
    assert main(run) == 1
    assert main([*run, "--reconcile"]) == 0
    last = capsys.readouterr().out.splitlines()[-1]
    assert "duplicated" not in last and "verdict: PASS" in last
