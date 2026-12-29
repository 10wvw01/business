"""Calculate process resource metrics from timestamped system.jsonl observations."""

from observe import *
from collections import defaultdict
import sys

for arg in sys.argv[1:]:
    out = Path(arg)
    samples = defaultdict(list)
    for s in map(json.loads, (out / "system.jsonl").open()):
        if "fds" in s:
            samples[(s["service"], s["pid"])].append(s)
    rows = []
    for (service, pid), series in samples.items():
        if len(series) < 2:
            continue
        x, y = series[0], series[-1]
        seconds = (y["t"] - x["t"]) / 1e9
        row = dict(
            service=service,
            pid=pid,
            n=len(series),
            seconds=seconds,
            cpu_cores=(int(y["usage_usec"]) - int(x["usage_usec"])) / 1e6 / seconds,
            throttled_s=(int(y["throttled_usec"]) - int(x["throttled_usec"])) / 1e6,
        )
        for k in ["rss_kb", "mem", "fds"]:
            v = [r[k] for r in series]
            row[k + "_first"] = v[0]
            row[k + "_last"] = v[-1]
            row[k + "_peak"] = max(v)
        rows.append(row)
    table(out / "resources.csv", rows)
