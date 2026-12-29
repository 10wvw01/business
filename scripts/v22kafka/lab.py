"""Single Kafka broker, three logical scheduler nodes; run on Linux."""

import base64
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess as sp
import sys

import time

BASE = Path(__file__).resolve().parents[2]
WORK = BASE / "build/v22kafka"
WORK.mkdir(parents=True, exist_ok=True)
COMPOSE = WORK / "compose.json"
PROJECT = "yunhe-v22-kafka"


def run(args, **kwargs):
    return sp.check_output([str(a) for a in args], text=True, **kwargs).strip()


def compose(*args, **kwargs):
    return run(["docker", "compose", "-p", PROJECT, "-f", COMPOSE, *args], **kwargs)


def save(path, data):
    path.write_text(json.dumps(data, indent=2))


def until(f, timeout=120):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            v = f()
            if v:
                return v
        except sp.CalledProcessError:
            pass
        time.sleep(1)
    raise TimeoutError("condition not satisfied")


def build():
    if run(["go", "env", "GOVERSION"]) != "go1.24.13":
        raise RuntimeError("Go 1.24.13 required")
    modules = [
        BASE.parent / "node-scheduler",
        BASE.parent / "node-scheduler/common",
        BASE.parent / "data-pool",
        BASE,
    ]
    env = dict(os.environ, GOTOOLCHAIN="local", GOWORK="off", CGO_ENABLED="1")
    # The checked-out sibling modules are selected by relative replace directives.
    for path in modules:
        sp.run(["go", "test", "-count=1", "./..."], cwd=path, env=env, check=True)
        sp.run(["go", "vet", "./..."], cwd=path, env=env, check=True)
        if os.getenv("RUN_RACE") == "1":
            sp.run(["go", "test", "-race", "-count=1", "./..."], cwd=path, env=env, check=True)
    sp.run(["bash", "scripts/build.sh", "all"], cwd=BASE, env=env, check=True)
    sp.run(
        ["go", "build", "-o", str(WORK / "objects"), "./scripts/v21docker/objects.go"],
        cwd=BASE,
        env=env,
        check=True,
    )
    sp.run(
        ["go", "build", "-o", WORK / "send", "./scripts/v22kafka"], cwd=BASE, env=env, check=True
    )
    pack_image()


def pack_image():

    # Reuse the repository's offline image packer, with the freshly built binaries.
    import runpy

    os.chdir(BASE)
    so = WORK / "so"
    so.mkdir(exist_ok=True)
    shutil.copy2(BASE / "build/libvoicetask.so", so / "libvoicetask.so")
    pack = runpy.run_path("scripts/pack-images.py")["pack"]
    libs = [
        ("/usr/bin/busybox", "bin/busybox"),
        ("/lib64/ld-linux-x86-64.so.2", "lib64/ld-linux-x86-64.so.2"),
        ("/lib/x86_64-linux-gnu/libc.so.6", "lib/x86_64-linux-gnu/libc.so.6"),
    ]
    pack(
        "yunhe-v22:kafka",
        libs
        + [
            ("build/" + x, "opt/pheromone/" + x)
            for x in ("business-runtime", "data-pool", "node-scheduler")
        ],
        ["/opt/pheromone/node-scheduler"],
    )
    sp.run(["docker", "load", "-i", str(BASE / "build/yunhe-v22.tar")], check=True)
    save(
        WORK / "revisions.json",
        {
            str(p): run(["git", "-C", p, "rev-parse", "HEAD"])
            for p in (BASE.parent / "node-scheduler", BASE.parent / "data-pool", BASE)
        },
    )


def setup():
    secret = WORK / "minio-credentials.json"
    if secret.exists():
        keys = json.loads(secret.read_text())
    else:
        keys = {"MINIO_ROOT_USER": "yunhev22", "MINIO_ROOT_PASSWORD": secrets.token_hex(24)}
        fd = os.open(secret, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(keys, f)
    common = {"KAFKA_BROKERS": "kafka:9092"}
    health = {
        "test": ["CMD", "/bin/busybox", "test", "-f", "/tmp/ready"],
        "interval": "2s",
        "timeout": "2s",
        "retries": 45,
    }
    cfg = {
        "services": {
            "init-volume": {
                "image": os.getenv("KAFKA_IMAGE", "apache/kafka:3.9.1"),
                "user": "0:0",
                "entrypoint": ["chown", "1000:1000", "/volume"],
                "volumes": ["kafka-data:/volume"],
            },
            "kafka": {
                "depends_on": {"init-volume": {"condition": "service_completed_successfully"}},
                "ports": ["127.0.0.1:19092:19092"],
                "image": os.getenv("KAFKA_IMAGE", "apache/kafka:3.9.1"),
                "environment": {
                    "KAFKA_NODE_ID": "1",
                    "KAFKA_PROCESS_ROLES": "broker,controller",
                    "KAFKA_LISTENERS": "PLAINTEXT://:9092,CONTROLLER://:9093,HOST://:19092",
                    "KAFKA_ADVERTISED_LISTENERS": "PLAINTEXT://kafka:9092,HOST://127.0.0.1:19092",
                    "KAFKA_CONTROLLER_LISTENER_NAMES": "CONTROLLER",
                    "KAFKA_LISTENER_SECURITY_PROTOCOL_MAP": "CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT,HOST:PLAINTEXT",
                    "KAFKA_CONTROLLER_QUORUM_VOTERS": "1@kafka:9093",
                    "KAFKA_INTER_BROKER_LISTENER_NAME": "PLAINTEXT",
                    "KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR": "1",
                    "KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR": "1",
                    "KAFKA_TRANSACTION_STATE_LOG_MIN_ISR": "1",
                    "KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS": "0",
                    "KAFKA_AUTO_CREATE_TOPICS_ENABLE": "false",
                    "KAFKA_LOG_DIRS": "/tmp/kraft-combined-logs",
                    "KAFKA_HEAP_OPTS": "-Xms256m -Xmx512m",
                },
                "volumes": ["kafka-data:/tmp/kraft-combined-logs"],
            },
            "minio": {
                "user": "0:0",
                "image": os.getenv(
                    "MINIO_IMAGE",
                    "chainguard/minio@sha256:e8f093ed06f689c29bc6eb714971b0ccbf9134b564a8dea129df3d7acfad55ab",
                ),
                "command": ["server", "/data"],
                "environment": keys,
                "volumes": ["objects:/data"],
                "ports": ["127.0.0.1:19000:9000"],
            },
        },
        "volumes": {"objects": {}, "kafka-data": {}},
    }
    for i in range(1, 4):
        node = f"node{i}"
        cfg["volumes"][f"ipc{i}"] = {}
        save(
            WORK / f"{node}.json",
            {
                "node_id": node,
                "actor": {
                    "provider": "protoactor",
                    "listen": "0.0.0.0:8090",
                    "advertise_addr": f"{node}:8090",
                },
                "discovery": {
                    "mode": "auto",
                    "seed_nodes": ["node1:8090"],
                    "sync_interval_ms": 5000,
                    "offline_timeout_ms": 10000,
                },
                "resource": {"broadcast_interval_ms": 1000, "expire_timeout_ms": 3000},
                "scheduling": {
                    "cpu_threshold": 0.1,
                    "memory_threshold": 0.1,
                    "max_hops": 0,
                    "remote_dispatch_timeout_ms": 500,
                },
            },
        )
        save(
            WORK / f"pool{i}.json",
            {
                "endpoint": "minio:9000",
                "use_tls": False,
                "bucket": "yunhe-v22",
                "prefix": "smf-demo/",
                "ttl_seconds": 3600,
                "cleanup_enabled": i == 1,
                "scan_interval_seconds": 60,
                "delete_grace_seconds": 30,
            },
        )
        ipc = f"ipc{i}:/run/pheromone/ipc"
        app = f"{BASE/'build/app.json'}:/opt/pheromone/config/app.json:ro"
        root = {
            "cpus": 0.7,
            "mem_limit": "256m",
            "image": "yunhe-v22:kafka",
            "pull_policy": "never",
            "healthcheck": health,
            "cgroup": "private",
            "stop_grace_period": "12s",
        }
        event = {**common, "KAFKA_EVENT_TOPIC": f"pool-events-{node}"}
        cfg["services"][f"pool{i}"] = {
            **root,
            "entrypoint": [
                "/bin/busybox",
                "sh",
                "-ec",
                "/bin/busybox mkdir -p /run/pheromone/ipc/runtime && exec /opt/pheromone/data-pool",
            ],
            "environment": {
                **event,
                "DATA_POOL_CONFIG_PATH": "/etc/pool.json",
                "MINIO_ACCESS_KEY": keys["MINIO_ROOT_USER"],
                "MINIO_SECRET_KEY": keys["MINIO_ROOT_PASSWORD"],
            },
            "volumes": [ipc, app, f"{WORK/f'pool{i}.json'}:/etc/pool.json:ro"],
        }
        cfg["services"][node] = {
            **root,
            "entrypoint": ["/opt/pheromone/node-scheduler"],
            "depends_on": {f"pool{i}": {"condition": "service_healthy"}},
            "environment": {**event, "CLUSTER_CONFIG_PATH": "/etc/cluster.json"},
            "volumes": [ipc, app, f"{WORK/f'{node}.json'}:/etc/cluster.json:ro"],
        }
        cfg["services"][f"runtime{i}"] = {
            **root,
            "entrypoint": ["/opt/pheromone/business-runtime"],
            "depends_on": {node: {"condition": "service_healthy"}},
            "environment": {
                **common,
                "KAFKA_INPUT_TOPIC": f"business-input-{node}",
                "KAFKA_INPUT_GROUP": f"business-ingress-{node}",
                "RUNTIME_ID": f"runtime-{node}",
                "KAFKA_EXPERIMENT_TRACE": "1",
            },
            "cpus": 0.4 if i == 1 else 1.2,
            "mem_limit": "512m",
            "volumes": [ipc, f"{WORK/'so'}:/opt/pheromone/so:ro"],
        }
    # Keep the generated compose file private because it contains lab credentials.
    COMPOSE.touch(mode=0o600)
    COMPOSE.chmod(0o600)
    save(COMPOSE, cfg)
    compose("up", "-d", "kafka", "minio")

    def kafka(*args, **kw):
        return compose(
            "exec",
            "-T",
            "kafka",
            "/opt/kafka/bin/" + args[0],
            "--bootstrap-server",
            "kafka:9092",
            *args[1:],
            **kw,
        )

    topics = until(lambda: (True, kafka("kafka-topics.sh", "--list")))[1].splitlines()
    for i in range(1, 4):
        for name in (f"pool-events-node{i}", f"business-input-node{i}"):
            if name in topics:
                continue
            kafka(
                "kafka-topics.sh",
                "--create",
                "--if-not-exists",
                "--topic",
                name,
                "--partitions",
                "1",
                "--replication-factor",
                "1",
            )
    env = dict(
        os.environ,
        TEST_MINIO="127.0.0.1:19000",
        MINIO_ACCESS_KEY=keys["MINIO_ROOT_USER"],
        MINIO_SECRET_KEY=keys["MINIO_ROOT_PASSWORD"],
        BUCKET="yunhe-v22",
    )
    until(lambda: (run([WORK / "objects"], env=env), True)[1])
    compose("up", "-d", "--wait", "--wait-timeout", "120", *[f"runtime{i}" for i in range(1, 4)])
    for i in range(1, 4):
        until(lambda: "kafka ingress subscribed" in compose("logs", "--no-color", f"runtime{i}"))
    return env, kafka


def test():
    env, kafka = setup()
    # Wait for inter-node registration and a resource report before forcing remote dispatch.
    until(lambda: "report node=node2" in compose("logs", "--no-color", "node1"))
    session = "kafka-" + secrets.token_hex(8)
    data = {
        "object_type": "SessionDataA",
        "data": {"SessionID": session, "Payload": base64.b64encode(b"pheromone").decode()},
    }
    kafka(
        "kafka-console-producer.sh",
        "--topic",
        "business-input-node1",
        "--property",
        "parse.key=true",
        input=session + "\t" + json.dumps(data) + "\n",
    )

    def complete():
        logs = compose("logs", "--no-color", "runtime1")
        for line in logs.splitlines():
            if "callback_complete payload=" in line and session in line:
                m = re.search(r"refs=(\[.*?\]) at_unix_ns=", line)
                if m:
                    refs = json.loads(m[1])
                    if len(refs) == 1:
                        return refs[0]["object_key"]

    output = until(complete, 60)

    def ingress_ref():
        logs = compose("logs", "--no-color", "runtime1")
        refs = re.findall(
            r"kafka ingress stored key="
            + re.escape(json.dumps(session))
            + r" .*?ref=yunhe-v22/(\S+)",
            logs,
        )
        if len(refs) > 1:
            raise RuntimeError("duplicate initial storage")
        return refs[0] if refs else None

    input_key = until(ingress_ref, 30)
    result = run([WORK / "objects", session, input_key, output], env=env)
    (WORK / "objects.log").write_text(result + "\n")
    for s in ["kafka", *[f"{p}{i}" for i in range(1, 4) for p in ("pool", "node", "runtime")]]:
        (WORK / f"{s}.log").write_text(compose("logs", "--no-color", s) + "\n")
    # A 0.4 CPU source cannot satisfy the sample TaskA 0.5 CPU demand.
    if not any(
        any(
            "T11" in line and f"session={session}" in line
            for line in (WORK / f"runtime{i}.log").read_text().splitlines()
        )
        for i in (2, 3)
    ):
        raise RuntimeError("remote execution not evidenced")
    for i in range(1, 4):
        for group in (f"business-ingress-node{i}", f"scheduler-smf-demo-node{i}"):
            (WORK / f"offsets-{group}.log").write_text(
                kafka("kafka-consumer-groups.sh", "--describe", "--group", group) + "\n"
            )
    save(
        WORK / "result.json",
        {
            "status": "PASS",
            "session": session,
            "input": input_key,
            "output": output,
            "kafka_brokers": 1,
        },
    )
    print(result)


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "test"
    if action == "down":
        compose("down", "--remove-orphans")
    elif action == "test":
        if (WORK / "result.json").exists():
            (WORK / "result.json").unlink()
        build()
        test()
    else:
        raise SystemExit("use test or down")
