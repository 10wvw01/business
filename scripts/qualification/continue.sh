set -euo pipefail
source "$(dirname "$0")/env.sh"
cd "$W/business"
while [[ ! -e $D/1/release.status ]];do sleep 5;done
date -Is
timeout -k 1s 299s python3 "$H/normal.py" >"$D/1/normal.log" 2>&1
go run ./scripts/v22kafka/audit >"$D/1/records.jsonl" 2>"$D/1/topics.log"
"$W/drive" lag >"$D/1/lag.log"
sha256sum -c build/SHA256SUMS >"$D/1/artifacts.log"
echo "phase1 done $(date -Is)"
timeout -k 1s 299s python3 "$H/capacity.py" >"$D/2/capacity.log" 2>&1
timeout -k 1s 299s python3 "$H/large.py" >"$D/2/large.log" 2>&1
echo 'SKIPPED 1h 8h 24h due to 300s rule'
EXTEND_CALLBACK=1 timeout -k 1s 299s python3 "$H/large.py" >"$D/2/extended.log" 2>&1
bash "$H/next.sh"
