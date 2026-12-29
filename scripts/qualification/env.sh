# Source from this repository after configuring Docker access and Go 1.24.13.
export H="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export ROOT="$(cd "$H/../../.." && pwd)"
export D="$ROOT/business/test-results/v2.2/qualification"
export W="$ROOT/business/build/qualification"
export V22_RESULTS=$D/1
export PYTHONPATH="$H:$W/business/scripts/v22kafka"
export GOWORK=off GOTOOLCHAIN=local GOCACHE="$W/cache" PYTHONUNBUFFERED=1
