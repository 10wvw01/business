"""Docker Compose driver for the three fixed V2.1 revisions."""

from pathlib import Path
import os, sys, json, subprocess as sp, time, secrets, shutil, re

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
os.chdir(BASE)
WORK = BASE / "build/v21docker"
ROOT = BASE / "test-results/v2.1-docker"
OUT = Path(os.getenv("EVIDENCE", str(ROOT / "runs" / time.strftime("%Y%m%d-%H%M%S"))))
cfg = dict(
    line.split("=", 1)
    for line in (HERE / "cluster.env").read_text().splitlines()
    if line and not line.startswith("#")
)
env = {
    **os.environ,
    **cfg,
    "GOTOOLCHAIN": "local",
    "GOWORK": "off",
    "GOPRIVATE": "github.com/10wvw01",
    "OUT": str(OUT),
}
docker = (
    []
    if sp.call(["docker", "info"], stdout=sp.DEVNULL, stderr=sp.DEVNULL) == 0
    else ["sudo", "-n"]
) + ["docker"]
dc = docker + [
    "compose",
    "--project-name",
    cfg["PROJECT"],
    "-f",
    str(HERE / "compose.yaml"),
]


def run(args, **kw):
    return sp.check_output(args, text=True, env=env, **kw).strip()


def compose(*args):
    params = WORK / "compose.env"
    save(
        params,
        "\n".join(
            k + "=" + env[k]
            for k in [
                "CPU1",
                "CPU2",
                "CPU3",
                "MEM1",
                "MEM2",
                "MEM3",
                "BARRIER",
                "NODE2_BIN",
            ]
            if k in env
        ),
    )
    return run(dc + ["--env-file", str(params)] + list(args))


def save(file, obj):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(
        obj + "\n"
        if isinstance(obj, str)
        else json.dumps(obj, indent=2, ensure_ascii=False) + "\n"
    )


def require(value, why):
    if not value:
        raise AssertionError(why)


def until(fn, why, timeout=55):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        result = fn()
        if result:
            return result
        time.sleep(1)
    raise TimeoutError(why)


def services(n):
    return [f"{p}{i}" for i in range(1, n + 1) for p in ("pool", "node", "runtime")]


def ids():
    return dict(
        line.split()
        for line in run(
            docker
            + [
                "ps",
                "-a",
                "--filter",
                "label=com.docker.compose.project=" + cfg["PROJECT"],
                "--format",
                '{{.Label "com.docker.compose.service"}} {{.ID}}',
            ]
        ).splitlines()
    )


def logs(service):
    return run(docker + ["logs", ids()[service]], stderr=sp.STDOUT)


def inspect():
    containers = json.loads(run(docker + ["inspect", *ids().values()]))
    state = {}
    for x in containers:
        service = x["Config"]["Labels"]["com.docker.compose.service"]
        net = next(iter(x["NetworkSettings"]["Networks"].values()))
        state[service] = dict(
            ip=net["IPAddress"],
            network=x["HostConfig"]["NetworkMode"],
            namespace=x["NetworkSettings"]["SandboxKey"],
            status=x["State"]["Status"],
            health=x["State"].get("Health", {}).get("Status"),
            image=x["Image"],
            id=x["Id"],
            restarts=x["RestartCount"],
            nanoCPUs=x["HostConfig"]["NanoCpus"],
            memory=x["HostConfig"]["Memory"],
            mounts={m["Destination"]: m.get("Name", m["Source"]) for m in x["Mounts"]},
        )
    return state


def secret(path, values):
    if not path.exists():
        with open(path, "x", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
            for key, value in values.items():
                print(key + "=" + value, file=f)


def setup():
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    save(
        OUT / "environment.txt",
        "\n".join(
            [
                run(["uname", "-a"]),
                run(["go", "version"]),
                run(docker + ["version"]),
                run(docker + ["compose", "version"]),
                run(
                    docker
                    + [
                        "info",
                        "--format",
                        "cgroup={{.CgroupVersion}} driver={{.CgroupDriver}} cpus={{.NCPU}} mem={{.MemTotal}}",
                    ]
                ),
            ]
        ),
    )
    require(
        run(docker + ["info", "--format", "{{.CgroupVersion}}"]) == "2",
        "cgroup v2 required",
    )
    with (OUT / "build.log").open("w") as f:
        sp.run(
            ["bash", str(HERE / "build.sh")],
            env=env,
            stdout=f,
            stderr=sp.STDOUT,
            check=True,
        )
    secret(
        WORK / "minio.env",
        {
            "MINIO_ROOT_USER": "yunhedocker",
            "MINIO_ROOT_PASSWORD": secrets.token_hex(24),
        },
    )
    keys = dict(
        line.split("=", 1) for line in (WORK / "minio.env").read_text().splitlines()
    )
    secret(
        WORK / "pool.env",
        {
            "MINIO_ACCESS_KEY": keys["MINIO_ROOT_USER"],
            "MINIO_SECRET_KEY": keys["MINIO_ROOT_PASSWORD"],
        },
    )
    env.update(
        dict(
            line.split("=", 1) for line in (WORK / "pool.env").read_text().splitlines()
        )
    )
    for i in range(1, 4):
        port = cfg["ACTOR_PORT"]
        save(
            WORK / f"node{i}.json",
            dict(
                node_id=f"node{i}",
                actor=dict(
                    provider="protoactor",
                    listen="0.0.0.0:" + port,
                    advertise_addr=f"node{i}:" + port,
                ),
                discovery=dict(
                    mode="auto",
                    seed_nodes=["node1:" + port],
                    sync_interval_ms=5000,
                    offline_timeout_ms=10000,
                ),
                resource=dict(broadcast_interval_ms=1000, expire_timeout_ms=3000),
                scheduling=dict(
                    cpu_threshold=0.1,
                    memory_threshold=0.1,
                    max_hops=0,
                    remote_dispatch_timeout_ms=500,
                ),
            ),
        )
        save(
            WORK / f"pool{i}.json",
            dict(
                endpoint="minio:9000",
                use_tls=False,
                bucket=cfg["BUCKET"],
                prefix=cfg["PREFIX"],
                ttl_seconds=int(cfg["TTL"]),
                cleanup_enabled=i == 1,
                scan_interval_seconds=int(cfg["SCAN"]),
                delete_grace_seconds=int(cfg["GRACE"]),
                event_ack_timeout_ms=int(cfg["ACK_MS"]),
            ),
        )
    for path in [*WORK.glob("*.json"), HERE / "cluster.env", HERE / "compose.yaml"]:
        shutil.copy(path, OUT)
    compose("up", "-d", "--wait", "minio")
    env["TEST_MINIO"] = inspect()["minio"]["ip"] + ":9000"
    run([WORK / "objects"])
    save(
        OUT / "minio-version.txt",
        compose("exec", "-T", "minio", "/bin/minio", "--version"),
    )


def start(n, limited=False, barrier=False):
    env.update(
        CPU1=cfg["LIMITED"] if limited else cfg["CPU1"],
        BARRIER=str(int(barrier)),
        NODE2_BIN="runtime-acceptance" if barrier else "business-runtime",
    )
    compose(
        "up",
        "-d",
        "--wait",
        "--wait-timeout",
        "90",
        *[f"runtime{i}" for i in range(1, n + 1)],
    )


def main():
    action = sys.argv[1]
    if action == "down":
        print(compose("down", "--remove-orphans"))
        return
    print("Evidence:", OUT, flush=True)
    setup()
    if action == "up":
        start(3)
        save(OUT / "startup.json", inspect())
        print(compose("ps"))
    elif action == "test":
        from verify import suite

        suite()


if __name__ == "__main__":
    sys.modules["lab"] = sys.modules[__name__]
    main()
