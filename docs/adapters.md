# Run the adapters

Run commands from the repository root. Framework packages are optional and installed independently from the checker. A command that observes contract violations returns 1 and still writes the trace. A setup or adapter error returns 2.

## A local inbox

```sh
python -m waitprobe run --batches -- python examples/inbox.py
python -m waitprobe run --only paper,ink,font --html dropped.html -- python examples/inbox.py --fault drop
```

The first run uses an in-memory SQLite table. The second deliberately skips the first delivery in a partial batch. The live list is kept in memory, the saved list comes from SQL, and final values are read from the table. [The protocol](protocol.md) describes how to replace this example.

## LangGraph for Python

Use Python 3.12 for the pinned integration environment.

```sh
python3.12 -m venv adapters/python/.venv
adapters/python/.venv/bin/python -m pip install -r adapters/python/requirements.txt
python -m waitprobe run --batches --save memory.json -- adapters/python/.venv/bin/python adapters/python/langgraph_probe.py
python -m waitprobe run --batches --save restart.json -- adapters/python/.venv/bin/python adapters/python/langgraph_probe.py --restart
```

The graph has one node for each independent question. The live list comes from the invocation result, the saved list from `get_state(config).interrupts`, and delivery is recorded immediately after `interrupt` returns. The terminal map comes from the graph result.

In restart mode each observation runs in its own interpreter with a file-backed `SqliteSaver`. Only the checkpoint file survives on the workflow side. The caller retains returned IDs for later submissions. This is a clean boundary restart. It does not exercise a mid-write failure.

The optional `--tasks` mode uses a functional entry point. It is an exploratory control because task visibility can be sequential. If every question is not initially available, the independent-wave assumption is unmet. Exclude such a run from comparisons of parallel backends.

## Node.js

Use Node.js 24.24.0 and the pinned Yarn 1 lockfile. Fresh installs were also verified on 22.22.0.

```sh
(cd adapters/node && npm exec --yes --package=yarn@1.22.22 -- yarn install --frozen-lockfile --ignore-scripts)
```

### LangGraph.js

```sh
python -m waitprobe run --batches --save graph.json -- node adapters/node/langgraph.mjs
python -m waitprobe shrink graph.json --match saved.stale --save small.json -- node adapters/node/langgraph.mjs
python -m waitprobe check small.json --html small.html
```

The live view is the result's `__interrupt__` field. The saved view flattens the latest `graph.getState(config).tasks[].interrupts`. A read by explicit historical checkpoint ID answers a different question. Receiver and final evidence are collected in the graph node and invocation result respectively.

### LangGraph SDK

```sh
python -m waitprobe run --batches --save sdk.json -- node adapters/node/sdk.mjs
```

The public `StreamOrchestrator` loads a local thread with one task per question. Completed tasks remain in the task list with no active interruptions. A new consumer loads the thread at each observation. The primary selection is compared with the first element of the public interrupt list. The local service records the commands issued through `respond` or `respondAll` and supplies the saved and terminal views. This isolates client behavior from runtime checkpoint handling.

### Mastra

```sh
python -m waitprobe run -- node adapters/node/mastra.mjs
python -m waitprobe run -- node adapters/node/mastra.mjs --labels
python -m waitprobe run --depth 1 -- node adapters/node/mastra.mjs --time-travel
python -m waitprobe run --depth 1 -- node adapters/node/mastra.mjs --time-travel --libsql
python -m waitprobe run --keys paper -- node adapters/node/mastra.mjs --time-travel
```

Use single replies. The default engine runs a starting step followed by parallel suspended steps, or one flat step for a one-key control. The key `begin` is reserved. The live view comes from `result.suspended`. The saved view is read using `getWorkflowRunById` and `createWorkflowStateReader`. Entries into a step and receipts of resume data are recorded separately.

By default the adapter resumes by step ID. `--labels` also creates unique labels and checks the reader's label map, while submission still uses step IDs. `--libsql` uses a fresh temporary database for each schedule. `--time-travel` tests just the **first** targeted replay. Use `--depth 1`. Its one-shot expectation is a test hypothesis for this simple workflow. Always interpret it alongside ordinary resume and the flat control.

## Verify the fixtures

```sh
adapters/python/.venv/bin/python -m tests.adapters python
python -m tests.adapters node
```

These commands verify the exact observations from the pinned versions. A known finding in a fixture is expected here. For a strict application gate use `waitprobe run` or `waitprobe check`. To capture new observations without replacing the checked-in evidence, add `--out /path/to/captures` to either integration command.

See [the measurements](../results/README.md) for all 11 cases.
