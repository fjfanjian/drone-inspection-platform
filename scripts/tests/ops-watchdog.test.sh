#!/usr/bin/env bash
set -euo pipefail

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
state_file="${TMPDIR:-/tmp}/ops-watchdog-test-$$.state"
trap 'rm -f "$state_file" "${state_file}.tmp"' EXIT
export OPS_STATE_FILE="$state_file"
export OPS_DRY_RUN=true OPS_TEST_MODE=true OPS_NO_FAILURE_EXIT=true
export OPS_FAILURE_THRESHOLD=2 OPS_RECOVERY_THRESHOLD=2 OPS_REMINDER_ENABLED=false
export OPS_NODE_NAME='测试监控节点'

run_watchdog() {
  OPS_TEST_DISYS_RESULT="$1" OPS_TEST_FRONTEND_RESULT="$2" bash "$script_dir/ops-watchdog.sh"
}

first_failure=$(run_watchdog fail success)
[[ "$first_failure" != *OPS_WATCHDOG_DRY_RUN* ]]
second_failure=$(run_watchdog fail success)
[[ "$second_failure" == *OPS_WATCHDOG_DRY_RUN* ]]
[[ "$second_failure" == *测试监控节点* ]]
grep -q '^DISYS|DOWN|2|0|' "$state_file"
duplicate=$(run_watchdog fail success)
[[ "$duplicate" != *OPS_WATCHDOG_DRY_RUN* ]]
changed=$(OPS_TEST_DISYS_ERROR='changed failure detail' run_watchdog fail success)
[[ "$changed" != *OPS_WATCHDOG_DRY_RUN* ]]
reminder=$(OPS_REMINDER_ENABLED=true OPS_REMINDER_SECONDS=0 run_watchdog fail success)
[[ "$reminder" == *OPS_WATCHDOG_DRY_RUN* ]]
first_recovery=$(run_watchdog success success)
[[ "$first_recovery" != *OPS_WATCHDOG_DRY_RUN* ]]
second_recovery=$(run_watchdog success success)
[[ "$second_recovery" == *服务已恢复* ]]
grep -q '^DISYS|HEALTHY|0|2||' "$state_file"
printf 'ops-watchdog.sh tests passed\n'
