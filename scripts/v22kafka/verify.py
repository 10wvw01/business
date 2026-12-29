"""Compare all traced sessions with Kafka and independently read one pair per run."""

import csv
import json
import os
from collections import Counter
from bench import OUT
from lab import WORK, run

inputs = Counter()
events = Counter()
for line in (OUT / "records.jsonl").open():
    msg = json.loads(line)
    v = msg["value"]
    if msg["topic"].startswith("business-input"):
        assert msg["key"] == v["data"]["SessionID"]
        inputs[msg["topic"], msg["key"]] += 1
    else:
        assert msg["key"] == v["request_id"]
        assert v["version"] == "1"
        event = v["event"]
        events[msg["topic"], event["category"], event["objs"][0]["object_key"]] += 1
keys = json.loads((WORK / "minio-credentials.json").read_text())
env = dict(
    os.environ,
    TEST_MINIO="127.0.0.1:19000",
    BUCKET="yunhe-v22",
    MINIO_ACCESS_KEY=keys["MINIO_ROOT_USER"],
    MINIO_SECRET_KEY=keys["MINIO_ROOT_PASSWORD"],
)
count = 0
for row in csv.DictReader((OUT / "samples.csv").open()):
    src = "node" + row["source"]
    assert inputs["business-input-" + src, row["session"]] == 1
    assert events["pool-events-" + src, "task", row["input"]] == 1
    assert events["pool-events-" + row["executor"], "actor", row["output"]] == 1
    if row["session"].endswith("-050"):
        print(run([WORK / "objects", row["session"], row["input"], row["output"]], env=env))
    count += 1
assert count == 3300
print("matched sessions", count, "input and result events", 2 * count)
