#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-pr}"
REPORT_DIR="${ROOT_DIR}/logs/quality-gate"
CLOSED_LOOP_REPORT_DIR="${CLOSED_LOOP_ACCEPTANCE_OUTPUT_DIR:-${ROOT_DIR}/logs/closed-loop-acceptance}"
CLOSED_LOOP_MANIFEST=""

usage() {
  cat <<'USAGE'
Usage: scripts/quality-gate.sh <target>

Targets:
  backend      Run DISys Maven tests.
  frontend     Run frontend PR quality gate.
  detection    Run Detection Server pytest gate.
  simulator    Run virtual dock simulator quality gate.
  integration  Run cross-repository contract preflight.
  pr           Run backend, frontend, detection, and simulator gates.
  release      Run pr gate, integration preflight, and write release reports.
USAGE
}

run_backend() {
  (cd "${ROOT_DIR}/DISys/source/backend_service" && mvn test -pl sample -am)
}

run_frontend() {
  local mode="${1:-pr}"
  (
    cd "${ROOT_DIR}/DroneCloudSystem-web"
    npm ci
    npm run quality:pr
    if [ "${mode}" = "release" ]; then
      npm run test:e2e
      npm run test:e2e
    fi
  )
}

assert_release_inputs() {
  if [ "${RUN_FRONTEND_E2E:-}" != "true" ]; then
    echo "Release gate requires RUN_FRONTEND_E2E=true; skipped P0/P1 E2E is not releasable" >&2
    return 1
  fi
  if [ -z "${CLOSED_LOOP_ACCEPTANCE_MANIFEST:-}" ]; then
    echo "Release gate requires CLOSED_LOOP_ACCEPTANCE_MANIFEST pointing to real P0-P5 evidence" >&2
    return 1
  fi
  if [ ! -f "${CLOSED_LOOP_ACCEPTANCE_MANIFEST}" ]; then
    echo "Closed-loop acceptance manifest does not exist: ${CLOSED_LOOP_ACCEPTANCE_MANIFEST}" >&2
    return 1
  fi
  CLOSED_LOOP_MANIFEST="$(cd "$(dirname "${CLOSED_LOOP_ACCEPTANCE_MANIFEST}")" && pwd)/$(basename "${CLOSED_LOOP_ACCEPTANCE_MANIFEST}")"
}

run_closed_loop_acceptance() {
  "${ACCEPTANCE_PYTHON:-python}" "${ROOT_DIR}/scripts/run-closed-loop-acceptance.py" \
    --manifest "${CLOSED_LOOP_MANIFEST}" \
    --output-dir "${CLOSED_LOOP_REPORT_DIR}"
}

run_detection() {
  (
    cd "${ROOT_DIR}/DroneCloudSystem_detection-server"
    python -m pip install -r requirements.txt
    python -m pytest tests -q -m "not gpu and not external"
  )
}

run_simulator() {
  local mode="${1:-pr}"
  local script="quality:pr"
  if [ "${mode}" = "release" ]; then
    script="quality:release"
  fi

  (
    cd "${ROOT_DIR}/DroneCloudSystem_virtual-dock-simulator"
    npm ci
    npm run "${script}"
  )
}

run_integration() {
  local missing=0
  local required_paths=(
    "DISys/source/backend_service"
    "DroneCloudSystem-web/package.json"
    "DroneCloudSystem_detection-server/tests"
    "DroneCloudSystem_virtual-dock-simulator/package.json"
    "docs/qa/RELEASE-GATE.md"
    "scripts/run-closed-loop-acceptance.py"
    "scripts/tests/test_closed_loop_acceptance.py"
    "scripts/tests/test_ai_closed_loop_contracts.py"
  )

  for path in "${required_paths[@]}"; do
    if [ ! -e "${ROOT_DIR}/${path}" ]; then
      echo "Missing required integration gate path: ${path}" >&2
      missing=1
    fi
  done

  if [ "${missing}" -ne 0 ]; then
    return 1
  fi

  python -m unittest discover \
    -s "${ROOT_DIR}/scripts/tests" -p "test_*.py" -v

  echo "Cross-repository contract preflight passed."
  echo "Full Docker Compose smoke can be added once CI has service credentials and EMQX strategy."
}

write_release_report() {
  mkdir -p "${REPORT_DIR}"
  local commit
  commit="$(git -C "${ROOT_DIR}" rev-parse --short HEAD 2>/dev/null || echo unknown)"
  local timestamp
  timestamp="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"

  cat > "${REPORT_DIR}/release-test-report.md" <<REPORT
# Release Test Report

- Commit: ${commit}
- Generated at: ${timestamp}
- Gate: scripts/quality-gate.sh release
- Result: passed
- Frontend E2E consecutive runs: 2
- Closed-loop acceptance: passed
- Closed-loop manifest: ${CLOSED_LOOP_MANIFEST}
- Closed-loop report directory: ${CLOSED_LOOP_REPORT_DIR}
- Automated P0/P1 blockers: 0

See docs/qa/RELEASE-GATE.md for the required release criteria.
REPORT

  cat > "${REPORT_DIR}/release-test-report.json" <<REPORT
{
  "commit": "${commit}",
  "generatedAt": "${timestamp}",
  "gate": "scripts/quality-gate.sh release",
  "result": "passed",
  "frontendE2eConsecutiveRuns": 2,
  "closedLoopAcceptance": "passed",
  "closedLoopManifest": "${CLOSED_LOOP_MANIFEST}",
  "closedLoopReportDirectory": "${CLOSED_LOOP_REPORT_DIR}",
  "automatedBlockers": { "P0": 0, "P1": 0 }
}
REPORT
}

run_pr() {
  run_backend
  run_frontend
  run_detection
  run_simulator
}

run_release() {
  assert_release_inputs
  run_backend
  run_frontend release
  run_detection
  run_simulator release
  run_integration
  run_closed_loop_acceptance
  write_release_report
}

case "${TARGET}" in
  backend) run_backend ;;
  frontend) run_frontend ;;
  detection) run_detection ;;
  simulator) run_simulator ;;
  integration) run_integration ;;
  pr) run_pr ;;
  release) run_release ;;
  -h|--help|help)
    usage
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
