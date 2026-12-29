"""Report per-key evidence independently of the harness return code."""

from observe import *

out = D / "3"
rows = []
for path in sorted(out.glob("*[0-9]")):
    if not (path / "ps.log").exists():
        continue
    runtimes = "\n".join(f.read_text() for f in path.glob("runtime?.log"))
    nodes = "\n".join(f.read_text() for f in path.glob("node?.log"))
    for rec in (path / "producer.log").read_text().splitlines():
        key, node, raw, wire, start, ack, err = rec.split(maxsplit=6)
        inputs = re.findall('stored key="' + key + r'" .*?ref=yunhe-v22/(\S+)', runtimes)
        tasks = [
            t
            for obj in set(inputs)
            for t in re.findall(r"point=T03 .*?task=(\S+) input=" + obj + r" ", nodes)
        ]
        states = [
            s for t in tasks for s in re.findall(r"point=T18 .*?task=" + t + r" state=(\S+)", nodes)
        ]
        callbacks = re.findall(
            r'callback_complete payload=.*?"SessionID":"' + key + r'".*?at_unix_ns=(\d+)', runtimes
        )
        rows.append(
            dict(
                scenario=re.sub("[0-9]+$", "", path.name),
                session=key,
                ack=err == "<nil>",
                first_objects=len(set(inputs)),
                tasks=len(tasks),
                states=" ".join(states),
                exec_reads=len(re.findall("point=T11 .*session=" + key + " ", runtimes)),
                callbacks=len(callbacks),
                first_ms=(min(map(int, callbacks)) - int(start)) / 1e6 if callbacks else "",
                task_ids=" ".join(tasks),
            )
        )
table(out / "outcomes.csv", rows)
