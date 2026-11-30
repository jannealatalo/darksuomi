#!/usr/bin/env bash
# The nightly scrape job's shell (defaults.run.shell in nightly-scrape.yml):
# runs a step's script the way GitHub's own bash shell does, and when it
# fails, notes the script and its last error line in
# $RUNNER_TEMP/failed-steps.tsv for scraper_health.py to report.
#
# With "--try COMMAND..." it runs one command and notes a failure without
# failing (for loops over several scrapers in one step).

note_failure() {  # what, log file
  local reason
  reason=$(grep -aE '✗|Error|error:|Exception|refused|Forbidden' "$2" | grep -v '^##\[' | tail -1 | cut -c1-240)
  printf '%s\t%s\n' "$1" "${reason:-exited with an error}" >> "$RUNNER_TEMP/failed-steps.tsv"
}

log=$(mktemp)
if [ "$1" = "--try" ]; then
  shift
  "$@" 2>&1 | tee "$log"
  status=${PIPESTATUS[0]}
  if [ "$status" -ne 0 ]; then
    echo "::warning::$* failed"
    note_failure "$(basename "${@: -1}")" "$log"
  fi
  exit 0
fi

script="$1"
bash --noprofile --norc -eo pipefail "$script" 2>&1 | tee "$log"
status=${PIPESTATUS[0]}
if [ "$status" -ne 0 ]; then
  what=$(grep -m1 -oE 'python3? [^ "]+' "$script" | sed -E 's/^python3? //')
  note_failure "${what:-step $GITHUB_ACTION}" "$log"
fi
exit "$status"
