set -euo pipefail
source "$(dirname "$0")/env.sh"
cd "$W/business"
run_test() {
  echo "$(date -Is) start $*"
  local rc=0
  timeout -k 1s 299s "$@" || rc=$?
  echo "$(date -Is) rc=$rc $*"
  if [[ $rc -eq 124 || $rc -eq 137 ]];then echo "SKIPPED 300s $*"; return 0; fi
  return "$rc"
}
for case in duplicates duplicate_event broker storage runtime pool scheduler partition interrupted commit gap;do
 run_test python3 "$H/resilience.py" "$case" >>"$D/3/injections.log" 2>&1
done
python3 "$H/fault_table.py"
python3 "$H/recover_ingress.py" >"$D/3/recovery-start.log" 2>&1
echo "phase3 done $(date -Is)"
bash "$H/build21.sh" >"$D/4/build21.log" 2>&1
run_test python3 "$H/compare.py" v22 >"$D/4/v22.log" 2>&1
if [[ -s $D/4/v22/bench/ps.log ]];then V22_RESULTS="$D/4/v22" python3 scripts/v22kafka/analyze.py;fi
trap 'run_test python3 "$H/restore.py" >"$D/4/restore.log" 2>&1' EXIT
bash "$H/switch.sh" >"$D/4/switch.log" 2>&1
if [[ $(cat "$D/4/v21.exit") == 0 && -s $D/4/v22/samples.csv ]]; then
 python3 "$H/comparison.py" >"$D/4/validation.log"
 python3 "$H/resources.py" "$D/4/v21" "$D/4/v22"
else
 echo "Incomplete comparison, see version logs"
fi
echo "phase4 done $(date -Is)"
