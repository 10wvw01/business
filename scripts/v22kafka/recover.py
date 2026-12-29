from faults import action, success, send, snapshot, compose, time


def ids():
    return compose("ps", "-q", "runtime1", "runtime2", "runtime3").splitlines()


if __name__ == "__main__":
    before = ids()
    print(before)
    assert len(before) == 3
    success(1, "before")
    try:
        action("stop", "kafka")
        send(1, "offline")
        time.sleep(15)
        action("ps", "-a")
        assert sorted(ids()) == sorted(before)
    finally:
        action("start", "kafka")
    time.sleep(12)
    for node in (1, 2, 3):
        success(node, "recovered" + str(node))
    assert sorted(ids()) == sorted(before)
    print(ids())
    snapshot("automatic")
