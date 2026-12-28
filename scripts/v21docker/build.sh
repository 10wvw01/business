#!/bin/bash
set -euo pipefail
base=$PWD
work=$base/build/v21docker
mkdir -p "$work"
out=${OUT:?}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
export GOTOOLCHAIN=local GOPRIVATE=github.com/10wvw01 GOPROXY=${DOCKER_TEST_GOPROXY:-https://proxy.golang.org,direct}
export GOWORK=off
test "$(go env GOVERSION)" = go1.24.13
while read -r repo sha; do
  if [[ "$repo" == business ]]; then
    # A published harness changes HEAD. Keep the application pinned to the tested tree.
    git merge-base --is-ancestor "$sha" HEAD
    git diff --quiet "$sha" HEAD -- . ':(exclude)scripts/v21docker/**' ':(exclude)test-results/v2.1-docker/**' ||
      { echo "Unexpected business source changes" >&2; exit 1; }
  else
    test "$(git -C "../$repo" rev-parse HEAD)" = "$sha" || { echo "Unexpected $repo revision" >&2; exit 1; }
  fi
  mkdir "$scratch/$repo"
  git -C "../$repo" archive "$sha" | tar -xC "$scratch/$repo"
  echo "$repo $sha"
done <<'PINS'
node-scheduler 91dc48992038cefa1a8e9d9b60f0acc71fcb47c3
data-pool 6385b1219db01516939e5bb2d212bf41c21603c8
business 0b3b1b1e4311ccebb8e261498eb6e89f999713ca
PINS
cd "$scratch"
unset GOWORK
go work init ./node-scheduler ./node-scheduler/common ./data-pool ./business
export GOWORK=$scratch/go.work
cd business
RUNTIME_TAGS='' bash scripts/build.sh all
go build -tags acceptance -o build/runtime-acceptance ./cmd/business-runtime
go build -o "$work/objects" "$base/scripts/v21docker/objects.go"
mkdir -p ../node-scheduler/dockerproof
cp "$base/scripts/v21docker/wire.go.in" ../node-scheduler/dockerproof/main.go
go build -o "$work/wire" ../node-scheduler/dockerproof
mkdir -p "$work/so"
for so in build/*.so;do cp "$so" "$work/so/.new"; mv "$work/so/.new" "$work/so/${so##*/}";done
cp build/app.json "$work"
sha256sum build/{business-runtime,runtime-acceptance,data-pool,node-scheduler,app.json,*.so} >"$out/SHA256SUMS"
go list -m github.com/asynkron/protoactor-go
minio=${MINIO_BIN:-$(command -v minio || true)}
if [[ -z "$minio" && -x "$work/minio" ]];then minio=$work/minio;fi
if [[ -z "$minio" ]];then
  export GOWORK=off
  version=v0.0.0-20250422221226-0d7408fc9969
  go mod download github.com/minio/minio@"$version"
  minio=$work/minio
  (cd "$(go env GOMODCACHE)/github.com/minio/minio@$version" && go build -p 3 -o "$minio" .)
fi
sha256sum "$minio" >> "$out/SHA256SUMS"
python3 - "$minio" <<'PY'
import runpy,sys
pack=runpy.run_path('scripts/pack-images.py')['pack']
libs=[('/usr/bin/busybox','bin/busybox'),('/lib64/ld-linux-x86-64.so.2','lib64/ld-linux-x86-64.so.2'),('/lib/x86_64-linux-gnu/libc.so.6','lib/x86_64-linux-gnu/libc.so.6')]
pack('yunhe-docker:0b3b1b1',libs+[('build/'+name,'opt/pheromone/'+name) for name in ['business-runtime','runtime-acceptance','node-scheduler','data-pool']],['/opt/pheromone/node-scheduler'])
pack('yunhe-minio:0d7408f',libs+[(sys.argv[1],'bin/minio')],['/bin/minio'])
PY
for img in yunhe-docker yunhe-minio;do
  if docker info >/dev/null 2>&1; then docker load -i build/$img.tar;else sudo -n docker load -i build/$img.tar;fi
done
