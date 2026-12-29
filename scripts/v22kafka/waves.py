"""Synchronized two-producer waves on the regular build."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import re
import time
from faults import send, prefix
from bench import OUT
from lab import compose


def wave(i):
    start = Barrier(2)

    def produce(node):
        start.wait(timeout=10)
        return send(node, f"wave{i}n{node}")

    with ThreadPoolExecutor(max_workers=2) as workers:
        return list(workers.map(produce, [2, 3]))


if __name__ == "__main__":
    keys = []
    for i in range(10):
        keys.extend(wave(i))
        time.sleep(0.5)
    time.sleep(3)
    (OUT / "waves").mkdir(exist_ok=True)
    for service in ["runtime2", "runtime3", "node2", "node3", "pool2", "pool3"]:
        (OUT / "waves" / (service + ".log")).write_text(
            compose("logs", "--no-color", "--since", "1m", service) + "\n"
        )
    intervals = []
    for node in [2, 3]:
        log = (OUT / f"waves/runtime{node}.log").read_text()
        for key in keys:
            times = re.findall(r'point=ingress .*?unix_ns=(\d+) session="' + key + r'"', log)
            if not times:
                continue
            (end,) = re.findall(
                r'callback_complete payload=.*?"SessionID":"' + key + r'".*?at_unix_ns=(\d+)', log
            )
            assert len(times) == 1
            intervals.append((key, int(times[0]), int(end)))
    spans = {key: (s, t) for key, s, t in intervals}
    assert set(spans) == set(keys) and len(intervals) == 20
    overlaps = 0
    for x, y in zip(keys[::2], keys[1::2]):
        a, b = spans[x], spans[y]
        overlaps += int(max(a[0], b[0]) < min(a[1], b[1]))
    print(prefix, "completed", len(spans), "overlapping pairs", overlaps)
    assert overlaps > 0
