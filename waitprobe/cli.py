"""CLI for collecting observations and checking them independently."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from . import __version__
from .checks import Finding, check, compare
from .coverage import Point, coverage
from .demo import demo
from .plans import DEFAULT_KEYS, format_plan, parse_plan, schedules
from .protocol import MAX_BYTES, Trace, decode, request
from .runner import command, shrink


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="waitprobe", description=__doc__)
    root.add_argument("--version", action="version", version=f"waitprobe {__version__}")
    sub = root.add_subparsers(dest="action", required=True)
    for name, description in (
        ("plan", "write a JSON request for an adapter, without running it"),
        ("demo", "run a synthetic example without external dependencies"),
        ("run", "collect and check a suite, with the adapter command after --"),
        ("check", "inspect a saved trace offline"),
        ("compare", "fail on new findings between equivalent suites"),
        ("shrink", "replay and reduce a finding, with the adapter command after --"),
    ):
        cmd = sub.add_parser(name, help=description, description=description)
        if name != "plan":
            cmd.add_argument(
                "--json", action="store_true", help="print machine-readable findings"
            )
        if name in ("plan", "run", "demo"):
            cmd.add_argument(
                "--keys", default=",".join(DEFAULT_KEYS), help="comma-separated keys"
            )
            modes = cmd.add_mutually_exclusive_group()
            modes.add_argument(
                "--batches", action="store_true", help="include simultaneous replies"
            )
            modes.add_argument(
                "--transitions",
                action="store_true",
                help="cover every next single reply per submitted set with a minimum number of orders",
            )
            group = cmd.add_mutually_exclusive_group()
            group.add_argument(
                "--only",
                action="append",
                help="a schedule or prefix, e.g. paper,ink+font (repeatable)",
            )
            group.add_argument("--depth", type=int, help="cap the number of reply rounds")
        if name == "plan":
            continue
        if name in ("run", "demo", "check"):
            cmd.add_argument(
                "--require",
                choices=("transitions", "orders", "batches"),
                help="fail if the observed suite lacks the requested coverage",
            )
        if name == "demo":
            cmd.add_argument("--clean", action="store_true", help="disable the stale snapshot")
        if name in ("run", "shrink"):
            cmd.add_argument(
                "--timeout", type=float, default=120, help="seconds per adapter call"
            )
        if name in ("shrink", "check"):
            cmd.add_argument("trace", type=Path)
        if name == "shrink":
            cmd.add_argument("--match", help="select a finding code, e.g. saved.stale")
        if name == "compare":
            cmd.add_argument("before", type=Path)
            cmd.add_argument("after", type=Path)
        else:
            cmd.add_argument("--html", type=Path, help="write a standalone interactive report")
        if name in ("run", "demo", "shrink"):
            cmd.add_argument(
                "--save", type=Path, help="write raw observations to this JSON file"
            )
    return root


def _load(path: Path) -> Trace:
    with path.open("rb") as stream:
        return decode(stream.read(MAX_BYTES + 1))


def _suite(args: argparse.Namespace) -> Trace:
    keys = tuple(args.keys.split(","))
    if args.only is not None:
        if args.batches or args.transitions:
            raise ValueError("use --only without --batches or --transitions")
        return request(keys, (parse_plan(plan) for plan in args.only))
    return request(
        keys,
        schedules(keys, batches=args.batches, depth=args.depth, transitions=args.transitions),
    )


def _print_findings(findings: list[Finding]) -> None:
    for code, count in sorted(Counter(f.code for f in findings).items()):
        example = next(f for f in findings if f.code == code)
        print(f"  {count:4} × {example}")


def _report(trace: Trace, args: argparse.Namespace, attempts: int | None = None) -> int:
    findings = check(trace)
    stats = coverage(trace)
    requirement = getattr(args, "require", None)
    shortfall = requirement if requirement and not stats.meets(requirement) else None
    failed = bool(findings or shortfall)
    save = getattr(args, "save", None)
    if save:
        data = json.dumps(trace, sort_keys=True, separators=(",", ":")).encode()
        if len(data) > MAX_BYTES:
            raise ValueError("trace exceeds 16 MiB")
        save.write_bytes(data)
    if args.html:
        from .report import render

        args.html.write_text(render(trace, findings, stats, shortfall), encoding="utf-8")
    affected = len({item.plan for item in findings})
    total = stats.schedules
    observations = stats.frames
    if args.json:
        print(
            json.dumps(
                {
                    "adapter": trace["adapter"],
                    "version": trace["version"],
                    "schedules": total,
                    "affected": affected,
                    "frames": observations,
                    "coverage": asdict(stats),
                    "missing_coverage": shortfall,
                    "findings": [asdict(item) for item in findings],
                    **({"attempts": attempts} if attempts is not None else {}),
                }
            )
        )
    else:
        if attempts is not None:
            print(f"Replayed {attempts} case(s). Retained {', '.join(trace['keys'])}.")
        print(f"{trace['adapter']} {trace['version']}  ·  {observations} observations")
        status = "FAIL" if failed else "PASS"
        print(f"{status}  {affected}/{total} schedules affected, {len(findings)} findings")
        finals = (
            f"{stats.correct_final}/{stats.finished} correct final answer sets"
            if stats.finished
            else "no final answers observed"
        )
        print(f"  {stats.finished}/{total} finished, {stats.blocked} blocked, {finals}")
        print(
            f"  {stats.transitions}/{stats.possible_transitions} single-reply transitions, "
            f"{stats.prefixes} distinct prefixes, {stats.comparable_sets} sets with multiple paths"
        )
        if shortfall:
            print(f"  Incomplete coverage: {shortfall}")
        if findings:
            print("Counts by code, with the first example of each")
            _print_findings(findings)
        if stats.contrasts:

            def at(point: Point) -> str:
                plan = trace["trials"][point.trial - 1]["schedule"][: point.step]
                return f"#{point.trial} {format_plan(plan) or 'start'}"

            first = stats.contrasts[0]
            print(
                f"{len(stats.contrasts)} contrasting pairs. First difference in "
                f"{', '.join(first.fields)} for {at(first.left)} vs {at(first.right)}"
            )
    return int(failed)


def _diff(args: argparse.Namespace) -> int:
    new, gone = compare(_load(args.before), _load(args.after))
    if args.json:
        print(
            json.dumps({"new": [asdict(f) for f in new], "absent": [asdict(f) for f in gone]})
        )
    else:
        print(f"{len(new)} new findings, {len(gone)} no longer observed")
        _print_findings(new)
    return int(bool(new))


def main(argv: list[str] | None = None) -> int:
    cli = parser()
    argv = sys.argv[1:] if argv is None else argv
    split = argv.index("--") if "--" in argv else len(argv)
    args = cli.parse_args(argv[:split])
    external = argv[split + 1 :]
    if split < len(argv) and args.action not in ("run", "shrink"):
        cli.error("only run and shrink take an adapter command")
    paths = [p for name in ("trace", "save", "html") if (p := getattr(args, name, None))]
    try:
        if len({p.resolve() for p in paths}) != len(paths) or any(
            p.exists() and q.exists() and os.path.samefile(p, q)
            for i, p in enumerate(paths)
            for q in paths[:i]
        ):
            raise ValueError("use separate paths for the source trace and outputs")
        if args.action == "plan":
            print(json.dumps(_suite(args)))
            return 0
        if args.action == "compare":
            return _diff(args)
        if args.action == "check":
            return _report(_load(args.trace), args)
        if args.action == "demo":
            return _report(demo(_suite(args), clean=args.clean), args)
        run = command(external, args.timeout)
        if args.action == "run":
            return _report(run(_suite(args)), args)
        trace, attempts = shrink(_load(args.trace), run, args.match)
        return _report(trace, args, attempts)
    except (OSError, ValueError) as exc:
        print(f"waitprobe: {exc}", file=sys.stderr)
        return 2
