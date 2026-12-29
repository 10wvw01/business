"""Link fault-test inputs to task terminal states and callbacks."""

import csv
import re
from bench import OUT


def tasks(path):
    scheduler = "\n".join(f.read_text() for f in path.glob("node*.log"))
    runtimes = "\n".join(f.read_text() for f in path.glob("runtime*.log"))
    for key, obj in re.findall(
        r'kafka ingress stored key="(fault-[^"]+)" .*?ref=yunhe-v22/(\S+)', runtimes
    ):
        (task,) = re.findall(r" point=T03 .*?task=(\S+) input=" + re.escape(obj) + r" ", scheduler)
        ((state, code, executor),) = re.findall(
            r" point=T18 .*?task=" + task + r" state=(\S+) code=(\S*) executor=(\S+)", scheduler
        )
        callbacks = len(
            re.findall(r'callback_complete payload=.*?"SessionID":"' + key + '"', runtimes)
        )
        yield key, task, state, code, executor, callbacks


with (OUT / "scenarios.csv").open("w") as f:
    w = csv.writer(f)
    w.writerow(["session", "task", "state", "code", "executor", "callbacks"])
    cases = {}
    for directory in ("baseline", "pressure", "recovery", "automatic"):
        for row in tasks(OUT / directory):
            key, task, state, code, executor, callbacks = row
            if key in cases:
                assert cases[key] == row
                continue
            cases[key] = row
            w.writerow(row)
            if state == "SUCCEEDED":
                assert callbacks == 1
            else:
                assert state == "FAILED" and code == "NO_RESOURCE" and callbacks == 0
    assert sum("-burst" in k for k in cases) == 24
    for name in ("full", "starved"):
        (match,) = [r for k, r in cases.items() if "-" + name in k]
        assert match[2] == "FAILED"
    for name in ("survivor", "released", "recovered1", "recovered2", "recovered3"):
        (match,) = [r for k, r in cases.items() if "-" + name in k]
        assert match[2] == "SUCCEEDED"
    assert "queue_barrier=full" in (OUT / "pressure/runtime2.log").read_text()
    assert "slots=0" in (OUT / "pressure/node2.log").read_text()
