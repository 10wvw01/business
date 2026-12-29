"""Keep only benchmark Kafka records, preserving duplicates for verify.py."""

import csv
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
sessions, objects = set(), set()
for row in csv.DictReader((out / "samples.csv").open()):
    sessions.add(row["session"])
    objects.update((row["input"], row["output"]))
with (out / "records.jsonl").open("w") as f:
    for line in sys.stdin:
        msg = json.loads(line)
        if msg["topic"].startswith("business-input"):
            keep = (
                msg["key"] in sessions or msg["value"]["data"]["SessionID"] in sessions
            )
        else:
            keep = any(
                ref["object_key"] in objects for ref in msg["value"]["event"]["objs"]
            )
        if keep:
            f.write(line)
