"""Reply orders for a single wave of independent, one-shot waits."""

from collections import Counter
from collections.abc import Iterator
from itertools import combinations, permutations

DEFAULT_KEYS = ("paper", "ink", "font")
Batch = tuple[str, ...]
Plan = tuple[Batch, ...]


def _edge_cover(keys: Batch) -> Iterator[Plan]:
    """Cross each middle edge once and extend both ends to complete orders.

    At each subset on either side, round-robin over possible extensions.
    The number of arriving paths is at least the number of choices, by
    induction from the middle. See docs/coverage.md for the bound.
    """
    left: Counter[Batch] = Counter()
    right: Counter[Batch] = Counter()

    def extend(pool: Batch, visits: Counter[Batch]) -> Plan:
        order = []
        while pool:
            key = pool[visits[pool] % len(pool)]
            visits[pool] += 1
            order.append((key,))
            pool = tuple(k for k in pool if k != key)
        return tuple(order)

    for past in combinations(keys, (len(keys) - 1) // 2):
        for key in keys:
            if key in past:
                continue
            future = tuple(k for k in keys if k not in past and k != key)
            yield (*reversed(extend(past, left)), (key,), *extend(future, right))


def schedules(
    keys: Batch, *, batches: bool = False, depth: int | None = None, transitions: bool = False
) -> Iterator[Plan]:
    """Enumerate reply orders, ordered partitions or a minimum single-edge cover."""
    if not keys or len(set(keys)) != len(keys):
        raise ValueError("use at least one key, with no repeats")
    if transitions:
        if batches or depth is not None:
            raise ValueError("--transitions requires full single-reply schedules")
        if len(keys) > 9:
            raise ValueError("transition coverage supports at most 9 keys")
        yield from _edge_cover(keys)
        return
    if depth is not None and not 1 <= depth <= len(keys):
        raise ValueError("depth must be between 1 and the number of keys")
    limit = 5 if batches else 6
    if len(keys) > limit:
        raise ValueError(f"exhaustive runs support at most {limit} keys, use --only for more")
    if not batches:
        for order in permutations(keys, depth or len(keys)):
            yield tuple((key,) for key in order)
        return

    def extend(prefix: Plan, remaining: Batch) -> Iterator[Plan]:
        if not remaining or len(prefix) == depth:
            yield prefix
            return
        for size in range(1, len(remaining) + 1):
            for batch in combinations(remaining, size):
                rest = tuple(k for k in remaining if k not in batch)
                yield from extend((*prefix, batch), rest)

    yield from extend((), keys)


def format_plan(plan: Plan) -> str:
    return ",".join("+".join(batch) for batch in plan)


def parse_plan(value: str) -> Plan:
    return tuple(tuple(batch.split("+")) for batch in value.split(","))


def canonical(plan: Plan) -> Plan:
    """Only order between batches is significant."""
    return tuple(tuple(sorted(batch)) for batch in plan)


def project(plan: Plan, keep: Batch) -> Plan:
    return tuple(group for batch in plan if (group := tuple(k for k in batch if k in keep)))
