"""Supplementary large-record test on one dedicated topic. Restore the runtime afterwards."""

from observe import *

tuned = os.getenv("EXTEND_CALLBACK") == "1"
out = D / "2" / ("extended" if tuned else "large")
out.mkdir(exist_ok=True)
topic = "qualified-extended" if tuned else "qualified-large"
print(
    compose(
        "exec",
        "-T",
        "kafka",
        "/opt/kafka/bin/kafka-topics.sh",
        "--bootstrap-server",
        "kafka:9092",
        "--create",
        "--if-not-exists",
        "--partitions",
        "1",
        "--replication-factor",
        "1",
        "--topic",
        topic,
        "--config",
        "max.message.bytes=20971520",
    )
)
override = out / "large.json"
override.write_text(
    json.dumps(
        {
            "services": {
                "runtime3": {
                    "environment": {"KAFKA_INPUT_TOPIC": topic, "KAFKA_INPUT_GROUP": topic}
                }
            }
        }
    )
)
since = int(time.time())
try:
    if tuned:
        config = json.loads(override.read_text())
        for service in ["node3", "runtime3"]:
            config["services"].setdefault(service, {}).setdefault("environment", {})[
                "MESSAGE_DISPATCH_TIMEOUT"
            ] = "5s"
        override.write_text(json.dumps(config))
    print(compose("-f", override, "up", "-d", "--wait", "runtime3"))
    os.environ["QUAL_TOPIC"] = topic
    time.sleep(5)
    for size in (1048576, 10485760):
        key = topic + str(size)
        p = producer(out)
        send(p, key, 3, size)
        close(p)
        time.sleep(12)
        stats(out)
        print(
            key,
            [
                line
                for line in docker("logs", "--since", since, name("runtime3")).splitlines()
                if key in line
            ],
        )
    snap(out, ["node3", "runtime3", "pool3"], since)
    print(
        compose(
            "exec",
            "-T",
            "kafka",
            "/opt/kafka/bin/kafka-consumer-groups.sh",
            "--bootstrap-server",
            "kafka:9092",
            "--describe",
            "--group",
            topic,
        )
    )
finally:
    print(compose("up", "-d", "--wait", "runtime3"))
