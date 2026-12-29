"""Return the isolated lab to regular Kafka images and check both paths."""

from observe import *
from faults import success

out = D / "4" / "restored"
out.mkdir(exist_ok=True)
print(compose("up", "-d", "kafka", "minio"))
time.sleep(20)
print(compose("up", "-d", "--force-recreate", "--wait", "--wait-timeout", "120", *apps))
time.sleep(30)
try:
    success(1, "final")
    success(2, "local")
finally:
    time.sleep(2)
    snap(out, apps)
    stats(out)
    lag(out)
    write_config(out)
