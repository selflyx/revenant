"""Reference runtime that looks for a receipt before repeating an unconfirmed effect.

A ledger alone cannot tell "the call never happened" from "it happened and the
process died before recording it". This variant asks the destination.
"""

from __future__ import annotations

from revenant.adapters.reference import ReferenceAdapter, main


class ReconcileAdapter(ReferenceAdapter):
    name = "reference_reconcile"
    reconcile_tools = True


if __name__ == "__main__":
    raise SystemExit(main(adapter_cls=ReconcileAdapter))
