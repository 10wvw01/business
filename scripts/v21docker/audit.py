"""Recheck captured resource totals, identities and resolution from a saved run."""

import json
import sys
from pathlib import Path


def check(value, label):
    if not value:
        raise ValueError(label)


def read(file):
    return json.loads(file.read_text())


def audit(root):
    for label in ("T06", "T07"):
        folder = root / label
        samples = read(folder / "resources.json")
        epochs = read(folder / "discovery.json")["epochs"]
        task = read(folder / "task.json")
        records = [
            json.loads(x) for x in (folder / "actor.jsonl").read_text().splitlines()
        ]
        seen = set()
        for row in records:
            src, dst = row["from"]["node_id"], row["to"]
            check(
                row["from"]["epoch"] == epochs[src] and row["epoch"] == epochs[dst],
                "epoch",
            )
            body = row["body"]
            if row["kind"] == "Resource.Report":
                check(body["node"] == row["from"], "report origin")
                check(
                    body["total"]
                    == {
                        "cpu_m": samples[src]["cpu_m"],
                        "memory_bytes": samples[src]["memory"],
                    },
                    "total",
                )
                seen.add((src, dst))
            if row["kind"] == "MessageAck":
                check(
                    body["code"] == "OK" and body["message_id"] == task["message"],
                    "message",
                )
        check(len(seen) == 6, "missing directed resource reports")
        print(
            label,
            "resource totals match cgroups on all six links, correct epochs and MessageAck OK",
        )
        if label == "T07":
            replies = [x for x in records if x["kind"] == "ResolveReply"]
            check(replies, "missing ResolveReply")
            for reply in replies:
                b = reply["body"]
                check(
                    any(
                        x["kind"] == "Task.Resolve"
                        and x["request"] == reply["request"]
                        and x["body"]["task_id"] == task["task"]
                        for x in records
                    ),
                    "resolve correlation",
                )
                check(
                    b["ack"]["task_id"] == task["task"]
                    and b["ack"]["attempt_id"] == task["attempts"][0],
                    "first attempt",
                )
                check(
                    b["next"] == {"node_id": "node3", "epoch": epochs["node3"]}
                    and b["next_attempt_id"] == task["attempts"][1],
                    "second attempt",
                )
            print(label, "ResolveReply matches both attempts", *task["attempts"])
    for name in ("single", "double", "T05", "T06", "T07", "T09", "T10"):
        task = read(root / name / "task.json")
        print(
            name,
            task["state"],
            ">".join(task["path"]),
            task["task"],
            task["e2e_ns"],
            "ns",
        )


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
