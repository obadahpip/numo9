#!/usr/bin/env bash
# Run the four S-05-T11 scale scenarios and keep k6's JSON summaries (input of the nightly trend,
# S-05-T13).
#
#   BASE_URL=https://staging… PASSWORD=… tests/perf/run-scale.sh [OUT_DIR]
#
# Exit status: non-zero when any scenario missed a threshold (k6 exits 99), after running all.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
out="${1:-$here/results/$(date -u +%Y-%m-%dT%H%M)}"
k6="${K6_CMD:-k6}"
mkdir -p "$out"
status=0
for scenario in reports directory dashboard concurrency; do
  echo "== scale-$scenario"
  # shellcheck disable=SC2086
  if ! $k6 run --quiet --summary-export "$out/scale-$scenario.json" "$here/scale-$scenario.js"; then
    status=1
  fi
done
echo "run-scale: summaries in $out (status $status)"
exit "$status"
