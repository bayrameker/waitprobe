"""The oracle uses only the declared questions and the replies we sent."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace

from .plans import Plan, canonical, format_plan
from .protocol import Trace, observations, validate


@dataclass(frozen=True)
class Finding:
    plan: Plan
    step: int
    code: str
    key: str
    expected: str
    observed: str

    @property
    def signature(self) -> tuple[str, str, str, str]:
        return self.code, self.key, self.expected, self.observed

    def __str__(self) -> str:
        target = f" {self.key}" if self.key else ""
        return (
            f"{format_plan(self.plan)} [{self.step}] {self.code}{target} "
            f"(expected {self.expected}, saw {self.observed})"
        )


def reply(key: str) -> str:
    return f"reply-{key}"


def _trial(keys: list[str], trial: Trace) -> list[Finding]:
    plan = tuple(tuple(batch) for batch in trial["schedule"])
    problems = []
    pending = set(keys)
    for step, frame in enumerate(trial["frames"]):
        batch = set(plan[step - 1]) if step else set()
        pending -= batch

        def add(
            code: str, key: str, expected: object, observed: object, at: int = step
        ) -> None:
            problems.append(Finding(plan, at, code, key, str(expected), str(observed)))

        for field in ("live", "saved", "labels"):
            if field not in frame:
                continue
            values = frame[field]
            occurrences = Counter(values.keys() if field == "labels" else values)
            for key in sorted(pending - occurrences.keys()):
                add(f"{field}.missing", key, "pending", "absent")
            for key, count in sorted(occurrences.items()):
                if key not in pending:
                    suffix = "stale" if key in keys else "unknown"
                    add(f"{field}.{suffix}", key, "absent", "pending")
                if count > 1:
                    add(f"{field}.duplicate", key, 1, count)
                if field == "labels" and values[key] != key:
                    add("labels.wrong", key, key, values[key])

        if "primary" in frame and frame["primary"] != frame["live"][:1]:
            expected = frame["live"][:1]
            add("primary.mismatch", expected[0] if expected else "", expected, frame["primary"])

        deliveries = Counter(key for key, _ in frame["received"])
        for key in sorted(batch - deliveries.keys()):
            add("delivery.missing", key, reply(key), "absent")
        for key, count in sorted(deliveries.items()):
            if key not in batch:
                replay = key in keys and key not in pending
                add("delivery.repeated" if replay else "delivery.unexpected", key, 0, count)
            elif count > 1:
                add("delivery.duplicate", key, 1, count)
        for key, value in sorted(frame["received"]):
            if value != reply(key):
                add("delivery.wrong", key, reply(key), value)

        if frame["done"]:
            if pending:
                add("run.early", "", "waiting", "done")
            answers = frame["answers"]
            for key in sorted(set(keys) - answers.keys()):
                add("answers.missing", key, reply(key), "absent")
            for key, value in sorted(answers.items()):
                if key not in keys:
                    add("answers.unknown", key, "absent", value)
                elif value != reply(key):
                    add("answers.wrong", key, reply(key), value)
        elif not pending:
            add("run.unfinished", "", "done", "waiting")

    if "blocked" in trial:
        tick = len(trial["frames"])
        problems.append(Finding(plan, tick, "run.blocked", "", "runnable", trial["blocked"]))
    return problems


def check(trace: Trace) -> list[Finding]:
    """Return all contract violations. Invalid evidence raises ValueError."""
    validate(trace)
    return [item for trial in trace["trials"] for item in _trial(trace["keys"], trial)]


def compare(before: Trace, after: Trace) -> tuple[list[Finding], list[Finding]]:
    """Compare equivalent suites, retaining multiplicity and frame positions."""
    old, new = check(before), check(after)
    for field in ("adapter", "keys"):
        if before[field] != after[field]:
            raise ValueError(f"cannot compare different {field}")

    def scope(trace: Trace) -> tuple[set[Plan], frozenset[str]]:
        plans = {canonical(t["schedule"]) for t in trace["trials"]}
        return plans, observations(trace)

    if scope(before) != scope(after):
        raise ValueError("use identical schedules and observation fields for comparison")

    def counts(items: list[Finding]) -> Counter[Finding]:
        return Counter(replace(f, plan=canonical(f.plan)) for f in items)

    left, right = counts(old), counts(new)
    return list((right - left).elements()), list((left - right).elements())
