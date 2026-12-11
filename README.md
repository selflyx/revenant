# revenant

**Finds the crash that makes an agent repeat a write: the second charge, the second email.**

Based on [revenant](https://github.com/aliabbas-muhammadi/revenant) by Ali Abbas (MIT).

| # | The agent has | Process killed | Card charged |
|---|---|---|---|
| 1 | no idempotency key | after the charge, before saving its step | **2** |
| 2 | an idempotency ledger | same place | 1 |
| 3 | the same ledger | a moment earlier: charged, nothing recorded yet | **2** |
| 4 | ledger + receipt lookup | same place as 3 | 1 |

**Row 3 is the point: a ledger still double-charged when the crash came a moment earlier.**

## Run it in 10 seconds

```bash
git clone https://github.com/selflyx/revenant
cd revenant
python demo.py
```

Python 3.11 or newer. Nothing to install, no API key, no network. Tested on Windows and Linux.

The "card" is a local file and the model is scripted. This shows crash and resume logic only.

![python demo.py: the card is charged 2, 1, 2 and 1 times](docs/demo.gif)

## The fix

A ledger records "about to charge", charges, then records "charged". Die between the last two and
it cannot tell "never sent" from "sent, not recorded". So before repeating an unconfirmed write,
ask the other side whether it already happened (`revenant/tools.py`):

```python
residue = reconcile and ledger.is_unconfirmed(key)   # left over from a crash?
...
if residue and tool.landed(args, sink):              # the other side already has it
    ledger.commit(key)                               # record it, do not repeat it
```

If the other side cannot be searched, send it an idempotency key that it enforces.

## Run the harness (10 minutes)

From the repo folder, still nothing to install:

```bash
python -m revenant.cli list
python -m revenant.cli run --adapter reference --workload linear --mode effect
python -m revenant.cli run --adapter reference_reconcile --workload linear --mode effect
```

The first run exits 1 (`duplicated: 3 ... verdict: FAIL`). The second exits 0
(`verdict: PASS_WITH_UNCONFIRMED`: the kill left entries unconfirmed, and the resume settled them
without repeating any).

The same on LangGraph, in a virtual environment:

```bash
python -m venv ../revenant-venv
source ../revenant-venv/bin/activate        # Windows: ..\revenant-venv\Scripts\activate
python -m pip install -e ".[langgraph]" pytest
python -m revenant.cli run --adapter langgraph_sqlite --workload linear --mode effect
python -m revenant.cli run --adapter langgraph_sqlite --workload linear --mode effect --reconcile
python -m pytest                            # about 5 minutes
```

## Three places to kill

| `--mode` | The process dies | Catches |
|---|---|---|
| `boundary` (default) | right after a step is saved | resume that diverges, loses or invents steps |
| `mid` | after the tool call returned, before the step is saved | retries with no idempotency key |
| `effect` (new here) | right after the effect lands, before anything records it | a ledger that trusts itself |

For every kill the harness checks that the resumed run has the same state hashes as an
uninterrupted one, that each effect happened exactly once, and that no step was lost or invented.
Attempts and effects are counted separately: trying twice is fine, charging twice is not.
Details: [DESIGN.md](DESIGN.md), [docs/ledger.md](docs/ledger.md).

## Test your own agent

Write a small adapter: [docs/writing-an-adapter.md](docs/writing-an-adapter.md). Your tools record
their effects through `EffectSink`, and your run honours `REVENANT_KILL_AT`. If the process is not
killed where the harness asked, the run stops with an error instead of reporting a pass.

## What this fork changes

Forked at upstream commit `30eba36` (9 December 2026). The harness, the ledger, the reference
runtimes and the LangGraph adapter are Ali Abbas's work.

1. **Windows works.** Upstream stops on Windows with `revenant needs SIGKILL`, and its test suite
   there gave 107 failed, 502 passed, 99 skipped (Python 3.12, LangGraph installed, LF checkout).
   The kill is now `TerminateProcess` on Windows (`revenant/crash.py`), and the kill tests run
   there.
2. **`effect` kill mode.** Upstream documents the window between an effect and its commit
   ([docs/ledger.md](docs/ledger.md)) but had no kill mode that lands in it on purpose.
3. **Receipt lookup.** `Tool.landed()`, `invoke(..., reconcile=True)`, the `reference_reconcile`
   adapter and `--reconcile` for LangGraph.
4. **No false pass.** Upstream reported `killed at 12/12 boundaries ... verdict: PASS` for a child
   that was never killed. That is now an error. Test:
   `tests/test_effect_kill.py::test_a_child_that_ignores_the_kill_is_an_error_not_a_pass`.
   To see both behaviours (on Linux; upstream does not run on Windows):

   ```bash
   git worktree add ../revenant-upstream 30eba36
   PYTHONPATH=../revenant-upstream python scripts/false_pass_repro.py   # upstream: verdict: PASS
   PYTHONPATH=. python scripts/false_pass_repro.py                      # here: NotKilled
   ```
5. `demo.py` and its recording (`docs/demo.tape`), new tests, reports in `results/effect/`, a Windows
   job in CI, LF line endings.

## Limits

- The outside world is a local file and the model is scripted. This tests crash-and-resume logic,
  not your network, your model or your payment provider.
- The receipt lookup matches the exact record. A real destination needs a way to search, for
  example by a reference you send. If it cannot, it has to enforce an idempotency key itself.
- Two intentional, identical calls look like one. The upstream idempotency key already treats them
  so; real systems should key on a business id such as an invoice number.
- LangGraph running an interrupted node again is documented behaviour, not a LangGraph bug.
- This is not new research. The gap between an effect and its record is well known, and upstream
  [documents it](docs/ledger.md). This fork makes it something you can run.
- On Windows the checkpoint folder is not fsynced. Fine for process kills, not a power-cut test.

## Results

Every committed report, generated from `results/` by `scripts/render_tables.py`. `FAIL` rows for
mutants, naive tools and ledger-only `effect` runs are expected: they show the harness catching them.
`langgraph/ledgered-fanout` fails because a parallel branch gets caught in that same gap.

<!-- results-table:start -->
| result | adapter | workload | kill mode | chaos | boundaries passed | duplicated | unconfirmed | verdict |
|---|---|---|---|---|---:|---:|---:|---|
| [chaos/reference-branching-all](results/chaos/reference-branching-all.json) | reference | branching | boundary | all | 10/10 | 0 | 0 | PASS |
| [chaos/reference-branching-corrupt](results/chaos/reference-branching-corrupt.json) | reference | branching | boundary | corrupt | 10/10 | 0 | 0 | PASS |
| [chaos/reference-branching-dup](results/chaos/reference-branching-dup.json) | reference | branching | boundary | dup | 10/10 | 0 | 0 | PASS |
| [chaos/reference-branching-timeout](results/chaos/reference-branching-timeout.json) | reference | branching | boundary | timeout | 10/10 | 0 | 0 | PASS |
| [chaos/reference-fanout-all](results/chaos/reference-fanout-all.json) | reference | fanout | boundary | all | 5/5 | 0 | 0 | PASS |
| [chaos/reference-fanout-corrupt](results/chaos/reference-fanout-corrupt.json) | reference | fanout | boundary | corrupt | 5/5 | 0 | 0 | PASS |
| [chaos/reference-fanout-dup](results/chaos/reference-fanout-dup.json) | reference | fanout | boundary | dup | 5/5 | 0 | 0 | PASS |
| [chaos/reference-fanout-timeout](results/chaos/reference-fanout-timeout.json) | reference | fanout | boundary | timeout | 5/5 | 0 | 0 | PASS |
| [chaos/reference-linear-all](results/chaos/reference-linear-all.json) | reference | linear | boundary | all | 12/12 | 0 | 0 | PASS |
| [chaos/reference-linear-corrupt](results/chaos/reference-linear-corrupt.json) | reference | linear | boundary | corrupt | 12/12 | 0 | 0 | PASS |
| [chaos/reference-linear-dup](results/chaos/reference-linear-dup.json) | reference | linear | boundary | dup | 12/12 | 0 | 0 | PASS |
| [chaos/reference-linear-timeout](results/chaos/reference-linear-timeout.json) | reference | linear | boundary | timeout | 12/12 | 0 | 0 | PASS |
| [effect/langgraph-ledgered-branching](results/effect/langgraph-ledgered-branching.json) | langgraph_sqlite | branching | effect | none | 0/9 | 9 | 9 | FAIL |
| [effect/langgraph-ledgered-fanout](results/effect/langgraph-ledgered-fanout.json) | langgraph_sqlite | fanout | effect | none | 0/3 | 3 | 4 | FAIL |
| [effect/langgraph-ledgered-linear](results/effect/langgraph-ledgered-linear.json) | langgraph_sqlite | linear | effect | none | 0/3 | 3 | 3 | FAIL |
| [effect/langgraph-reconcile-branching](results/effect/langgraph-reconcile-branching.json) | langgraph_sqlite | branching | effect | none | 9/9 | 0 | 9 | PASS_WITH_UNCONFIRMED |
| [effect/langgraph-reconcile-fanout](results/effect/langgraph-reconcile-fanout.json) | langgraph_sqlite | fanout | effect | none | 3/3 | 0 | 4 | PASS_WITH_UNCONFIRMED |
| [effect/langgraph-reconcile-linear](results/effect/langgraph-reconcile-linear.json) | langgraph_sqlite | linear | effect | none | 3/3 | 0 | 3 | PASS_WITH_UNCONFIRMED |
| [effect/reference-branching](results/effect/reference-branching.json) | reference | branching | effect | none | 0/9 | 9 | 9 | FAIL |
| [effect/reference-fanout](results/effect/reference-fanout.json) | reference | fanout | effect | none | 0/3 | 3 | 3 | FAIL |
| [effect/reference-linear](results/effect/reference-linear.json) | reference | linear | effect | none | 0/3 | 3 | 3 | FAIL |
| [effect/reference_reconcile-branching](results/effect/reference_reconcile-branching.json) | reference_reconcile | branching | effect | none | 9/9 | 0 | 9 | PASS_WITH_UNCONFIRMED |
| [effect/reference_reconcile-fanout](results/effect/reference_reconcile-fanout.json) | reference_reconcile | fanout | effect | none | 3/3 | 0 | 3 | PASS_WITH_UNCONFIRMED |
| [effect/reference_reconcile-linear](results/effect/reference_reconcile-linear.json) | reference_reconcile | linear | effect | none | 3/3 | 0 | 3 | PASS_WITH_UNCONFIRMED |
| [langgraph/ledgered-branching](results/langgraph/ledgered-branching.json) | langgraph_sqlite | branching | mid | none | 10/10 | 0 | 0 | PASS |
| [langgraph/ledgered-fanout](results/langgraph/ledgered-fanout.json) | langgraph_sqlite | fanout | mid | none | 2/3 | 2 | 2 | FAIL |
| [langgraph/ledgered-linear](results/langgraph/ledgered-linear.json) | langgraph_sqlite | linear | mid | none | 12/12 | 0 | 0 | PASS |
| [langgraph/naive-branching](results/langgraph/naive-branching.json) | langgraph_sqlite | branching | mid | none | 0/10 | 24 | 0 | FAIL |
| [langgraph/naive-fanout](results/langgraph/naive-fanout.json) | langgraph_sqlite | fanout | mid | none | 1/3 | 5 | 0 | FAIL |
| [langgraph/naive-linear](results/langgraph/naive-linear.json) | langgraph_sqlite | linear | mid | none | 2/12 | 13 | 0 | FAIL |
| [mutants/mutant_checkpoint_first-linear](results/mutants/mutant_checkpoint_first-linear.json) | mutant_checkpoint_first | linear | mid | none | 9/12 | 0 | 0 | FAIL |
| [mutants/mutant_inplace-linear](results/mutants/mutant_inplace-linear.json) | mutant_inplace | linear | boundary | none | 0/12 | 0 | 0 | FAIL |
| [mutants/mutant_nocheckpoint-linear](results/mutants/mutant_nocheckpoint-linear.json) | mutant_nocheckpoint | linear | boundary | none | 2/12 | 21 | 0 | FAIL |
| [mutants/mutant_noledger-linear](results/mutants/mutant_noledger-linear.json) | mutant_noledger | linear | mid | none | 9/12 | 3 | 0 | FAIL |
| [mutants/mutant_volatile-linear](results/mutants/mutant_volatile-linear.json) | mutant_volatile | linear | boundary | none | 0/12 | 0 | 0 | FAIL |
| [outbox/reference_outbox-branching-mid](results/outbox/reference_outbox-branching-mid.json) | reference_outbox | branching | mid | none | 10/10 | 0 | 0 | PASS |
| [outbox/reference_outbox-branching](results/outbox/reference_outbox-branching.json) | reference_outbox | branching | boundary | none | 10/10 | 0 | 0 | PASS |
| [outbox/reference_outbox-fanout-mid](results/outbox/reference_outbox-fanout-mid.json) | reference_outbox | fanout | mid | none | 5/5 | 0 | 0 | PASS |
| [outbox/reference_outbox-fanout](results/outbox/reference_outbox-fanout.json) | reference_outbox | fanout | boundary | none | 5/5 | 0 | 0 | PASS |
| [outbox/reference_outbox-linear-mid](results/outbox/reference_outbox-linear-mid.json) | reference_outbox | linear | mid | none | 12/12 | 0 | 0 | PASS |
| [outbox/reference_outbox-linear](results/outbox/reference_outbox-linear.json) | reference_outbox | linear | boundary | none | 12/12 | 0 | 0 | PASS |
| [outbox/reference_sqlite-branching-mid](results/outbox/reference_sqlite-branching-mid.json) | reference_sqlite | branching | mid | none | 10/10 | 0 | 0 | PASS |
| [outbox/reference_sqlite-branching](results/outbox/reference_sqlite-branching.json) | reference_sqlite | branching | boundary | none | 10/10 | 0 | 0 | PASS |
| [outbox/reference_sqlite-fanout-mid](results/outbox/reference_sqlite-fanout-mid.json) | reference_sqlite | fanout | mid | none | 5/5 | 0 | 0 | PASS |
| [outbox/reference_sqlite-fanout](results/outbox/reference_sqlite-fanout.json) | reference_sqlite | fanout | boundary | none | 5/5 | 0 | 0 | PASS |
| [outbox/reference_sqlite-linear-mid](results/outbox/reference_sqlite-linear-mid.json) | reference_sqlite | linear | mid | none | 12/12 | 0 | 0 | PASS |
| [outbox/reference_sqlite-linear](results/outbox/reference_sqlite-linear.json) | reference_sqlite | linear | boundary | none | 12/12 | 0 | 0 | PASS |
| [reference-branching](results/reference-branching.json) | reference | branching | boundary | none | 10/10 | 0 | 0 | PASS |
| [reference-fanout](results/reference-fanout.json) | reference | fanout | boundary | none | 5/5 | 0 | 0 | PASS |
| [reference-linear](results/reference-linear.json) | reference | linear | boundary | none | 12/12 | 0 | 0 | PASS |
<!-- results-table:end -->

## Development

```bash
python -m pip install pytest ruff mypy
python -m pytest
python -m ruff check
python -m mypy
```

`make conformance` regenerates every report (Linux or macOS, needs `uv`).

## Licence and credit

MIT. Copyright (c) 2026 Ali Abbas, see [LICENSE](LICENSE). Fork changes are released under the
same licence, see [NOTICE](NOTICE).

Maintained by Selflyx. We build and run production AI for technical teams. [selflyx.com](https://selflyx.com) · hello@selflyx.com
