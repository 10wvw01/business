#!/bin/bash
set -euo pipefail
export CGO_ENABLED=1
test "$(go env GOVERSION)" = go1.24.13
mkdir -p build
go build -tags "${RUNTIME_TAGS:-}" -o build/business-runtime ./cmd/business-runtime
go build -buildmode=plugin -o build/libvoicetask.so ./example/plugin
CHECK_SO="$PWD/build/libvoicetask.so" go test -count=1 ./tests/integration
if [[ ${1:-} == all ]]; then
  node=$(go list -m -f '{{.Dir}}' github.com/10wvw01/node-scheduler)
  install -m 0644 "$node/config/app.json" build/app.json
  for name in data-pool node-scheduler; do
    go build -tags "${RUNTIME_TAGS:-}" -o "build/$name" "github.com/10wvw01/$name/cmd/$name"
  done
  go list -m -json all > build/modules.json
  git rev-parse --verify HEAD > build/business.sha 2>/dev/null || echo uncommitted > build/business.sha
  sha256sum build/{business-runtime,libvoicetask.so,data-pool,node-scheduler,app.json} > build/SHA256SUMS
fi
