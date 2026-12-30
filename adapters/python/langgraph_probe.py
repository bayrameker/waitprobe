"""Observe graph or functional interrupts, optionally restarting at every boundary."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path
from typing import TypedDict


def make_workflow(api, keys, saver, received):
    from langgraph.types import interrupt

    def ask(key):
        value = interrupt({"key": key})
        received.append([key, value])
        return value

    if api == "tasks":
        from langgraph.func import entrypoint, task

        worker = task(ask)

        @entrypoint(checkpointer=saver)
        def workflow(data):
            futures = {key: worker(key) for key in keys}
            return {key: job.result() for key, job in futures.items()}

        return workflow

    from langgraph.graph import END, START, StateGraph

    state = TypedDict("Poster", {key: str for key in keys}, total=False)
    graph = StateGraph(state)
    for key in keys:

        def node(_state, key=key):
            return {key: ask(key)}

        name = "ask_" + key
        graph.add_node(name, node).add_edge(START, name).add_edge(name, END)
    return graph.compile(checkpointer=saver)


def step(workflow, resume, received):
    from langgraph.types import Command

    config = {"configurable": {"thread_id": "poster"}}
    result = workflow.invoke(Command(resume=resume) if resume else {}, config)
    snapshot = workflow.get_state(config)
    live = result.get("__interrupt__", ())
    frame = {
        "live": sorted(item.value["key"] for item in live),
        "saved": sorted(item.value["key"] for item in snapshot.interrupts),
        "received": sorted(received),
        "done": not live and not snapshot.next,
    }
    received.clear()
    if frame["done"]:
        frame["answers"] = {k: v for k, v in result.items() if k != "__interrupt__"}
    return frame, {item.value["key"]: item.id for item in live}


def worker(request):
    from langgraph.checkpoint.sqlite import SqliteSaver

    with SqliteSaver.from_conn_string(request["path"]) as saver:
        received = []
        workflow = make_workflow(request["api"], request["keys"], saver, received)
        return step(workflow, request["resume"], received)


def trial(api, keys, schedule, path):
    if path is None:
        from langgraph.checkpoint.memory import InMemorySaver

        received = []
        workflow = make_workflow(api, keys, InMemorySaver(), received)
    handles = {}
    frames = []
    observed = {"schedule": schedule, "frames": frames}
    for batch in [[], *schedule]:
        if frames and frames[-1]["done"]:
            return {**observed, "blocked": "already-done"}
        if not handles.keys() >= set(batch):
            return {**observed, "blocked": "missing-handle"}
        resume = {handles[k]: "reply-" + k for k in batch}
        if path is None:
            frame, new_ids = step(workflow, resume, received)
        else:
            # Only the checkpoint file survives. The caller retains its reply handles.
            data = {"api": api, "keys": keys, "path": str(path), "resume": resume}
            output = subprocess.check_output(
                [sys.executable, __file__, "--worker"], input=json.dumps(data).encode()
            )
            frame, new_ids = json.loads(output)
        frames.append(frame)
        handles.update(new_ids)
    return observed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", action="store_true", help="use the functional API")
    parser.add_argument(
        "--restart", action="store_true", help="use a fresh process with SQLite"
    )
    args = parser.parse_args()
    suite = json.load(sys.stdin)
    if suite["format"] != "waitprobe/1":
        parser.error("expected waitprobe/1")
    api = "tasks" if args.tasks else "graph"
    mode = "sqlite-restart" if args.restart else "memory"
    release = version("langgraph")
    if args.restart:
        release += "+sqlite." + version("langgraph-checkpoint-sqlite")
    trials = []
    with tempfile.TemporaryDirectory() as tmp:
        for index, schedule in enumerate(suite["schedules"]):
            path = Path(tmp) / f"{index}.sqlite" if args.restart else None
            trials.append(trial(api, suite["keys"], schedule, path))
    return {
        "format": suite["format"],
        "adapter": f"langgraph-py/{api}/{mode}",
        "version": release,
        "keys": suite["keys"],
        "trials": trials,
    }


if __name__ == "__main__":
    result = worker(json.load(sys.stdin)) if sys.argv[1:] == ["--worker"] else main()
    json.dump(result, sys.stdout)
