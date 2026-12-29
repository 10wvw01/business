from observe import *
from faults import action, send, success, prefix

out = D / "1" / "ordinary"
out.mkdir(exist_ok=True)
start = int(time.time())
try:
    send(1, "burst", 24)
    time.sleep(5)
    action("stop", "runtime3", "node3", "pool3")
    time.sleep(11)
    success(1, "survivor")
    action("stop", "runtime2", "node2", "pool2")
    time.sleep(11)
    send(1, "starved")
    time.sleep(3)
    snap(out, apps, start)
finally:
    action("up", "-d", "--wait", "runtime1", "runtime2", "runtime3")
    time.sleep(14)
    success(1, "healthy")
from scenarios import tasks

rows = list(tasks(out))
table(
    out / "summary.csv",
    [dict(key=k, task=t, state=s, code=c, executor=e, callbacks=n) for k, t, s, c, e, n in rows],
)
assert len(rows) == 26 and all(
    (s == "SUCCEEDED" and n == 1) or (s == "FAILED" and c == "NO_RESOURCE" and n == 0)
    for k, t, s, c, e, n in rows
)
assert any("starved" in k and c == "NO_RESOURCE" for k, t, s, c, e, n in rows)
print("ordinary regression complete")
