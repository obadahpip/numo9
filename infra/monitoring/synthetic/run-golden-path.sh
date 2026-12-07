#!/usr/bin/env bash
# Synthetic golden-path monitor (S-04-T11): run the Playwright journey once and publish the result
# for Prometheus through node_exporter's textfile collector. Started every 5 minutes by
# numo9-synthetic.timer.
#
#   run-golden-path.sh            # uses SYNTHETIC_CMD (default: the pinned Playwright image)
#
# Writes $TEXTFILE_DIR/numo9_synthetic.prom atomically:
#   numo9_synthetic_success{check="golden-path"}                 1 | 0
#   numo9_synthetic_duration_seconds{check="golden-path"}        wall time of the run
#   numo9_synthetic_last_run_timestamp_seconds{check="golden-path"}  when it finished
# Alert NUMO9SyntheticGoldenPathFailing fires on 0 for 10 min, or when no run is recorded for
# 15 min (the timer itself stopped). Exit status = the journey's (for systemd's own logs).
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../../.." && pwd)"
textfile_dir="${TEXTFILE_DIR:-/var/lib/docker/volumes/numo9-node-textfile/_data}"
check="golden-path"
playwright_image="${SYNTHETIC_IMAGE:-mcr.microsoft.com/playwright:v1.64.1-noble}"
default_cmd="docker run --rm --ipc=host --env-file ${SYNTHETIC_ENV_FILE:-$repo/.env.synthetic}
  -v $repo/frontend:/work -w /work $playwright_image
  npx playwright test -c playwright.synthetic.config.ts"
cmd="${SYNTHETIC_CMD:-$default_cmd}"

started="$(date +%s.%N)"
# shellcheck disable=SC2086 # the command is a word list by design
timeout "${SYNTHETIC_TIMEOUT:-240}" $cmd
status=$?
finished="$(date +%s.%N)"

success=0
if [[ $status -eq 0 ]]; then
  success=1
fi
duration="$(awk -v a="$started" -v b="$finished" 'BEGIN { printf "%.3f", b - a }')"

mkdir -p "$textfile_dir"
tmp="$(mktemp "$textfile_dir/.numo9_synthetic.XXXXXX")"
cat > "$tmp" <<METRICS
# HELP numo9_synthetic_success 1 when the synthetic journey passed on its last run.
# TYPE numo9_synthetic_success gauge
numo9_synthetic_success{check="$check"} $success
# HELP numo9_synthetic_duration_seconds Wall time of the last synthetic run.
# TYPE numo9_synthetic_duration_seconds gauge
numo9_synthetic_duration_seconds{check="$check"} $duration
# HELP numo9_synthetic_last_run_timestamp_seconds When the last synthetic run finished.
# TYPE numo9_synthetic_last_run_timestamp_seconds gauge
numo9_synthetic_last_run_timestamp_seconds{check="$check"} ${finished%.*}
METRICS
chmod 0644 "$tmp"
mv "$tmp" "$textfile_dir/numo9_synthetic.prom"
echo "synthetic: $check success=$success duration=${duration}s"
exit "$status"
