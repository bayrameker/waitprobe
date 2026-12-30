"""Local command execution and failure-preserving reduction."""

from __future__ import annotations

import json
import math
import os
import signal
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from itertools import combinations

from .checks import check
from .plans import project
from .protocol import MAX_BYTES, Trace, decode, observations, request, validate

Adapter = Callable[[Trace], Trace]


def command(argv: Sequence[str], timeout: float) -> Adapter:
    if not argv:
        raise ValueError("supply an adapter command after --")
    if not math.isfinite(timeout) or not 0 < timeout <= 86400:
        raise ValueError("timeout must be positive and at most 86400 seconds")

    def run(suite: Trace) -> Trace:
        with (
            tempfile.TemporaryFile() as output,
            subprocess.Popen(
                argv, stdin=subprocess.PIPE, stdout=output, start_new_session=os.name == "posix"
            ) as proc,
        ):
            try:
                proc.communicate(json.dumps(suite).encode(), timeout=timeout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
                try:
                    if os.name == "posix":
                        os.killpg(proc.pid, signal.SIGKILL)
                    else:
                        proc.kill()
                except ProcessLookupError:
                    pass
                if isinstance(exc, KeyboardInterrupt):
                    raise
                raise ValueError(f"adapter exceeded {timeout:g}s") from exc
            if proc.returncode:
                raise ValueError(f"adapter exited with status {proc.returncode}")
            output.seek(0)
            trace = decode(output.read(MAX_BYTES + 1))
        validate(trace, suite)
        return trace

    return run


def shrink(trace: Trace, run: Adapter, code: str | None = None) -> tuple[Trace, int]:
    """Replay one failing plan, then try projections in increasing key count."""
    target = next((f for f in check(trace) if code is None or f.code == code), None)
    if target is None:
        raise ValueError("no matching finding to shrink")
    keys = tuple(trace["keys"])
    if len(keys) > 8:
        raise ValueError("shrink supports at most 8 keys")
    attempts = 0

    def reproduce(keep: tuple[str, ...]) -> Trace | None:
        nonlocal attempts
        plan = project(target.plan, keep)
        if not plan:
            return None
        if target.step and set(target.plan[target.step - 1]).isdisjoint(keep):
            return None
        projected_step = len(project(target.plan[: target.step], keep))
        suite = request(keep, [plan])
        attempts += 1
        candidate = run(suite)
        validate(candidate, suite)
        if any(trace[k] != candidate[k] for k in ("adapter", "version")):
            raise ValueError("replay changed the adapter or version")
        if observations(trace) != observations(candidate):
            raise ValueError("replay changed observation fields")
        if any(
            f.step == projected_step and f.signature == target.signature
            for f in check(candidate)
        ):
            return candidate
        return None

    original = reproduce(keys)
    if original is None:
        raise ValueError("could not reproduce the selected finding in isolation")
    for size in range(1, len(keys)):
        for keep in combinations(keys, size):
            if target.key in keys and target.key not in keep:
                continue
            smaller = reproduce(keep)
            if smaller is not None:
                return smaller, attempts
    return original, attempts
