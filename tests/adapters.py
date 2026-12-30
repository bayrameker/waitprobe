"""Run optional framework integrations and compare every observation to a fixture."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from waitprobe import check, coverage, decode, request, schedules, validate
from waitprobe.plans import DEFAULT_KEYS
from waitprobe.runner import command

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def cases(runtime: str):
    all_orders = request(DEFAULT_KEYS, schedules(DEFAULT_KEYS, batches=True))
    singles = request(DEFAULT_KEYS, schedules(DEFAULT_KEYS))
    starts = request(DEFAULT_KEYS, schedules(DEFAULT_KEYS, depth=1))
    flat = request(("paper",), schedules(("paper",)))
    if runtime == "python":
        py = [sys.executable, str(ROOT / "adapters/python/langgraph_probe.py")]
        yield "langgraph-python", all_orders, py
        yield "langgraph-restart", all_orders, [*py, "--restart"]
    else:
        directory = ROOT / "adapters/node"
        for name, script in [("langgraph-js", "langgraph.mjs"), ("langgraph-sdk", "sdk.mjs")]:
            yield name, all_orders, ["node", str(directory / script)]
        mastra = ["node", str(directory / "mastra.mjs")]
        yield "mastra-flat", flat, [*mastra, "--time-travel"]
        for backend, flags in [("memory", []), ("libsql", ["--libsql"])]:
            yield f"mastra-resume-{backend}", singles, [*mastra, *flags]
            yield f"mastra-labels-{backend}", singles, [*mastra, *flags, "--labels"]
            yield f"mastra-travel-{backend}", starts, [*mastra, *flags, "--time-travel"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", choices=["python", "node"])
    parser.add_argument("--out", type=Path, help="capture new data in a separate directory")
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(exist_ok=True, parents=True)
        if args.out.resolve() == RESULTS.resolve():
            parser.error("keep new captures separate until reviewed")
    failures = []
    for name, suite, argv in cases(args.runtime):
        trace = command(argv, 180)(suite)
        stats = coverage(trace)
        print(
            f"{name} · {stats.schedules} schedules · {stats.frames} frames · "
            f"{len(check(trace))} findings",
            flush=True,
        )
        if args.out:
            (args.out / f"{name}.json").write_text(
                json.dumps(trace, sort_keys=True, separators=(",", ":")) + "\n",
                encoding="utf-8",
            )
        else:
            expected = decode((RESULTS / f"{name}.json").read_bytes())
            validate(expected, suite)
            if trace != expected:
                failures.append(name)
    if failures:
        raise SystemExit(
            "Observations changed for "
            + ", ".join(failures)
            + ". Capture with --out and inspect the differences."
        )


if __name__ == "__main__":
    main()
