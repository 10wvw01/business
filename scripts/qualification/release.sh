set -euo pipefail
cd "$W/business"
out=$D/1
d=build/v22kafka
mkdir -p $d
while ! grep -q '^business PASS' "$out/check.log"; do sleep 3; done
go build -o $d/send ./scripts/v22kafka
go build -o $d/objects ./scripts/v21docker/objects.go
for flavor in acceptance regular;do
  mkdir -p "$out/$flavor"
  export RUNTIME_TAGS=acceptance
  if [[ $flavor == regular ]];then export RUNTIME_TAGS='';fi
  bash scripts/build.sh all
  python3 "$H/stack.py" pack
  docker image inspect yunhe-v22:kafka --format '{{.Id}}' >"$out/$flavor/image"
  docker tag yunhe-v22:kafka yunhe-qualification:$flavor
  cp build/{app.json,SHA256SUMS} "$out/$flavor"
  timeout -k 1s 299s python3 "$H/stack.py" test
  cp $d/{*.log,result.json,revisions.json,pool?.json,node?.json} "$out/$flavor/"
  if [[ $flavor == acceptance ]];then
    timeout -k 1s 299s python3 "$H/stack.py" faults >"$out/faults.log" 2>&1
  else
    timeout -k 1s 299s python3 "$H/stack.py" recover >"$out/recover.log" 2>&1
    timeout -k 1s 299s python3 "$H/stack.py" scenarios waves >"$out/waves.log" 2>&1
  fi
done
echo PASS >"$out/release.status"
