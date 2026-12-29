set -euo pipefail
source "$(dirname "$0")/env.sh"
cd "$W/business"
out=$D/4/v22
if [[ -s $out/samples.csv ]]; then
  timeout -k 1 299 go run ./scripts/v22kafka/audit 2>"$out/topics.log" | python3 "$H/select_records.py" "$out"
  V22_RESULTS=$out timeout -k 1 299 python3 scripts/v22kafka/verify.py >"$out/verification.log"
fi
python3 -c "from observe import *;print(compose('stop',*apps,'kafka'))"
rc=0
timeout -k 1 299 python3 -u "$H/compare.py" v21 >"$D/4/v21.log" 2>&1 || rc=$?
echo "$rc" >"$D/4/v21.exit"
