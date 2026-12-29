"""One in-flight session, real broker, callback observed at the source runtime."""

import json
import queue
import secrets
import subprocess as sp
import threading
import time
import os
from pathlib import Path
from lab import BASE, WORK, PROJECT, compose

OUT = Path(os.environ.get("V22_RESULTS", BASE / "test-results/v2.2"))
OUT.mkdir(exist_ok=True, parents=True)


def callbacks(pipe, done):
    for line in pipe:
        if "callback_complete payload=" in line:
            payload = json.loads(line.split("payload=", 1)[1].split(" refs=")[0])
            done.put((payload["SessionID"], int(line.split("at_unix_ns=")[1])))


def measure(node, trial):
    prefix = f"b{node}-{trial}-{secrets.token_hex(4)}"
    done = queue.Queue()
    logs = sp.Popen(
        ["docker", "logs", "--tail", "0", "-f", f"{PROJECT}-runtime{node}-1"],
        stdout=sp.PIPE,
        stderr=sp.STDOUT,
        text=True,
    )
    threading.Thread(target=callbacks, args=(logs.stdout, done), daemon=True).start()
    time.sleep(0.5)
    with sp.Popen([WORK / "send"], stdin=sp.PIPE, stdout=sp.PIPE, text=True) as producer, (
        OUT / f"{prefix}.jsonl"
    ).open("x") as raw:
        try:
            for i in range(550):
                key = f"{prefix}-{i:03d}"
                print(f"business-input-node{node}", key, file=producer.stdin, flush=True)
                start, ack, err = producer.stdout.readline().split(maxsplit=2)
                record = dict(
                    session=key,
                    source=node,
                    trial=trial,
                    warmup=i < 50,
                    start=int(start),
                    ack=int(ack),
                )
                if err.strip() != "<nil>":
                    raise RuntimeError(err)
                try:
                    while True:
                        session, end = done.get(timeout=10)
                        if session == key:
                            record["end"] = end
                            break
                except queue.Empty:
                    print("missing", key, flush=True)
                print(json.dumps(record), file=raw, flush=True)
                if i % 100 == 49:
                    print(key, flush=True)
        finally:
            logs.terminate()
            logs.wait(timeout=10)
            producer.stdin.close()


def snapshot(name):
    path = OUT / name
    path.mkdir(exist_ok=True)
    for service in ["kafka", "minio"] + [
        f"{s}{i}" for s in ("node", "runtime", "pool") for i in range(1, 4)
    ]:
        (path / f"{service}.log").write_text(compose("logs", "--no-color", service) + "\n")
    (path / "status.log").write_text(compose("ps", "-a") + "\n")


if __name__ == "__main__":
    for trial in range(1, 4):
        for node in (1, 2):
            measure(node, trial)
            time.sleep(3)
    snapshot("bench")
