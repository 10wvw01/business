from observe import *
import queue

out = D / "2" / "capacity"
out.mkdir(parents=True, exist_ok=True)
records = {}
q = queue.Queue()


def process(s, line):
    if (
        "point=T03 " in line
        or " point=T18 " in line
        or "callback_complete payload=" in line
        or "kafka ingress stored key=" in line
    ):
        q.put(line)


def drain():
    while not q.empty():
        line = q.get()
        if "point=T03 " in line:
            m = re.search(r"task=(\S+) input=(\S+)", line)
            objtask[m[2]] = m[1]
        if "kafka ingress stored key=" in line:
            m = re.search(r'key="([^"]+)".*ref=yunhe-v22/(\S+)', line)
            keys[m[1]] = m[2]
        if " point=T18 " in line:
            m = re.search(r"unix_ns=(\d+) task=(\S+) state=(\S+) code=(\S*) executor=(\S+)", line)
            terminal[m[2]] = (int(m[1]), m[3], m[4], m[5])
        if "callback_complete payload=" in line:
            m = re.search(r'"SessionID":"([^"]+)".*at_unix_ns=(\d+)', line)
            done[m[1]] = int(m[2])


def control(cpu, mem):
    for i in [2, 3]:
        print(
            docker(
                "update",
                "--cpus",
                cpu,
                "--memory",
                mem,
                "--memory-swap",
                mem,
                name("runtime" + str(i)),
            )
        )
    time.sleep(3)


def run(label, n, size=9, rate=0, parallel=0, node=1):
    print(time.time_ns(), label, n)
    keys0 = [f"cap-{label}-{i}" for i in range(n)]
    p = producer(out)
    t0 = time.monotonic()
    tstat = t0
    pending = set()

    def finished(k):
        if k in done:
            return True
        status = terminal.get(objtask.get(keys.get(k)))
        return bool(status and status[1] == "FAILED")

    for i, key in enumerate(keys0):
        if parallel:
            while len(pending) >= parallel:
                drain()
                pending = {k for k in pending if not finished(k)}
                if time.monotonic() - t0 > 120:
                    raise TimeoutError(label)
                time.sleep(0.001)
        elif rate:
            time.sleep(max(0, t0 + i / rate - time.monotonic()))
        send(p, key, node, size)
        pending.add(key)
    close(p)
    rows = {}
    for line in (out / "producer.log").read_text().splitlines():
        if not line.startswith("cap-" + label + "-"):
            continue
        k, src, raw, wire, start, ack, err = line.split(maxsplit=6)
        rows[k] = dict(
            session=k, source=src, raw=raw, wire=wire, start=int(start), ack=int(ack), producer=err
        )
    assert len(rows) == n
    deadline = time.monotonic() + max(15, n / 15)
    lag(out)
    while time.monotonic() < deadline:
        drain()
        if all(finished(k) or rows[k]["producer"] != "<nil>" for k in keys0):
            break
        if time.monotonic() - tstat > 3:
            lag(out)
            tstat = time.monotonic()
        time.sleep(0.05)
    time.sleep(0.4)
    drain()
    for k, r in rows.items():
        task = objtask.get(keys.get(k))
        when, state, reason, exe = terminal.get(task, (0, "UNKNOWN", "", ""))
        r.update(
            task=task,
            terminal=when,
            state=state,
            code=reason,
            executor=exe,
            callback=done.get(k),
            case=label,
        )
    records.update(rows)
    summarize()
    lag(out)
    stats(out)


def summarize():
    table(out / "samples.csv", list(records.values()))
    result = []
    for label in dict.fromkeys(r["case"] for r in records.values()):
        rows = [r for r in records.values() if r["case"] == label]
        t0 = min(r["start"] for r in rows)
        dt = (max(max(r["ack"], r["terminal"], r["callback"] or 0) for r in rows) - t0) / 1e9
        ok = [r for r in rows if r["callback"] and r["state"] == "SUCCEEDED"]
        result.append(
            dict(
                case=label,
                count=len(rows),
                acked=sum(r["producer"] == "<nil>" for r in rows),
                success=len(ok),
                no_resource=sum(r["code"] == "NO_RESOURCE" for r in rows),
                other=sum(
                    r["producer"] == "<nil>" and not r["callback"] and r["code"] != "NO_RESOURCE"
                    for r in rows
                ),
                seconds=dt,
                tps=len(ok) / dt,
                **{
                    "node" + str(i): sum(r["executor"] == "node" + str(i) for r in ok)
                    for i in range(1, 4)
                },
                **summary([(r["callback"] - r["start"]) / 1e6 for r in ok]),
            )
        )
    table(out / "summary.csv", result)
    print(result[-1])


if __name__ == "__main__":
    keys, objtask, terminal, done = {}, {}, {}, {}
    streams = follow(out, apps, process)
    try:
        stats(out)
        for c in [1, 2, 4, 8, 16, 32, 64, 128]:
            run("parallel" + str(c), max(40, c * 3), parallel=c)
        for rate in [10, 50, 100, 200, 500]:
            run("rate" + str(rate), rate * 5, rate=rate)
        for size in [1024, 10240, 102400, 1048576, 10485760]:
            run("size" + str(size), 5 if size < 1048576 else 1, size, rate=3)
        for cpu, mem in [(0.7, "256m"), (1.2, "512m"), (1.6, "768m")]:
            control(cpu, mem)
            run("limit" + str(cpu) + mem, 90, rate=30)
    finally:
        control(1.2, "512m")
        finish(streams)
