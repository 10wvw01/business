"""Run on the isolated acceptance cluster, before bench.py."""

from lab import compose, WORK, run, until
from bench import snapshot, OUT
import json
import secrets
import time

prefix = "fault-" + secrets.token_hex(3)


def action(*args):
    print(time.time_ns(), args, flush=True)
    print(compose(*args), flush=True)


def send(node, case, n=1):
    keys = [prefix + "-" + case + str(i) for i in range(n)]
    result = run([WORK / "send"], input=f"business-input-node{node} " + " ".join(keys) + "\n")
    print(keys, result, flush=True)
    if case == "offline" and "<nil>" in result:
        raise RuntimeError("unexpected broker ack")
    if case != "offline" and "<nil>" not in result:
        raise RuntimeError(result)
    return keys[0]


def waitlog(service, *parts):
    def match():
        for line in compose("logs", "--no-color", service).splitlines():
            if all(p in line for p in parts):
                return line

    print(until(match, 45), flush=True)


def success(i, case):
    waitlog("runtime" + str(i), "callback_complete", send(i, case))


if __name__ == "__main__":
    send(1, "burst", 24)
    time.sleep(6)
    snapshot("baseline")
    try:
        action("stop", "runtime3", "node3", "pool3")
        time.sleep(11)
        action("ps", "-a")
        success(1, "survivor")
        action("stop", "runtime2", "node2", "pool2")
        time.sleep(11)
        action("ps", "-a")
        send(1, "starved")
        time.sleep(3)
        override = OUT / "queue.json"
        override.write_text(
            json.dumps(
                {
                    "services": {
                        "runtime2": {
                            "environment": {"QUEUE_BARRIER": "1", "TASK_QUEUE_CAPACITY": "1"}
                        }
                    }
                }
            )
        )
        action("-f", str(override), "up", "-d", "--wait", "runtime2")
        waitlog("runtime2", "queue_barrier=full")
        time.sleep(5)
        send(2, "full")
        time.sleep(3)
        action("exec", "-T", "runtime2", "/bin/busybox", "touch", "/tmp/release")
        waitlog("runtime2", "queue_barrier=released")
        time.sleep(1)
        success(2, "released")
        snapshot("pressure")
    finally:
        action("up", "-d", "--wait", "runtime1", "runtime2", "runtime3")
    time.sleep(8)
    try:
        action("stop", "kafka")
        action("ps", "-a")
        send(1, "offline")
    finally:
        action("start", "kafka")
    time.sleep(12)
    success(1, "recover")
    snapshot("recovery")
