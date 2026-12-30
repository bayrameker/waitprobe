# Contributing to WaitProbe

A useful case describes what was submitted, which interface was observed, and how the observation differs from the declared one-shot contract. Please keep reports synthetic. Remove real prompts, customer IDs, endpoints and secrets.

## Local checks

Use a source checkout and Python 3.10 or later. These commands exercise the checker and the recorded adapters without installing a workflow runtime.

```sh
python -Werror -m unittest
python -m waitprobe demo --clean --batches --require batches
python -m waitprobe run --batches --require batches -- python examples/inbox.py
```

For the optional development checks, install the tools in a virtual environment.

```sh
python -m pip install ruff==0.15.12 mypy==2.5.0
ruff check .
ruff format --check .
mypy --strict --python-version 3.10 waitprobe
```

Build a portable copy with `python ci/portable.py` and check it with `python dist/waitprobe.pyz --version`. The archive contains only the checker, its report template, a launcher and the license. The optional adapters remain in the checkout.

The [GitHub Actions template](ci/github-actions.yml) contains the Python matrix, wheel smoke test, quality checks and pinned integration runs. It is an example under `ci/`. To enable it in your own repository, place it in `.github/workflows/`. A green fixture check means the observations matched the reviewed baseline. Application CI should gate on the exit status of `waitprobe run` or `waitprobe check`.

## Adding an adapter

1. Read the [protocol](docs/protocol.md) and start from [the inbox example](examples/inbox.py). Choose a stable adapter ID. Keep each schedule isolated.
2. Describe the source and timing of each observation. The runtime should expose independent waits at the same time. Use an explicit settling rule for asynchronous writes.
3. Include a passing control and one case the adapter can distinguish from that control. Keep the receiver instrumentation independent of the client that sends the answer.
4. Pin optional dependencies inside the adapter directory. The checker itself stays dependency-free.
5. For a changed fixture, capture to a separate directory, run the checker on both traces and explain changed observations. Do not copy production traces into the repository.

A reduced example should still show the same finding at the projected submission. A short counterexample and a clear statement of what it establishes help more than a count of affected schedules.

## Report changes

The report must open as a local file with no network access. Check keyboard navigation, the selected schedule and frame, small screens and the downloaded trace. Recheck a trace with no findings, a deliberate prefix and a blocked submission. Keep the accessible names of controls consistent with the text on screen.
