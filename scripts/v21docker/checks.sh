#!/bin/bash
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=$PWD
cd "$tmp"
unset GOWORK
go work init "$base"/{../node-scheduler/common,../node-scheduler,../data-pool,.}
export GOWORK=$tmp/go.work
mkdir -p "$OUT/checks"
rc=0
for mod in ../node-scheduler/common ../node-scheduler ../data-pool .; do
  cd "$base/$mod"
  name=$(basename "$PWD")
  for step in unit race vet; do
    case $step in
      unit) args=(test -v -count=1);;
      race) args=(test -race -count=1);;
      vet) args=(vet);;
    esac
    file="$OUT/checks/$name-$step.log"
    status=PASS
    go "${args[@]}" ./... >"$file" 2>&1 || status=FAIL
    if [[ $name-$step == data-pool-unit ]]; then
      grep -q -- '--- PASS: TestMinIO ' "$file" || status=FAIL
    fi
    echo "$name $step $status" | tee -a "$OUT/checks/results.txt"
    if [[ $status == FAIL ]]; then rc=1;fi
  done
done
exit "$rc"
