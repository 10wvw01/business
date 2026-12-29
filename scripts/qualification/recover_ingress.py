"""Record a separate recovery window after the last fault probe."""

from observe import *

out = D / "3/recovery"
out.mkdir(exist_ok=True)
since = int(max((D / "3").glob("gap[0-9]*")).name[3:])
lag(out)
print(compose("start", "runtime1"))
time.sleep(20)
snap(out, apps, since)
lag(out)
