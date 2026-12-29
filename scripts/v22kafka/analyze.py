"""Join traces by stable identifiers. All durations are milliseconds."""

import csv
import json
import math
import re
import statistics
from collections import defaultdict
from bench import OUT

points = defaultdict(list)
callbacks = defaultdict(list)
for f in sorted((OUT / "bench").glob("*.log")):
    for line in f.open():
        if " point=" in line:
            d = dict(re.findall(r"(\w+)=([^ ]*)", line.strip()))
            d["container"] = f.stem
            for k in ["task", "input", "key", "session", "output"]:
                if k in d:
                    points[d["point"], d[k].strip('"')].append(d)
        if "callback_complete payload=" in line:
            payload, tail = line.split("payload=")[1].split(" refs=")
            refs, end = tail.split(" at_unix_ns=")
            callbacks[json.loads(payload)["SessionID"]].append(
                (f.stem, json.loads(refs)[0]["object_key"], int(end))
            )


def one(label, key):
    matches = points[label, key]
    if len(matches) != 1:
        raise ValueError((label, key, len(matches)))
    return matches[0]


def at(label, key):
    return int(one(label, key)["unix_ns"])


def join(r):
    session = r["session"]
    source = r["source"]
    inp = one("T11", session)["input"]
    out = one("T13", session)["output"]
    task = one("T03", inp)["task"]
    status = one("T18", task)
    assert status["state"] == "SUCCEEDED"
    executor = status["executor"]
    assert one("T11", session)["container"] == executor.replace("node", "runtime")
    assert callbacks[session] == [(f"runtime{source}", out, r["end"])]
    assert one("T02", inp)["container"] == f"node{source}"
    assert one("T02", out)["container"] == executor
    for key in (inp, out):
        assert one("published", key)["request"] == one("stored", key)["request"]
    times = dict(
        start=r["start"],
        ingress=at("ingress", session),
        input_store=at("stored", inp),
        task_event=at("T02", inp),
        stage=at("T03", inp),
        dispatch=at("T08", task),
        execute=at("T09", task),
        read=at("T11", session),
        output_store=at("stored", out),
        result_event=at("T02", out),
        deliver=at("T16", out),
        callback=r["end"],
    )
    row = dict(
        session=session,
        source=source,
        trial=r["trial"],
        warmup=r["warmup"],
        executor=executor,
        task=task,
        input=inp,
        output=out,
    )
    metrics = {"e2e": (r["end"] - r["start"]) / 1e6}
    prev = times.pop("start")
    for name, t in times.items():
        metrics[name] = (t - prev) / 1e6
        prev = t
    metrics.update(
        producer_ack=(r["ack"] - r["start"]) / 1e6,
        input_publish=(at("published", inp) - at("stored", inp)) / 1e6,
        output_publish=(at("published", out) - at("stored", out)) / 1e6,
    )
    if source == 1:
        assert executor != "node1"
        metrics["handoff_ack"] = (at("T06", task) - at("T05", task)) / 1e6
    assert min(metrics.values()) >= 0
    return row, metrics


def save(name, rows):
    with (OUT / name).open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        w.writeheader()
        w.writerows(rows)


samples = []
groups = defaultdict(list)
for path in sorted(OUT.glob("b*-*-*.jsonl")):
    for line in path.open():
        r = json.loads(line)
        row, metrics = join(r)
        samples.append({**row, **metrics})
        if not row["warmup"]:
            for k, v in metrics.items():
                groups[row["source"], row["trial"], k].append(v)
                groups[row["source"], "all", k].append(v)
save("samples.csv", samples)
summary = []
for (source, trial, stage), v in groups.items():
    v.sort()
    p = lambda q: v[math.ceil(len(v) * q / 100) - 1]
    summary.append(
        dict(
            source=source,
            trial=trial,
            stage=stage,
            N=len(v),
            Mean=round(statistics.mean(v), 6),
            P50=p(50),
            P95=p(95),
            P99=p(99),
            Max=v[-1],
        )
    )
save("summary.csv", summary)
assert len(samples) == 3300 and all(
    len(groups[n, t, "e2e"]) == 500 for n in (1, 2) for t in (1, 2, 3)
)
