"""Black-box verification via Docker control, component logs and MinIO reads."""

import re, time, uuid, subprocess, hashlib, traceback
import lab as L
import wire
from lab import OUT, WORK, save, require, until, compose, run, docker, cfg


def capture(folder):
    logs = {}
    for name, cid in sorted(L.ids().items()):
        data = run(docker + ["logs", cid], stderr=subprocess.STDOUT)
        data = data.replace(L.env["MINIO_SECRET_KEY"], "[redacted]")
        save(folder / (name + ".log"), data)
        logs[name] = data
    save(folder / "state.json", L.inspect())
    return logs


def shell(service, cmd):
    return compose("exec", "-T", service, "/bin/busybox", "sh", "-ec", cmd)


def check_network(folder):
    state = L.inspect()
    require(set(state) == set(L.services(3) + ["minio"]), "service inventory")
    for s in state.values():
        require(
            s["health"] == "healthy" and s["status"] == "running" and not s["restarts"],
            "container health",
        )
    for key in ("ip", "namespace"):
        require(len({s[key] for s in state.values() if s[key]}) == 10, key)
    network = cfg["PROJECT"] + "_cluster"
    require(all(s["network"] == network for s in state.values()), "network")
    driver = run(docker + ["network", "inspect", network, "--format", "{{.Driver}}"])
    require(driver == "bridge", "driver")
    save(folder / "bridge.json", run(docker + ["network", "inspect", network]))
    volumes = set()
    digests = set()
    for i in "123":
        group = {
            state[p + i]["mounts"]["/run/pheromone/ipc"]
            for p in ("node", "runtime", "pool")
        }
        require(len(group) == 1, "shared IPC")
        volumes.update(group)
        for p in ("node", "pool"):
            sha = shell(
                p + i, "/bin/busybox sha256sum /opt/pheromone/config/app.json"
            ).split()[0]
            require(
                sha == hashlib.sha256((WORK / "app.json").read_bytes()).hexdigest(),
                "app digest",
            )
        for so in (WORK / "so").glob("*.so"):
            sha = shell(
                "runtime" + i, "/bin/busybox sha256sum /opt/pheromone/so/" + so.name
            ).split()[0]
            require(
                sha == hashlib.sha256(so.read_bytes()).hexdigest()
                and "sha256=" + sha in L.logs("runtime" + i),
                "SO digest",
            )
        digests.add(re.findall("manifest_digest=(\\w+)", L.logs("node" + i))[-1])
    require(len(volumes) == 3 and len(digests) == 1, "mounts/manifest")


def views(folder, n, barrier=False):
    # Only count new broadcasts after the latest runtime changes.
    names = ["node" + str(i + 1) for i in range(n)]
    offsets = {s: len(L.logs(s)) for s in names}
    epochs = {
        s: re.findall(
            "node=" + s + r" epoch=(\S+) address=" + s + ":" + cfg["ACTOR_PORT"],
            L.logs(s),
        )[-1]
        for s in names
    }
    require(len(set(epochs.values())) == n, "epochs")

    def fresh():
        result = {}
        for dest in names:
            recent = L.logs(dest)[offsets[dest] :]
            for src in names:
                if src == dest:
                    continue
                records = re.findall(
                    "report node="
                    + src
                    + " epoch="
                    + epochs[src]
                    + r" seq=(\d+) available=cpu_m:(\d+)\s+memory_bytes:(\d+)",
                    recent,
                )
                if len(records) < 2:
                    return
                last = [list(map(int, r)) for r in records[-2:]]
                if last[1][0] <= last[0][0]:
                    return
                result[src + "->" + dest] = last
        return result or {"single": True}

    reports = until(fresh, "peer reports")
    save(folder / "discovery.json", dict(epochs=epochs, reports=reports))
    return epochs, reports


def resources(folder, epochs, reports, barrier=False):
    summary = {}
    for name, epoch in epochs.items():
        i = name[-1]
        rt = "runtime" + i
        cpu, period, mem, *stats = shell(
            rt,
            "cd /sys/fs/cgroup; /bin/busybox cat cpu.max memory.max memory.current cpu.stat",
        ).split()
        limit = int(cpu) * 1000 // int(period)
        require(
            limit == round(float(L.env["CPU" + i]) * 1000)
            and int(mem) == int(cfg["MEM" + i]) * 2**20,
            "cgroup quota",
        )
        pid = re.findall(
            r"registered identity=.*ProcessID:(\S+) RuntimeID:runtime-" + name,
            L.logs(rt),
        )[-1]
        sample = [
            line
            for line in L.logs(name).splitlines()
            if "sample=" in line and pid in line
        ][-1]
        require(
            epoch in sample
            and f"Limit:{{CPU:{limit} Memory:{mem} " in sample
            and sample.endswith("slots=" + ("0" if barrier and i == "2" else "32")),
            sample,
        )
        summary[name] = dict(
            process=pid, cpu_m=limit, memory=int(mem), stats=stats, sample=sample
        )
        for link, rows in reports.items():
            if link.startswith(name + "->"):
                for _, c, m in rows:
                    require(
                        0 < c <= limit - 100 and 0 < m <= int(mem) - 128 * 2**20, link
                    )
        tcp = shell(name, "/bin/busybox cat /proc/net/tcp /proc/net/tcp6")
        save(folder / (name + ".tcp"), tcp)
        port = ":%04X" % int(cfg["ACTOR_PORT"])
        require(
            any(port in row and " 0A " in row for row in tcp.splitlines()), "listen"
        )
        if len(epochs) > 1:
            require(
                any(port in row and " 01 " in row for row in tcp.splitlines()),
                "connected",
            )
    if barrier:
        require("queue_barrier=full" in L.logs("runtime2"), "queue")

        def score(node):
            _, c, m = reports[node + "->node1"][-1]
            return 1 - (500 / c + 64 * 2**20 / m) / 2

        require(score("node2") > score("node3"), "node2 should rank first")
    save(folder / "resources.json", summary)
    return summary


def job(folder, path, procs):
    label = "docker" + uuid.uuid4().hex[:12]
    session = label + "-0"
    save(folder / "request.txt", session)
    proc = wire.begin() if folder.name in ("T06", "T07") else None
    shell("runtime1", f"echo {label} 1 > /tmp/job && /bin/busybox mv /tmp/job /tmp/run")
    until(lambda: "end_round=" + label in L.logs("runtime1"), "business round", 30)
    time.sleep(1)
    logs = capture(folder)
    rows = []
    for service, data in logs.items():
        for line in data.splitlines():
            d = dict(re.findall(r"\b(\w+)=([^\s]*)", line))
            rows.append(dict(d, service=service, line=line))

    def find(**params):
        return [d for d in rows if all(d.get(k) == v for k, v in params.items())]

    def one(s=None, **params):
        matches = find(**params)
        require(
            len(matches) == 1 and (not s or matches[0]["service"] == s),
            f"{params} expected {s}, got {[m['service'] for m in matches]}",
        )
        return matches[0]

    target = path[-1]
    rt = "runtime" + target[-1]
    pool = "pool" + target[-1]
    pid = procs[target]["process"]
    origin = procs["node1"]["process"]
    a = one(rt, point="T11", session=session)["input"]
    b = one(rt, point="T13", session=session)["output"]
    task = one("node1", point="T03", input=a)["task"]
    msg = one("node1", point="T15", output=b)["message"]
    save(
        folder / "chain.log",
        "\n".join(
            d["service"] + " " + d["line"]
            for d in rows
            if any(k in d["line"] for k in [a, b, session, task, msg])
        ),
    )
    attempts = []
    for src, dst in zip(path, path[1:]):
        one(src, local="EXHAUSTED", task=task, service=src)
        attempt = one(src, point="T05", task=task, node=dst)["attempt"]
        for point in ["T04", "T06"]:
            one(src, point=point, task=task, node=dst, attempt=attempt)
        one(dst, taken=task, attempt=attempt)
        attempts.append(attempt)
    require(
        len(find(point="T05", task=task))
        == len(find(taken=task))
        == len(set(attempts))
        == len(path) - 1,
        "transfer count",
    )
    require(one(target, point="T07", task=task)["process"] == pid, "selected process")
    one(target, point="T08", task=task)
    one(target, metric="dispatch", task=task, state="QUEUED")
    one(target, local="ACCEPTED", task=task)
    require(one(rt, point="T09", task=task)["target"] == pid, "executor")
    one(rt, point="T14", task=task)
    one(rt, metric="execution", task=task)
    one(target, released=task, process=pid, state="SUCCEEDED")
    one(
        "node1",
        point="T18",
        task=task,
        executor=target,
        state="SUCCEEDED",
        attempt=attempts[-1] if attempts else "",
    )
    one("runtime1", point="T16", message=msg, key=b)
    one("runtime1", point="T17", session=session)
    one("runtime1", message=msg, pid=origin, ack="true")
    one(target, callback=msg, result="<nil>")
    elapsed = int(one("runtime1", metric="e2e", session=session)["ns"])
    save(
        folder / "task.json",
        dict(
            session=session,
            task=task,
            message=msg,
            path=path,
            attempts=attempts,
            executor=rt,
            process=pid,
            origin=origin,
            input=a,
            output=b,
            e2e_ns=elapsed,
            state="SUCCEEDED",
        ),
    )
    if proc:
        wire.validate(proc, folder, task, msg, path, attempts)
    proof = run([WORK / "objects", session, a, b])
    save(folder / "minio.txt", proof)
    for key, writer in [(a, "pool1"), (b, pool)]:
        put = one(writer, metric="minio_put", key=key, ok="true")
        one(writer, committed="true", notified="true", key=key, request=put["request"])
        one(point="T02", key=key)
        require("request=" + put["request"] in proof, "object metadata")
    one(pool, metric="minio_get", key=a)
    gets = find(metric="minio_get", key=b)
    require(
        len(gets) == 2 and all(d["service"] == "pool1" for d in gets), "result reads"
    )


def suite():
    results = {
        k: "NOT_RUN"
        for k in ["single", "double", *[f"T{i:02}" for i in range(1, 11)], "checks"]
    }

    def passed(*keys):
        for key in keys:
            results[key] = "PASS"
        save(OUT / "results.json", results)
        print(*keys, "PASS", flush=True)

    def phase(key):
        nonlocal current
        current = key
        print("Testing", key, flush=True)
        return OUT / key

    current = "single"
    try:
        existing = set(L.ids()).intersection(L.services(3))
        if existing:
            compose("rm", "-s", "-f", *sorted(existing))
        for n, key, path in [
            (1, "single", ["node1"]),
            (2, "double", ["node1", "node2"]),
        ]:
            folder = phase(key)
            L.start(n, n == 2)
            require(len(L.ids()) == 3 * n + 1, "active topology")
            e, r = views(folder, n)
            job(folder, path, resources(folder, e, r))
            passed(key)
        folder = phase("T01")
        L.start(3)
        check_network(folder)
        capture(folder)
        passed("T01")
        folder = phase("T02")
        e, r = views(folder, 3)
        capture(folder)
        passed("T02", "T03")
        folder = phase("T04")
        p = resources(folder, e, r)
        passed("T04")
        job(phase("T05"), ["node1"], p)
        passed("T05")
        folder = phase("T06")
        L.start(3, True)
        e, r = views(folder, 3)
        job(folder, ["node1", "node2"], resources(folder, e, r))
        passed("T06")
        folder = phase("T07")
        try:
            L.start(3, True, True)
            e, r = views(folder, 3)
            job(folder, ["node1", "node2", "node3"], resources(folder, e, r, True))
            passed("T07", "T08")
        finally:
            shell("runtime2", "/bin/busybox touch /tmp/release")
            until(
                lambda: "queue_barrier=released" in L.logs("runtime2"),
                "barrier release",
            )
            save(folder / "release.log", L.logs("runtime2"))
            L.start(3, True)
        folder = phase("T09")
        old, _ = views(folder / "before", 3)
        capture(folder / "before")
        compose("stop", "runtime2", "node2", "pool2")
        start = time.monotonic()
        remaining = ["node1", "node3"]
        offsets = {s: len(L.logs(s)) for s in remaining}
        time.sleep(11)

        def offline():
            data = {s: L.logs(s)[offsets[s] :] for s in remaining}
            return (
                data
                if all(
                    "register=node2:" + cfg["ACTOR_PORT"] + " err=" in v
                    for v in data.values()
                )
                else None
            )

        data = until(offline, "offline re-registration probes", 25)
        save(folder / "offline.json", dict(seconds=time.monotonic() - start, logs=data))
        for s in remaining:
            require(
                "report node=node2 " not in data[s] and "report node=" in data[s],
                "offline broadcasts",
            )
        state = L.inspect()
        require(
            all(
                state[s + "2"]["status"] == "exited"
                for s in ("runtime", "pool", "node")
            ),
            "stopped group",
        )
        job(folder, remaining, resources(folder, {s: old[s] for s in remaining}, {}))
        passed("T09")
        folder = phase("T10")
        L.start(3, True)
        new, r = views(folder, 3)
        require(
            new["node2"] != old["node2"] and all(new[s] == old[s] for s in remaining),
            "restart epochs",
        )
        job(folder, ["node1", "node2"], resources(folder, new, r))
        passed("T10")
    except Exception:
        results[current] = "FAIL"
        save(OUT / "failure.txt", traceback.format_exc())
        capture(OUT / "failure")
        traceback.print_exc()
    finally:
        save(OUT / "results.json", results)
        L.start(3)
        capture(OUT / "restored")
    phase("checks")
    code = subprocess.call(["bash", str(L.HERE / "checks.sh")], env=L.env)
    results["checks"] = "FAIL" if code else "PASS"
    save(OUT / "results.json", results)
    require(all(x == "PASS" for x in results.values()), str(results))
