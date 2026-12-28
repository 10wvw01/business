#!/bin/bash
set -euo pipefail
read -r -a kubectl_cmd <<< "${KUBECTL:-sudo k3s kubectl}"
python3 scripts/v21/deploy.py "${MODE:-local}" | "${kubectl_cmd[@]}" apply -f -
"${kubectl_cmd[@]}" -n "${NAMESPACE:-yunhe-v21}" wait --for=condition=Ready pod --all --timeout=90s
