# WaitProbe

**Test what stays pending after a partial reply.** WaitProbe runs a local workflow through different reply orders and batches, then checks every intermediate state. It works with any runtime that can read and write JSON.

A print shop needs a choice of paper, ink and font. You pick the paper, refresh the page, and the form asks for paper again. A test of the final order can still pass.

We saw that pattern at the API boundary in the [LangGraph.js 1.8.2 fixture](results/README.md). Every one of 13 schedules returned the right final values. In 12 of them, a separate state read listed an answered question as pending.

```text
After sending paper        Expected             Observed
Live questions             ink, font            ink, font
Saved questions            ink, font            ink, font, paper
Delivered this round       paper ← reply-paper  paper ← reply-paper
Final answers              pending              pending
```

## Try it in a minute

Use Python 3.10 or later. The checker has no runtime dependencies. The demos need no API keys, model, or server.

**Single file.** Download [waitprobe.pyz](https://github.com/bayrameker/waitprobe/releases/latest/download/waitprobe.pyz) and run `python waitprobe.pyz demo --clean --batches`. The [release page](https://github.com/bayrameker/waitprobe/releases/latest) also includes a sample HTML report.

**From a checkout** you can run both controls directly.

```sh
python -m waitprobe demo --clean --batches --require batches
python -m waitprobe demo --batches --save trace.json --html report.html
```

The second command deliberately returns **1**. Open `report.html` offline. Select a step to inspect its observations, or compare the same replies sent together and separately. The demo simulates a lagging snapshot.

[![A WaitProbe report shows the live and saved questions, deliveries and final answers for a selected reply.](docs/report.png)](docs/adapters.md)

To install the `waitprobe` command in a virtual environment, run `python -m pip install .`. The examples below also work with `python -m waitprobe` from this checkout.

## Test your workflow

Start with the [SQLite inbox](examples/inbox.py). It handles one JSON request on stdin and returns one trace on stdout. Replace the operations inside `observe` with calls to your own system.

```sh
python -m waitprobe run --batches --require batches -- python examples/inbox.py
python -m waitprobe run --batches --save stale.json -- python examples/inbox.py --fault stale
python -m waitprobe shrink stale.json --match saved.stale --save small.json -- python examples/inbox.py --fault stale
```

The last two commands return **1** because the fault is present. The reduced example keeps two questions, the stale read after the first reply, and the correct final answer. Reduction replays the adapter. Use isolated synthetic data and trusted local commands.

| Question | Command |
| --- | --- |
| What will be sent to the adapter? | `python -m waitprobe plan --only paper,ink+font` |
| Does the trace include every single-reply transition? | `python -m waitprobe check trace.json --require transitions` |
| What changed between two equivalent suites? | `python -m waitprobe compare before.json after.json --json` |
| Can I inspect a real observation offline? | `python -m waitprobe check results/langgraph-js.json --html js.html` |

Exit **0** means the selected checks passed, **1** means a finding or coverage gap, and **2** means invalid data, incompatible suites, or an execution error. `compare` fails on new findings only. A passing comparison can still contain known failures.

## Choose a budget

- **All orders** tries each single-reply permutation, up to 6 questions.
- **`--batches`** includes all ordered partitions, up to 5 questions. For three questions this gives 13 schedules and 44 observations.
- **`--transitions`** covers every pair of previously submitted keys and next single reply, up to 9 questions. Nine questions take 630 complete runs for 2,304 transitions. Exhaustive ordering takes 362,880 runs. See the [construction and its limits](docs/coverage.md).
- **`--depth 1`** stops after the first submission. **`--only`** selects an exact path or prefix and can be repeated. A plus joins keys in a batch.

## Scope

All questions in a wave must be independently answerable at the start, each exactly once. A step is observed after the submission settles. Each question has a distinct synthetic answer so a misrouted value can be observed.

The checker separates live pending questions, a fresh read of saved state, receiver observations and final answers. Adapters may also report the primary question, resume labels and step entries. A trace contains observations of a specific interface. It cannot establish what a person saw, why an observation differed, or whether missing data is permanently lost.

Use a different contract for sequential interviews, retries, eventually consistent reads without a settling rule, or workflows in which one reply changes the meaning of another.

## Explore

- [11 recorded cases and their limits](results/README.md) · [Research and related work](docs/research.md)
- [Run LangGraph, the JS SDK and Mastra](docs/adapters.md) · [Implement the wire format](docs/protocol.md)
- [Coverage and comparison](docs/coverage.md) · [Tests and contributions](CONTRIBUTING.md)

Licensed under [AGPL-3.0-only](LICENSE).
