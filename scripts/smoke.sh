#!/bin/bash
# Dedicated Linux test host with systemd, cgroup v2 and sudo.
set -euo pipefail
ipc=$(mktemp -d "$PWD/build/ipc.XXXXXX")
mkdir "$ipc/runtime"
prefix="pool-test-${ipc##*.}"
units=()
cleanup() {
  for unit in "${units[@]}"; do sudo systemctl stop "$unit" || true; done
  wait || true
  grep -E 'state=(REJECTED|FAILED)|reason=.+ decision|timeout session|error=' build/{node,source}.log | tail -12 || true
  for f in build/{node,source,pool}.log; do tail -8 "$f"; done
  rm -rf -- "$ipc"
}
trap cleanup EXIT
start() {
  local name=$1 cpu=$2 mem=$3 so=$4
  shift 4
  units+=("$prefix-$name")
  sudo systemd-run --unit="$prefix-$name" --wait --pipe --collect --working-directory="$PWD" --uid="$(id -u)" \
    -p PrivateTmp=yes -p CPUQuota="$cpu" -p MemoryMax="$mem" \
    --setenv=RUNTIME_ID=source --setenv=IPC_DIR="$ipc" --setenv=APP_CONFIG_PATH="$PWD/build/app.json" \
    --setenv=SO_DIR="$so" --setenv=DATA_POOL_CAPACITY=16777216 "$@" >"build/$name.log" 2>&1 &
}
start pool 100% 896M "$ipc/no-plugins" "$PWD/build/data-pool"
start node 100% 512M "$ipc/no-plugins" "$PWD/build/node-scheduler"
start source 200% 512M "$PWD/build" /bin/bash -c 'echo "smoke 100" >/tmp/run; exec ./build/business-runtime'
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
