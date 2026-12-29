"""24-hour low-rate endurance run. Checkpoints are elapsed wall time, not projections."""

from observe import *
import sys, shutil

out = D / "2" / "endurance"
out.mkdir(parents=True, exist_ok=True)


def measure():
    override = out / "runtime-metrics.json"
    override.write_text(
        json.dumps(
            dict(
                services={
                    s: {"environment": {"GODEBUG": "gctrace=1,schedtrace=300000,scheddetail=1"}}
                    for s in apps
                }
            )
        )
    )
    print(compose("-f", override, "up", "-d", "--wait", "--wait-timeout", "150", *apps))
    time.sleep(40)
    streams = follow(out, apps, lambda *_: None)
    p = producer(out)
    start = time.monotonic()
    print("START", time.time_ns())
    stats(out)
    lag(out)
    try:
        for i in range(17280):
            time.sleep(max(0, start + 5 * i - time.monotonic()))
            if p.poll() != None:
                raise RuntimeError("producer exited")
            send(p, "steady-%05d" % i, 1 + i % 3, 1024)
            if i % 12 == 11:
                try:
                    stats(out)
                    if i % 60 == 59:
                        lag(out)
                except Exception as e:
                    print(time.time_ns(), "monitor", e)
                print(
                    time.time_ns(),
                    "count",
                    i + 1,
                    "elapsed",
                    time.monotonic() - start,
                    "free",
                    shutil.disk_usage(out).free,
                    "readers",
                    sum(t.is_alive() for _, t in streams),
                )
            if i + 1 in (720, 5760, 17280):
                time.sleep(max(0, start + 5 * (i + 1) - time.monotonic()))
                (out / f"{(i+1)//720}h.log").write_text(
                    str(time.time_ns())
                    + " elapsed="
                    + str(time.monotonic() - start)
                    + "\n"
                    + compose("ps", "-a")
                )
    finally:
        close(p)
        finish(streams)
    print("END", time.time_ns(), time.monotonic() - start)
    stats(out)
    lag(out)


def report():
    seen = {}
    metrics = []
    for s in apps:
        goroutines = 0
        gc = 0
        when = None
        for line in (out / (s + ".log")).open():
            if "callback_complete payload=" in line:
                m = re.search(r'"SessionID":"(steady-\d+)".*at_unix_ns=(\d+)', line)
                if m:
                    seen.setdefault(m[1], []).append((s, int(m[2])))
            if line.startswith("gc "):
                gc += 1
            if line.startswith("SCHED "):
                if when:
                    metrics.append(dict(service=s, ms=when, goroutines=goroutines, gc=gc))
                when = line.split()[1]
                goroutines = 0
            elif re.match("  G[0-9]+:", line) and "status=6(" not in line:
                goroutines += 1
        if when:
            metrics.append(dict(service=s, ms=when, goroutines=goroutines, gc=gc))
    table(out / "go.csv", metrics)
    rows = []
    for line in (out / "producer.log").open():
        key, n, size, wire, t, ack, err = line.strip().split(maxsplit=6)
        cb = seen.get(key, [])
        rows.append(
            dict(
                key=key,
                node=n,
                t=t,
                ack=ack,
                error=err,
                callbacks=len(cb),
                correct_source=len(cb) == 1 and cb[0][0] == "runtime" + n,
                ms=(cb[0][1] - int(t)) / 1e6 if cb else None,
            )
        )
    table(out / "samples.csv", rows)
    totals = []
    for h in [1, 8, 24]:
        subset = rows[: h * 720]
        if len(subset) != h * 720:
            continue
        totals.append(
            dict(
                hour=h,
                n=len(subset),
                acks=sum(r["error"] == "<nil>" for r in subset),
                unique=sum(r["correct_source"] for r in subset),
                **summary([r["ms"] for r in subset if r["ms"] != None]),
            )
        )
    table(out / "summary.csv", totals)
    print(totals)


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        report()
    else:
        print("SKIPPED: endurance exceeds 300 s")
