"""Example adapter for a local SQLite inbox, with two optional faults."""

import argparse
import json
import sqlite3
import sys
from contextlib import closing


def observe(db, keys, schedule, fault):
    db.execute("CREATE TABLE inbox (question TEXT PRIMARY KEY, answer TEXT)")
    db.executemany("INSERT INTO inbox VALUES (?, NULL)", [(k,) for k in keys])

    def read_pending():
        rows = db.execute("SELECT question FROM inbox WHERE answer IS NULL ORDER BY question")
        return [key for (key,) in rows]

    live = list(keys)
    frames = []
    for batch in [[], *schedule]:
        before = read_pending()
        received = []
        with db:
            for index, key in enumerate(batch):
                if fault == "drop" and not index and len(batch) < len(live):
                    continue
                value = "reply-" + key
                db.execute("UPDATE inbox SET answer = ? WHERE question = ?", (value, key))
                received.append([key, value])
            for key, _ in received:
                live.remove(key)
        frame = {
            "live": live.copy(),
            "saved": before if fault == "stale" and live else read_pending(),
            "received": received,
            "done": not live,
        }
        if not live:
            frame["answers"] = dict(db.execute("SELECT question, answer FROM inbox"))
        frames.append(frame)
    return {"schedule": schedule, "frames": frames}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fault", choices=("stale", "drop"))
    args = parser.parse_args()
    suite = json.load(sys.stdin)
    if suite["format"] != "waitprobe/1":
        parser.error("expected waitprobe/1")
    trials = []
    for plan in suite["schedules"]:
        with closing(sqlite3.connect(":memory:")) as db:
            trials.append(observe(db, suite["keys"], plan, args.fault))
    json.dump(
        {
            "format": suite["format"],
            "adapter": "sqlite-inbox",
            "version": args.fault or "clean",
            "keys": suite["keys"],
            "trials": trials,
        },
        sys.stdout,
    )


if __name__ == "__main__":
    main()
