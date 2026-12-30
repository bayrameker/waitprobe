"""One wire format for trusted local adapters and saved, portable observations."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from itertools import islice
from typing import Any

from .plans import Plan

FORMAT = "waitprobe/1"
MAX_KEYS = 12
MAX_TRIALS = 1000
MAX_BYTES = 16 * 1024 * 1024
KEY = re.compile(r"[a-z][a-z0-9_]{0,31}")
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._+/@:-]{0,99}")
Trace = dict[str, Any]
OPTIONAL = frozenset({"labels", "entered", "primary"})


def _reject_number(value: str) -> None:
    raise ValueError(f"invalid JSON number {value!r}")


def _unique(items: list[tuple[str, Any]]) -> Trace:
    result: Trace = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate JSON member {key!r}")
        result[key] = value
    return result


def decode(data: bytes) -> Trace:
    if len(data) > MAX_BYTES:
        raise ValueError("JSON exceeds 16 MiB")
    try:
        value = json.loads(
            data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject_number
        )
    except RecursionError as exc:
        raise ValueError("JSON is too deeply nested") from exc
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def _object(value: Any, required: set[str], optional: set[str], where: str) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"{where} must be an object")
    if not all(isinstance(key, str) for key in value):
        raise ValueError(f"{where} requires string keys")
    missing, extra = required - value.keys(), value.keys() - required - optional
    if missing or extra:
        raise ValueError(f"{where} missing {sorted(missing)}, unexpected {sorted(extra)}")


def _name(value: Any, where: str, pattern: re.Pattern[str] = NAME) -> None:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"{where} has an invalid identifier {value!r}")


def _keys(value: Any, where: str, *, empty: bool = False) -> None:
    if not isinstance(value, list) or not (0 if empty else 1) <= len(value) <= 128:
        raise ValueError(f"{where} must be a bounded list of identifiers")
    for key in value:
        _name(key, where, KEY)


def _frame(frame: Any, where: str) -> None:
    _object(frame, {"live", "saved", "received", "done"}, {"answers", *OPTIONAL}, where)
    if type(frame["done"]) is not bool or frame["done"] != ("answers" in frame):
        raise ValueError(f"{where} requires boolean done and answers exactly when done")
    for field in ("live", "saved", "entered", "primary"):
        if field in frame:
            _keys(frame[field], f"{where}.{field}", empty=True)
    for field in ("answers", "labels"):
        if field in frame:
            values = frame[field]
            if not isinstance(values, dict) or len(values) > 128:
                raise ValueError(f"{where}.{field} must be a bounded object")
            for key, value in values.items():
                _name(key, f"{where}.{field}", KEY)
                _name(value, f"{where}.{field}.{key}", KEY if field == "labels" else NAME)
    received = frame["received"]
    if not isinstance(received, list) or len(received) > 128:
        raise ValueError(f"{where}.received must be a bounded list")
    for pair in received:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"{where}.received expects pairs of [receiver, reply]")
        _name(pair[0], f"{where}.receiver", KEY)
        _name(pair[1], f"{where}.reply")


def _check_keys(keys: Any) -> None:
    _keys(keys, "keys")
    if len(keys) > MAX_KEYS or len(set(keys)) != len(keys):
        raise ValueError(f"use 1 to {MAX_KEYS} distinct keys")


def _check_schedules(keys: list[str], values: list[Any]) -> None:
    if not 1 <= len(values) <= MAX_TRIALS:
        raise ValueError(f"expected between 1 and {MAX_TRIALS} schedules")
    seen = set()
    for i, schedule in enumerate(values):
        if not isinstance(schedule, list) or not schedule or len(schedule) > len(keys):
            raise ValueError(f"invalid schedule at trial {i + 1}")
        flat = []
        for batch in schedule:
            _keys(batch, "batch")
            flat.extend(batch)
        if len(set(flat)) != len(flat) or set(flat) - set(keys):
            raise ValueError(f"trial {i + 1} must use declared keys at most once")
        signature = tuple(frozenset(batch) for batch in schedule)
        if signature in seen:
            raise ValueError(f"duplicate schedule at trial {i + 1}")
        seen.add(signature)


def request(keys: tuple[str, ...], plans: Iterable[Plan]) -> Trace:
    """Prepare a JSON-compatible suite. A schedule may be a deliberate prefix."""
    _check_keys(list(keys))
    schedules = [[list(batch) for batch in plan] for plan in islice(plans, MAX_TRIALS + 1)]
    _check_schedules(list(keys), schedules)
    return {"format": FORMAT, "keys": list(keys), "schedules": schedules}


def validate(trace: Trace, expected: Trace | None = None) -> None:
    """Reject incomplete evidence before attempting any conformance checks."""
    _object(trace, {"format", "adapter", "version", "keys", "trials"}, set(), "trace")
    if trace["format"] != FORMAT:
        raise ValueError(f"expected {FORMAT}")
    for field in ("adapter", "version"):
        _name(trace[field], field)
    _check_keys(trace["keys"])
    trials = trace["trials"]
    if not isinstance(trials, list) or not 1 <= len(trials) <= MAX_TRIALS:
        raise ValueError("invalid or empty trials")
    optional_fields = None
    for i, trial in enumerate(trials, 1):
        where = f"trial {i}"
        _object(trial, {"schedule", "frames"}, {"blocked"}, where)
        frames = trial["frames"]
        if not isinstance(frames, list) or not 1 <= len(frames) <= len(trace["keys"]) + 1:
            raise ValueError(f"{where} must include the initial frame")
        for j, frame in enumerate(frames):
            _frame(frame, f"{where}, frame {j}")
            if j < len(frames) - 1 and frame["done"]:
                raise ValueError(f"{where} contains a frame after completion")
            fields = frame.keys() & OPTIONAL
            if optional_fields is None:
                optional_fields = fields
            if optional_fields != fields:
                raise ValueError("optional observations must be present throughout or absent")
    plans = [trial["schedule"] for trial in trials]
    _check_schedules(trace["keys"], plans)
    if expected is not None and (
        trace["format"] != expected["format"]
        or trace["keys"] != expected["keys"]
        or plans != expected["schedules"]
    ):
        raise ValueError("adapter changed the requested keys or schedules")
    for trial in trials:
        n = len(trial["frames"]) - 1
        if "blocked" in trial:
            reason = trial["blocked"]
            if reason not in ("missing-handle", "already-done") or n >= len(trial["schedule"]):
                raise ValueError("invalid blocked trial")
            if (reason == "already-done") != trial["frames"][-1]["done"]:
                raise ValueError("blocked reason disagrees with last frame")
        elif n != len(trial["schedule"]):
            raise ValueError("expected one initial frame plus a frame after each batch")


def observations(trace: Trace) -> frozenset[str]:
    """Optional observation channels in a validated trace."""
    return OPTIONAL.intersection(trace["trials"][0]["frames"][0])
