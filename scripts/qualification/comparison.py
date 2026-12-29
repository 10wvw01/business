"""Validate legacy execution and aggregate both closed-loop runs."""

from observe import *
from collections import Counter, defaultdict

root = D / "4"
old = root / "v21"
new = root / "v22"
points = defaultdict(list)
for f in (old / "bench").glob("*.log"):
    for line in f.open():
        m = re.search(r"point=(T03|T11|T17|T18) ", line)
        if not m:
            continue
        fields = dict(re.findall(r"(\w+)=([^ ]*)", line.strip()))
        k = {"T03": "input", "T11": "session", "T17": "session", "T18": "task"}[m[1]]
        points[m[1], fields[k]].append((f.stem, fields))


def one(label, key):
    (row,) = points[label, key]
    return row


traces = []
groups = defaultdict(list)
for row in csv.DictReader((old / "samples.csv").open()):
    n, t, i = map(int, (row["node"], row["trial"], row["index"]))
    session = f"v21r{t}n{n}-{i}"
    rt, read = one("T11", session)
    src, staged = one("T03", read["input"])
    _, state = one("T18", staged["task"])
    executor = state["executor"]
    assert src == f"node{n}" and one("T17", session)[0] == f"runtime{n}"
    assert state["state"] == "SUCCEEDED" and rt == executor.replace("node", "runtime")
    traces.append(dict(session=session, executor=executor, task=staged["task"], **row))
    if i >= 50:
        groups[n, "v21"].append(float(row["ms"]))
assert len({r["session"] for r in traces}) == len(traces) == 3300
table(old / "validated.csv", traces)
fresh = list(csv.DictReader((new / "samples.csv").open()))
assert len({r["session"] for r in fresh}) == len(fresh) == 3300
for row in fresh:
    if row["warmup"] == "True":
        continue
    n = int(row["source"])
    e = float(row["e2e"])
    groups[n, "v22"].append(e)
    groups[n, "v22_after_ingress"].append(e - float(row["ingress"]))
for v, data, key in (("v21", traces, "node"), ("v22", fresh, "source")):
    print(v, Counter((r[key], r["executor"]) for r in data))
    assert all(
        r["executor"] in ({"node2"} if r[key] == "2" else {"node2", "node3"})
        for r in data
    )
rows = []
for (n, mode), times in sorted(groups.items()):
    assert len(times) == 1500
    rows.append(dict(source=n, version=mode, samples=len(times), **summary(times)))
table(root / "comparison.csv", rows)
