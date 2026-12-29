set -euo pipefail
base=$W/legacy
mkdir -p "$base"
while read -r repo sha;do
 mkdir -p "$base/$repo"
 git -C "$ROOT/$repo" archive "$sha" | tar -xC "$base/$repo"
 echo "$repo $sha"
done <<'REV'
node-scheduler 91dc48992038cefa1a8e9d9b60f0acc71fcb47c3
data-pool 6385b1219db01516939e5bb2d212bf41c21603c8
business 0b3b1b1e4311ccebb8e261498eb6e89f999713ca
REV
cd "$base/business"
go mod edit -replace github.com/10wvw01/node-scheduler=../node-scheduler -replace github.com/10wvw01/node-scheduler/common=../node-scheduler/common -replace github.com/10wvw01/data-pool=../data-pool
go mod tidy
bash scripts/build.sh all
cmp build/app.json "$W/business/build/app.json"
cp build/SHA256SUMS "$D/4/SHA256SUMS-v21"
python3 - <<'PY'
import runpy
libs=[('/usr/bin/busybox','bin/busybox'),('/lib64/ld-linux-x86-64.so.2','lib64/ld-linux-x86-64.so.2'),('/lib/x86_64-linux-gnu/libc.so.6','lib/x86_64-linux-gnu/libc.so.6')]
runpy.run_path('scripts/pack-images.py')['pack']('yunhe-legacy:qualification',libs+[('build/'+n,'opt/pheromone/'+n) for n in ['business-runtime','data-pool','node-scheduler']],['/opt/pheromone/node-scheduler'])
PY
docker load -i build/yunhe-legacy.tar
mkdir -p build/so
cp build/libvoicetask.so build/so/
