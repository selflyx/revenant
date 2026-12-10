"""Two-minute demo: kill an agent around a card charge and count what the card saw.

    python demo.py

Needs Python 3.11+ and nothing else. No API key, no network. The "card network"
is a local file, so every number printed here comes from reading that file back.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# The agent runs as a child process, which must import this checkout too.
os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [str(HERE), os.environ.get("PYTHONPATH")]))

from revenant.adapters.mutant_noledger import NoLedgerMutant  # noqa: E402
from revenant.adapters.reference import ReferenceAdapter  # noqa: E402
from revenant.adapters.reference_reconcile import ReconcileAdapter  # noqa: E402
from revenant.runner import sweep  # noqa: E402
from revenant.sink import EffectSink  # noqa: E402
from revenant.workloads import get_workload  # noqa: E402

# In the `linear` workload the card is charged at step 6; it is the 2nd effect of the run.
AFTER_STEP = ("mid", 6, "after the charge, before the agent saves its step")
AFTER_CHARGE = ("effect", 2, "the instant the charge lands, before anything records it")

SCENES = (
    ("No idempotency key", NoLedgerMutant, AFTER_STEP),
    ("Add an idempotency ledger", ReferenceAdapter, AFTER_STEP),
    ("Same ledger, crash a moment earlier", ReferenceAdapter, AFTER_CHARGE),
    ("Ledger + ask for the receipt before retrying", ReconcileAdapter, AFTER_CHARGE),
)


def charges_after_crash(adapter: type, mode: str, boundary: int, root: Path) -> list[dict]:
    """Run, hard-kill at ``boundary``, resume, and return what reached the card."""

    def argv_for(workdir: Path) -> list[str]:
        return [sys.executable, "-m", f"revenant.adapters.{adapter.name}",
                "--workload", "linear", "--workdir", str(workdir)]  # fmt: skip

    sweep(adapter, get_workload("linear"), root, mode=mode, boundaries=[boundary],
          argv_for=argv_for)  # fmt: skip
    return EffectSink(root / f"k{boundary}" / "effects.jsonl").filter("charge_card")


# Seconds to wait between scenes, for screen recordings. Changes pacing only.
PAUSE = float(os.environ.get("DEMO_PAUSE", "0"))


def main() -> list[int]:
    print("An agent sends an email, charges a card $19.99, writes a file.")
    print("We kill its process (no cleanup), restart it, and read what the card saw.")
    print("The card is a local file and the model is scripted: crash and resume logic only.\n")
    time.sleep(PAUSE)
    counts = []
    for number, (title, adapter, (mode, boundary, when)) in enumerate(SCENES, 1):
        print(f"{number}. {title}")
        print(f"   killed: {when}", flush=True)
        time.sleep(PAUSE / 2)
        with tempfile.TemporaryDirectory(prefix="revenant-demo-") as tmp:
            charges = charges_after_crash(adapter, mode, boundary, Path(tmp))
        counts.append(len(charges))
        for row in charges:
            print(f"   card <- {row['customer']}  ${row['amount_cents'] / 100:.2f}")
        verdict = "charged once" if len(charges) == 1 else f"CHARGED {len(charges)} TIMES"
        print(f"   {verdict}\n", flush=True)
        time.sleep(PAUSE)
    print("A ledger on your side cannot tell 'never sent' from 'sent, not recorded'.")
    print("Only the other side knows. Ask it, or give it an idempotency key it enforces.")
    return counts


if __name__ == "__main__":
    main()
