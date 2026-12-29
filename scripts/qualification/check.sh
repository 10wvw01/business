set -euo pipefail
cd "$W"
for m in node-scheduler/common data-pool node-scheduler business;do
 (cd "$m"; set -x; go version; go mod tidy -diff; go mod verify; go test -count=1 ./...; go vet ./...; go test -race -count=1 ./...) >"$D/1/${m##*/}.log" 2>&1
 echo "$m PASS"
done
