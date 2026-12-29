import os, time, subprocess as sp, json, re, threading, signal, math, statistics, csv
from pathlib import Path
from stack import lab, compose

D = Path(os.environ["D"])
W = Path(os.environ["W"])
driver = W / "drive"
apps = [s + str(i) for i in range(1, 4) for s in ["runtime", "pool", "node"]]


def docker(*args, timeout=120):
    return sp.check_output(
        ["docker", *map(str, args)], text=True, timeout=timeout, stderr=sp.STDOUT
    )


def name(s):
    return f"{lab.PROJECT}-{s}-1"


def snap(out, services=apps, since=None):
    out.mkdir(exist_ok=True, parents=True)
    (out / "ps.log").write_text(compose("ps", "-a"))
    for s in services:
        with (out / (s + ".log")).open("w") as f:
            sp.run(
                ["docker", "logs", *(["--since", str(since)] if since else []), name(s)],
                stdout=f,
                stderr=sp.STDOUT,
                check=True,
            )


def follow(out, services, handler):
    procs = []

    def read(p, s):
        with (out / (s + ".log")).open("a", buffering=65536) as f:
            for line in p.stdout:
                f.write(line)
                handler(s, line)
                if "callback_complete" in line or "point=T18" in line:
                    f.flush()

    for s in services:
        p = sp.Popen(
            ["docker", "logs", "-f", "--tail", "0", name(s)],
            stdout=sp.PIPE,
            stderr=sp.STDOUT,
            text=True,
        )
        thread = threading.Thread(target=read, args=(p, s), daemon=True)
        thread.start()
        procs.append((p, thread))
    time.sleep(0.7)
    return procs


def finish(procs):
    for p, _ in procs:
        if p.poll() is None:
            p.terminate()
    for p, t in procs:
        p.wait(timeout=10)
        t.join(timeout=3)


def stats(out, services=apps + ["kafka", "minio"]):
    rows = []
    selected = [name(s) for s in services]
    info = json.loads(docker("inspect", *selected))
    now = time.time_ns()
    for s, entry in zip(services, info):
        state = entry["State"]
        pid = state["Pid"]
        row = dict(
            t=now,
            service=s,
            id=entry["Id"][:12],
            pid=pid,
            status=state["Status"],
            health=state.get("Health", {}).get("Status"),
            oom=state["OOMKilled"],
            restarts=entry["RestartCount"],
        )
        if pid:
            try:
                cg = Path("/sys/fs/cgroup") / Path(f"/proc/{pid}/cgroup").read_text().strip().split(
                    "::"
                )[-1].lstrip("/")
                row.update(
                    dict(line.split() for line in (cg / "cpu.stat").read_text().splitlines())
                )
                row["mem"] = int((cg / "memory.current").read_text())
                row["rss_kb"] = int(
                    re.search(r"VmRSS:\s+(\d+)", Path(f"/proc/{pid}/status").read_text())[1]
                )
                row["fds"] = len(
                    sp.check_output(["sudo", "-n", "ls", "-1", f"/proc/{pid}/fd"]).splitlines()
                )
            except Exception as e:
                row["error"] = str(e)
        rows.append(row)
    with (out / "system.jsonl").open("a") as f:
        for r in rows:
            print(json.dumps(r), file=f)


def lag(out):
    with (out / "lag.log").open("a") as f:
        sp.run([driver, "lag"], stdout=f, stderr=sp.STDOUT, timeout=40, check=True)


def summary(vals):
    a = sorted(vals)
    if not a:
        return {}
    return dict(
        mean=statistics.mean(a),
        p50=a[math.ceil(len(a) * 0.50) - 1],
        p95=a[math.ceil(len(a) * 0.95) - 1],
        p99=a[math.ceil(len(a) * 0.99) - 1],
        maximum=a[-1],
    )


def table(path, rows):
    with path.open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)


def producer(out):
    return sp.Popen([driver], stdin=sp.PIPE, stdout=(out / "producer.log").open("a"), text=True)


def send(p, key, node=1, size=9):
    print(key, node, size, file=p.stdin, flush=True)


def close(p):
    p.stdin.close()
    if p.wait(timeout=25):
        raise RuntimeError("producer failed")


def write_config(out):
    cfg = lab.COMPOSE.read_text()
    for var, val in json.loads((lab.WORK / "minio-credentials.json").read_text()).items():
        cfg = cfg.replace(val, "${" + var + "}")
    (out / "compose.json").write_text(cfg)
