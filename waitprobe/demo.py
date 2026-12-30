"""A small, deterministic stand-in for a queue and a lagging snapshot."""

from .checks import reply
from .protocol import FORMAT, Trace


def demo(suite: Trace, *, clean: bool = False) -> Trace:
    trials = []
    for plan in suite["schedules"]:
        pending = list(suite["keys"])
        answers = {}
        frames = []
        rounds: list[list[str]] = [[], *plan]
        for batch in rounds:
            previous = pending.copy()
            deliveries = []
            for key in batch:
                pending.remove(key)
                answers[key] = reply(key)
                deliveries.append([key, answers[key]])
            saved = previous if pending and not clean else pending
            frame = {
                "live": pending.copy(),
                "saved": saved.copy(),
                "received": deliveries,
                "done": not pending,
            }
            if not pending:
                frame["answers"] = answers.copy()
            frames.append(frame)
        trials.append({"schedule": plan, "frames": frames})
    return {
        "format": FORMAT,
        "adapter": "demo",
        "version": "clean" if clean else "lag",
        "keys": suite["keys"],
        "trials": trials,
    }
