#!/bin/bash
# Run inside an isolated Linux cgroup and private /tmp.
set -euo pipefail
test ! -e /tmp/run
export IPC_DIR=$(mktemp -d) RUNTIME_ID=source APP_CONFIG_PATH="$PWD/build/app.json" DATA_POOL_CAPACITY=16777216
mkdir "$IPC_DIR/runtime"
pids=()
cleanup() {
  for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done
  wait || true
  for f in build/*.log; do tail -8 "$f"; done
}
trap cleanup EXIT
build/data-pool >build/pool.log 2>&1 & pids+=($!)
SO_DIR="$IPC_DIR/no-plugins" build/node-scheduler >build/node.log 2>&1 & pids+=($!)
SO_DIR="$PWD/build" build/business-runtime >build/source.log 2>&1 & pids+=($!)
echo 'smoke 100' > "$IPC_DIR/input"
mv "$IPC_DIR/input" /tmp/run
for i in {1..300}; do
  if grep -q end_round=smoke build/source.log; then break; fi
  sleep .1
done
sleep 1
test "$(grep -c 'metric=e2e ' build/source.log)" = 100
test "$(grep -c 'state=SUCCEEDED reason=' build/node.log)" = 100
test "$(grep -c 'result=<nil>' build/node.log)" = 100
test "$(grep -c 'metric=get ' build/source.log)" = 300
test "$(grep -c 'ack=true' build/pool.log)" = 200
if grep -Eq 'metric=(get|put) |so=' build/node.log; then exit 1; fi
echo '100 sessions verified'
