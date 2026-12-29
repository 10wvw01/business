from observe import *
import sys, queue
import bench

legacy = sys.argv[1] == "v21"
out = D / "4" / sys.argv[1]
out.mkdir(exist_ok=True, parents=True)
if legacy:
    cfg = json.loads(lab.COMPOSE.read_text())
    for s in apps:
        v = cfg["services"][s]
        v["image"] = "yunhe-legacy:qualification"
        v["environment"] = {k: t for k, t in v["environment"].items() if not k.startswith("KAFKA_")}
        if s.startswith("pool"):
            config = json.loads((lab.WORK / (s + ".json")).read_text())
            config["event_ack_timeout_ms"] = 500
            legacy_pool = out / (s + ".json")
            legacy_pool.write_text(json.dumps(config, indent=2))
            v["volumes"][2] = str(legacy_pool) + ":/etc/pool.json:ro"
        if s.startswith("runtime"):
            v["volumes"][1] = str(W / "legacy/business/build/so") + ":/opt/pheromone/so:ro"
    for s in ["kafka", "init-volume"]:
        del cfg["services"][s]
    lab.COMPOSE = lab.WORK / "legacy.json"
    lab.COMPOSE.touch(mode=0o600)
    lab.COMPOSE.write_text(json.dumps(cfg, indent=2))
else:
    bench.OUT = out
print(compose("up", "-d", "--force-recreate", "--wait", "--wait-timeout", "150", *apps))
time.sleep(35)
write_config(out)


def old(n, t):
    key = f"v21r{t}n{n}"
    svc = f"runtime{n}"
    q = queue.Queue()

    def got(s, line):
        if "end_round=" + key in line:
            q.put(line)

    stream = follow(out / "live", [svc], got)
    try:
        print(
            compose(
                "exec",
                "-T",
                svc,
                "/bin/busybox",
                "sh",
                "-c",
                f"echo {key} 550 > /tmp/start && /bin/busybox mv /tmp/start /tmp/run",
            )
        )
        print(q.get(timeout=160))
    finally:
        finish(stream)


(out / "live").mkdir(exist_ok=True)
for t in range(1, 4):
    for n in (1, 2):
        stats(out, apps + ["minio"] + ([] if legacy else ["kafka"]))
        print("start", time.time_ns(), t, n)
        if legacy:
            old(n, t)
        else:
            bench.measure(n, t)
        print("end", time.time_ns(), t, n)
        stats(out, apps + ["minio"] + ([] if legacy else ["kafka"]))
        time.sleep(3)
snap(out / "bench", apps)
if legacy:
    rows = []
    summaries = []
    for n in (1, 2):
        text = (out / "bench" / f"runtime{n}.log").read_text()
        for t in range(1, 4):
            times = []
            for ns, i in re.findall(
                r"metric=e2e ns=(\d+) session=v21r" + str(t) + "n" + str(n) + r"-(\d+) ", text
            ):
                rows.append(dict(node=n, trial=t, index=i, ms=int(ns) / 1e6))
                if int(i) >= 50:
                    times.append(int(ns) / 1e6)
            summaries.append(dict(node=n, trial=t, n=len(times), **summary(times)))
    table(out / "samples.csv", rows)
    table(out / "summary.csv", summaries)
    assert len(rows) == 3300 and all(r["n"] == 500 for r in summaries)
