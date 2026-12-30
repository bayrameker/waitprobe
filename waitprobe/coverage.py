"""Measure which replies were exercised and compare equivalent prefixes."""

from __future__ import annotations

from dataclasses import dataclass
from math import comb, factorial
from typing import Any

from .checks import reply
from .plans import Plan, canonical
from .protocol import Trace, validate


@dataclass(frozen=True)
class Point:
    """Trial numbers start at 1. Frame 0 is the initial observation."""

    trial: int
    step: int


@dataclass(frozen=True)
class Contrast:
    """One pair of frames with the same submitted keys but different observations."""

    submitted: tuple[str, ...]
    kind: str
    left: Point
    right: Point
    fields: tuple[str, ...]


@dataclass(frozen=True)
class Coverage:
    schedules: int
    frames: int
    blocked: int
    finished: int
    correct_final: int
    prefixes: int
    submitted_sets: int
    possible_sets: int
    comparable_sets: int
    repeated_prefixes: int
    transitions: int
    possible_transitions: int
    orders: int
    possible_orders: int
    batches: int
    possible_batches: int
    contrasts: tuple[Contrast, ...]

    def meets(self, requirement: str) -> bool:
        """A missing frame never counts as a tested transition or complete order."""
        if requirement == "transitions":
            return self.transitions == self.possible_transitions
        if requirement == "orders":
            return self.orders == self.possible_orders
        if requirement == "batches":
            return self.batches == self.possible_batches
        raise ValueError(f"unknown coverage requirement {requirement!r}")


def _ordered_partitions(n: int) -> int:
    counts = [1]
    for size in range(1, n + 1):
        counts.append(sum(comb(size, k) * counts[size - k] for k in range(1, size + 1)))
    return counts[n]


def _snapshot(frame: Trace, deliveries: list[tuple[str, str]]) -> dict[str, Any]:
    # The final batch alone cannot be compared to two separate batches.
    deliveries.extend((key, value) for key, value in frame["received"])
    return {
        "live": sorted(frame["live"]),
        "saved": sorted(frame["saved"]),
        "received": sorted(deliveries),
        "done": frame["done"],
        "answers": frame.get("answers"),
        **({"labels": frame["labels"]} if "labels" in frame else {}),
    }


def coverage(trace: Trace) -> Coverage:
    """Compare observations without assuming a cause for any difference.

    Keep a representative per prefix. Report a disagreement on a repeated
    prefix separately from disagreements between distinct reply histories.
    """
    validate(trace)
    keys = trace["keys"]
    n = len(keys)
    final = {key: reply(key) for key in keys}
    by_set: dict[tuple[str, ...], dict[Plan, tuple[Point, Trace]]] = {}
    repeated: set[Plan] = set()
    variations: dict[Plan, Contrast] = {}
    edges = set()
    frames = blocked = finished = correct = orders = batches = 0

    for number, trial in enumerate(trace["trials"], 1):
        plan = canonical(trial["schedule"])
        sent: set[str] = set()
        deliveries: list[tuple[str, str]] = []
        blocked += int("blocked" in trial)
        for step, frame in enumerate(trial["frames"]):
            frames += 1
            if step:
                batch = plan[step - 1]
                if len(batch) == 1:
                    edges.add((frozenset(sent), batch[0]))
                sent.update(batch)
            prefix = plan[:step]
            submitted = tuple(sorted(sent))
            group = by_set.setdefault(submitted, {})
            point = Point(number, step)
            state = _snapshot(frame, deliveries)
            if prefix not in group:
                group[prefix] = point, state
            else:
                repeated.add(prefix)
                first, original = group[prefix]
                if original != state and prefix not in variations:
                    fields = tuple(k for k in original if original[k] != state[k])
                    variations[prefix] = Contrast(submitted, "repeat", first, point, fields)

        last = trial["frames"][-1]
        finished += int(last["done"])
        if len(sent) == n:
            batches += 1
            orders += int(len(plan) == n)
            correct += int(last.get("answers") == final)

    comparable = 0
    contrasts = []
    for submitted in sorted(by_set, key=lambda s: (len(s), s)):
        group = by_set[submitted]
        if len(group) < 2:
            continue
        comparable += 1
        # The shortest path makes a useful reference, often a single batch.
        paths = sorted(group, key=lambda p: (len(p), p))
        left, original = group[paths[0]]
        for plan in paths[1:]:
            right, state = group[plan]
            if original != state:
                fields = tuple(k for k in original if original[k] != state[k])
                contrasts.append(Contrast(submitted, "paths", left, right, fields))
                break

    return Coverage(
        schedules=len(trace["trials"]),
        frames=frames,
        blocked=blocked,
        finished=finished,
        correct_final=correct,
        prefixes=sum(map(len, by_set.values())),
        submitted_sets=len(by_set),
        possible_sets=2**n,
        comparable_sets=comparable,
        repeated_prefixes=len(repeated),
        transitions=len(edges),
        possible_transitions=n * 2 ** (n - 1),
        orders=orders,
        possible_orders=factorial(n),
        batches=batches,
        possible_batches=_ordered_partitions(n),
        contrasts=tuple([*contrasts, *variations.values()]),
    )
