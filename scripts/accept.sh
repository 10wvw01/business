#!/bin/bash
# Dedicated single-node test environment only. Faults stop and restart test pods.
set -euo pipefail
root=build/ack-e2e
mkdir -p "$root"
make deploy
OUT="$root/performance" python3 tests/e2e/e2e.py
cat "$root/performance/latency.csv" | grep 'e2e,'
sleep 34
sudo k3s kubectl -n pheromone-v100 logs deploy/pool --tail=2 | tee "$root/performance/reclamation.log"
for item in faults resolve queue_full; do
  name=${item%_full}
  sudo env OUT="$root/$name" /usr/bin/python3 tests/e2e/$item.py | tee "$root/$name.log"
done
OUT="$root/soak" python3 tests/e2e/soak.py > "$root/memory.csv"
for mode in test race; do
  flags=()
  if [[ $mode == race ]]; then flags=(-race); fi
  {
    for mod in node-scheduler node-scheduler/common data-pool business; do
      dir=$(go list -m -f '{{.Dir}}' github.com/10wvw01/$mod)
      (cd "$dir" && go test -count=1 -v "${flags[@]}" ./...)
    done
  } | tee "$root/go-$mode.log" | grep -E '^(ok|FAIL|--- FAIL)'
done
RESULTS="$root" python3 tests/e2e/verify.py
