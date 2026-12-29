"""Destructive only to the disposable qualification project, with recovery between tests."""

from observe import *
import traceback, sys

root = D / "3"


def act(cmd, *ss):
    print(time.time_ns(), cmd, *ss)
    print(docker(cmd, *[name(s) for s in ss]))


def logs(s):
    return docker("logs", "--since", since, name(s))


def waitlog(s, regex, timeout=70):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        m = re.search(regex, logs(s))
        if m:
            return m
        time.sleep(0.35)
    raise TimeoutError((s, regex))


def inject(k, n=1, success=False):
    p = producer(out)
    send(p, k, n)
    close(p)
    if success:
        waitlog(f"runtime{n}", r'callback_complete payload=.*"' + k + '"')


def replay(topic, key):
    sp.run([W / "replay", topic, key], check=True)


def seed(n):
    k = prefix + "-original"
    inject(k, n, True)
    obj = waitlog(f"runtime{n}", 'stored key="' + k + r'".*?ref=yunhe-v22/(\S+)')[1]
    return waitlog(
        f"pool{n}", r"committed=true notified=true request=(\S+) bucket=\S+ key=" + re.escape(obj)
    )[1]


def duplicates():
    seed(2)
    replay("business-input-node2", prefix + "-original")
    time.sleep(4)


def duplicate_event():
    request = seed(1)
    replay("pool-events-node1", request)
    time.sleep(4)


def broker():
    act("kill", "kafka")
    inject(prefix + "-down")
    time.sleep(12)
    act("start", "kafka")
    time.sleep(14)
    inject(prefix + "-restored", 1, True)


def storage():
    act("stop", "minio")
    inject(prefix + "-storage")
    time.sleep(8)
    act("start", "minio")


def outage(service):
    act("kill", service)
    inject(prefix + "-pending")
    time.sleep(7)
    act("start", service)


def runtime():
    outage("runtime1")


def pool():
    outage("pool1")


def scheduler():
    outage("node1")


def partition():
    net = lab.PROJECT + "_default"
    print(docker("network", "disconnect", net, name("node3")))
    try:
        time.sleep(13)
        inject(prefix + "-isolated", 1, True)
    finally:
        print(docker("network", "connect", "--alias", "node3", net, name("node3")))
    time.sleep(14)


def interrupted():
    request = seed(2)
    act("pause", "minio")
    try:
        count = logs("runtime2").count(" point=T09 ")
        replay("pool-events-node2", request)
        end = time.monotonic() + 4
        while time.monotonic() < end:
            if logs("runtime2").count(" point=T09 ") > count:
                act("kill", "runtime2", "node2", "pool2")
                break
        else:
            raise TimeoutError("no execution observed")
    finally:
        act("unpause", "minio")
    time.sleep(12)


def commit():
    request = seed(1)
    act("stop", "runtime1", "node1")
    act("start", "node1")
    waitlog("node1", "subscribed kafka")
    time.sleep(4)
    replay("pool-events-node1", request)
    time.sleep(2)
    act("pause", "kafka")
    try:
        act("start", "runtime1")
        waitlog("node1", "kafka commit offset=", 14)
    finally:
        act("unpause", "kafka")
    time.sleep(7)


def gap():
    act("pause", "pool1")
    try:
        k = prefix + "-gap"
        inject(k)
        waitlog("runtime1", "point=ingress .*" + k, 2)
        act("pause", "kafka")
        act("unpause", "pool1")
        waitlog("pool1", "point=stored", 2)
        act("kill", "pool1")
        time.sleep(4)
    finally:
        for s in ("pool1", "kafka"):
            if docker("inspect", "--format", "{{.State.Paused}}", name(s)).strip() == "true":
                act("unpause", s)
    act("start", "pool1")


def recover():
    for s in ["kafka", "minio"] + apps:
        state = docker("inspect", "--format", "{{.State.Status}}", name(s)).strip()
        if state == "paused":
            act("unpause", s)
        if state == "exited":
            act("start", s)
    time.sleep(1)
    print(compose("up", "-d", "--wait", "--wait-timeout", "120", *apps))
    time.sleep(2)
    inject(prefix + "-probe", 1, True)


if __name__ == "__main__":
    for case in sys.argv[1:] or [
        "duplicates",
        "duplicate_event",
        "broker",
        "storage",
        "runtime",
        "pool",
        "scheduler",
        "partition",
        "interrupted",
        "commit",
        "gap",
    ]:
        prefix = case + str(int(time.time()))
        out = root / prefix
        out.mkdir()
        since = int(time.time())
        print("START", prefix, since)
        lag(out)
        try:
            globals()[case]()
            print("injected", case)
        except Exception:
            traceback.print_exc()
        finally:
            stats(out)
            try:
                recover()
            except Exception:
                traceback.print_exc()
            lag(out)
            snap(out, apps + ["kafka", "minio"], since)
            stats(out)
            print("END", prefix, time.time_ns())
