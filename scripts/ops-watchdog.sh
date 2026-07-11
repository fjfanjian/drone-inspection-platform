#!/usr/bin/env bash
set -uo pipefail

setting() {
  local name="$1"
  local default="$2"
  local value="${!name:-}"
  printf '%s' "${value:-$default}"
}

is_true() {
  case "${1,,}" in 1|true|yes|on) return 0 ;; *) return 1 ;; esac
}

fingerprint() {
  printf '%s' "${1,,}" | sha256sum | awk '{print $1}'
}

json_escape() {
  local value="$1"
  value=${value//\\/\\\\}
  value=${value//\"/\\\"}
  value=${value//$'\n'/ }
  value=${value//$'\r'/ }
  printf '%s' "$value"
}

probe_target() {
  local id="$1"
  local url="$2"
  if $test_mode; then
    local variable="OPS_TEST_${id}_RESULT"
    if [[ "${!variable:-success}" == "success" ]]; then
      PROBE_SUCCESS=true
      PROBE_ERROR=''
    else
      PROBE_SUCCESS=false
      local error_variable="OPS_TEST_${id}_ERROR"
      PROBE_ERROR="${!error_variable:-simulated ${id,,} failure}"
    fi
    return
  fi
  local output
  output=$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time "$timeout_seconds" "$url" 2>&1)
  local curl_status=$?
  if [[ $curl_status -eq 0 && "$output" =~ ^[23][0-9][0-9]$ ]]; then
    PROBE_SUCCESS=true
    PROBE_ERROR=''
  else
    PROBE_SUCCESS=false
    PROBE_ERROR=$([[ $curl_status -eq 0 ]] && printf 'HTTP status %s' "$output" || printf '%s' "$output")
  fi
}

send_notification() {
  local name="$1"
  local url="$2"
  local action="$3"
  local detail="$4"
  local title='线上入口故障'
  local status='故障'
  if [[ "$action" == 'RESOLVED' ]]; then title='服务已恢复'; status='正常'; fi
  local content="## ${title}\n\n> **监控节点**: ${node_name}\n> **服务**: ${name}\n> **地址**: \`${url}\`\n> **状态**: ${status}\n> **详情**: ${detail}"
  local body="{\"msgtype\":\"markdown\",\"markdown\":{\"content\":\"$(json_escape "$content")\"}}"
  if $dry_run; then
    printf 'OPS_WATCHDOG_DRY_RUN %s\n' "$body"
    return 0
  fi
  if [[ -z "$webhook" ]]; then
    printf 'OPS_WECHAT_WEBHOOK is required when a notification must be sent\n' >&2
    return 1
  fi
  local response
  response=$(curl --silent --show-error --max-time 10 -H 'Content-Type: application/json; charset=utf-8' -d "$body" "$webhook") || return 1
  [[ "$response" =~ \"errcode\"[[:space:]]*:[[:space:]]*0 ]]
}

health_url=$(setting OPS_DISYS_HEALTH_URL 'http://127.0.0.1:6789/health')
frontend_url=$(setting OPS_FRONTEND_URL 'http://127.0.0.1:3000/')
node_name=$(setting OPS_NODE_NAME "$(hostname)")
disys_name=$(setting OPS_DISYS_NAME 'DISys 后端')
frontend_name=$(setting OPS_FRONTEND_NAME '前端公网入口')
webhook=$(setting OPS_WECHAT_WEBHOOK '')
state_file=$(setting OPS_STATE_FILE "${TMPDIR:-/tmp}/dronecloud-ops-watchdog.state")
failure_threshold=$(setting OPS_FAILURE_THRESHOLD '2')
recovery_threshold=$(setting OPS_RECOVERY_THRESHOLD '2')
reminder_seconds=$(setting OPS_REMINDER_SECONDS "$(setting OPS_DEDUP_SECONDS '86400')")
reminder_enabled=false; is_true "$(setting OPS_REMINDER_ENABLED 'false')" && reminder_enabled=true
timeout_seconds=$(setting OPS_TIMEOUT_SECONDS '5')
dry_run=false; is_true "$(setting OPS_DRY_RUN 'false')" && dry_run=true
test_mode=false; is_true "$(setting OPS_TEST_MODE 'false')" && test_mode=true
no_failure_exit=false; is_true "$(setting OPS_NO_FAILURE_EXIT 'false')" && no_failure_exit=true
if $test_mode && ! $dry_run; then printf 'OPS_TEST_MODE requires OPS_DRY_RUN=true\n' >&2; exit 2; fi

declare -A statuses failures successes fingerprints notified_at
if [[ -f "$state_file" ]]; then
  while IFS='|' read -r id status failure_count success_count state_fingerprint state_notified_at; do
    [[ -z "$id" ]] && continue
    statuses[$id]="$status"
    failures[$id]="$failure_count"
    successes[$id]="$success_count"
    fingerprints[$id]="$state_fingerprint"
    notified_at[$id]="$state_notified_at"
  done < "$state_file"
fi

now=$(date +%s)
for target in "DISYS|$disys_name|$health_url" "FRONTEND|$frontend_name|$frontend_url"; do
  IFS='|' read -r id name url <<< "$target"
  statuses[$id]="${statuses[$id]:-UNKNOWN}"
  failures[$id]="${failures[$id]:-0}"
  successes[$id]="${successes[$id]:-0}"
  fingerprints[$id]="${fingerprints[$id]:-}"
  notified_at[$id]="${notified_at[$id]:-0}"
  previous_status="${statuses[$id]}"
  action='NONE'
  probe_target "$id" "$url"
  detail="$PROBE_ERROR"

  if $PROBE_SUCCESS; then
    failures[$id]=0
    successes[$id]=$((successes[$id] + 1))
    if [[ "$previous_status" == 'DOWN' && ${successes[$id]} -ge $recovery_threshold ]]; then
      statuses[$id]='HEALTHY'
      fingerprints[$id]=''
      action='RESOLVED'
      detail='连续健康探测通过，入口已恢复'
    elif [[ "$previous_status" != 'DOWN' ]]; then
      statuses[$id]='HEALTHY'
    fi
  else
    failures[$id]=$((failures[$id] + 1))
    successes[$id]=0
    current_fingerprint=$(fingerprint "$PROBE_ERROR")
    if [[ ${failures[$id]} -ge $failure_threshold ]]; then
      statuses[$id]='DOWN'
      if [[ "$previous_status" != 'DOWN' ]]; then
        action='OPENED'
      elif $reminder_enabled && [[ "${fingerprints[$id]}" != "$current_fingerprint" ]]; then
        action='UPDATED'
      elif $reminder_enabled && (( now - notified_at[$id] >= reminder_seconds )); then
        action='REMINDER'
      fi
      fingerprints[$id]="$current_fingerprint"
    elif [[ "$previous_status" != 'DOWN' ]]; then
      statuses[$id]='DEGRADED'
      fingerprints[$id]="$current_fingerprint"
    fi
  fi

  if [[ "$action" != 'NONE' ]] && send_notification "$name" "$url" "$action" "$detail"; then
    notified_at[$id]="$now"
  fi
done

mkdir -p "$(dirname "$state_file")"
temporary="${state_file}.tmp"
: > "$temporary"
for id in DISYS FRONTEND; do
  printf '%s|%s|%s|%s|%s|%s\n' "$id" "${statuses[$id]}" "${failures[$id]}" "${successes[$id]}" "${fingerprints[$id]}" "${notified_at[$id]}" >> "$temporary"
done
mv -f "$temporary" "$state_file"

if [[ "${statuses[DISYS]}" == 'DOWN' || "${statuses[FRONTEND]}" == 'DOWN' ]]; then
  $no_failure_exit || exit 1
fi
exit 0
