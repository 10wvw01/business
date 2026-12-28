"""Only the isolated Compose bridge and scheduler service endpoints are observed."""

import json
import os
import subprocess
import time
import lab as L


def begin():
    net = L.run(
        L.docker
        + ["network", "inspect", L.cfg["PROJECT"] + "_cluster", "--format", "{{.Id}}"]
    )
    state = L.inspect()
    hosts = " or ".join("host " + state["node" + i]["ip"] for i in "123")
    args = [
        "timeout",
        "4",
        "tcpdump",
        "-nn",
        "-U",
        "-s",
        "0",
        "-i",
        "br-" + net[:12],
        "-w",
        "-",
        f"tcp port {L.cfg['ACTOR_PORT']} and ({hosts})",
    ]
    proc = subprocess.Popen(
        ([] if os.geteuid() == 0 else ["sudo", "-n"]) + args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    time.sleep(0.35)
    return proc


def validate(proc, folder, task, msg, path, attempts):
    data, info = proc.communicate(timeout=8)
    L.save(folder / "tcpdump.log", info.decode())
    L.require(
        proc.returncode == 124 and "0 packets dropped by kernel" in info.decode(),
        "capture failed",
    )
    decoded = subprocess.check_output([L.WORK / "wire"], input=data).decode()
    L.save(folder / "actor.jsonl", decoded.strip())
    records = [json.loads(line) for line in decoded.splitlines()]

    def exchange(name, reply, src, dst, **kv):
        for row in records:
            if (
                row["kind"] == name
                and row["from"]["node_id"] == src
                and row["to"] == dst
                and all(row["body"].get(k) == v for k, v in kv.items())
            ):
                for ack in records:
                    if (
                        ack["kind"] == reply
                        and ack["request"] == row["request"]
                        and ack["from"]["node_id"] == dst
                        and ack["to"] == src
                        and ack["epoch"] == row["from"]["epoch"]
                        and ack["from"]["epoch"] == row["epoch"]
                    ):
                        return ack["body"]
        raise AssertionError(f"missing complete {name}/{reply} pair {src}->{dst}")

    for src, dst, attempt in zip(path, path[1:], attempts):
        ack = exchange(
            "Task.Handoff", "HandoffAck", src, dst, task_id=task, attempt_id=attempt
        )
        L.require(
            ack["state"] == "TAKEN"
            and ack["attempt_id"] == attempt
            and ack["task_id"] == task,
            "TAKEN",
        )
    for rev, name, state in [
        (1, "Task.Accepted", "ACCEPTED"),
        (2, "Task.Completed", "SUCCEEDED"),
    ]:
        ack = exchange(
            name,
            "StatusAck",
            path[-1],
            path[0],
            task_id=task,
            attempt_id=attempts[-1],
            state=state,
            revision=rev,
        )
        L.require(ack["task_id"] == task and ack["revision"] == rev, "StatusAck")
    ack = exchange("Task.Callback", "MessageAck", path[-1], path[0], message_id=msg)
    L.require(ack["message_id"] == msg, "MessageAck")
