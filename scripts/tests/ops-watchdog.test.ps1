$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path (Split-Path -Parent $PSScriptRoot) 'ops-watchdog.ps1'
$stateFile = Join-Path $env:TEMP "ops-watchdog-test-$PID.state"

function Assert-Contains([string]$Value, [string]$Expected) {
    if (-not $Value.Contains($Expected)) { throw "Expected output to contain: $Expected`n$Value" }
}

function Assert-Equals($Actual, $Expected, [string]$Label) {
    if ($Actual -ne $Expected) { throw "Expected $Label to be $Expected but was $Actual" }
}

function Invoke-TestRun([string]$Disys, [string]$Frontend) {
    $env:OPS_TEST_DISYS_RESULT = $Disys
    $env:OPS_TEST_FRONTEND_RESULT = $Frontend
    return (& powershell -NoProfile -ExecutionPolicy Bypass -File $scriptPath 2>&1 | Out-String)
}

try {
    $env:OPS_STATE_FILE = $stateFile
    $env:OPS_DRY_RUN = 'true'
    $env:OPS_TEST_MODE = 'true'
    $env:OPS_NO_FAILURE_EXIT = 'true'
    $env:OPS_FAILURE_THRESHOLD = '2'
    $env:OPS_RECOVERY_THRESHOLD = '2'
    $env:OPS_REMINDER_ENABLED = 'false'
    $env:OPS_NODE_NAME = '测试监控节点'

    $firstFailure = Invoke-TestRun 'fail' 'success'
    if ($firstFailure.Contains('OPS_WATCHDOG_DRY_RUN')) { throw 'First failure must not notify' }
    $secondFailure = Invoke-TestRun 'fail' 'success'
    Assert-Contains $secondFailure 'OPS_WATCHDOG_DRY_RUN'
    Assert-Contains $secondFailure '测试监控节点'
    $downState = ((Get-Content -LiteralPath $stateFile | Where-Object { $_.StartsWith('DISYS|') }) -split '\|')
    Assert-Equals $downState[1] 'DOWN' 'status after failures'
    Assert-Equals $downState[2] '2' 'failure count'
    $duplicate = Invoke-TestRun 'fail' 'success'
    if ($duplicate.Contains('OPS_WATCHDOG_DRY_RUN')) { throw 'Duplicate failure must be suppressed' }
    $env:OPS_TEST_DISYS_ERROR = 'changed failure detail'
    $changed = Invoke-TestRun 'fail' 'success'
    if ($changed.Contains('OPS_WATCHDOG_DRY_RUN')) { throw 'Changed failure must be suppressed while reminders are disabled' }
    $env:OPS_REMINDER_ENABLED = 'true'
    $env:OPS_REMINDER_SECONDS = '0'
    $reminder = Invoke-TestRun 'fail' 'success'
    Assert-Contains $reminder 'OPS_WATCHDOG_DRY_RUN'
    $env:OPS_REMINDER_ENABLED = 'false'
    $firstRecovery = Invoke-TestRun 'success' 'success'
    if ($firstRecovery.Contains('OPS_WATCHDOG_DRY_RUN')) { throw 'First recovery must not notify' }
    $secondRecovery = Invoke-TestRun 'success' 'success'
    Assert-Contains $secondRecovery 'OPS_WATCHDOG_DRY_RUN'
    $healthyState = ((Get-Content -LiteralPath $stateFile | Where-Object { $_.StartsWith('DISYS|') }) -split '\|')
    Assert-Equals $healthyState[1] 'HEALTHY' 'status after recovery'
    Assert-Equals $healthyState[2] '0' 'failure count after recovery'
    Assert-Equals $healthyState[3] '2' 'success count after recovery'
    Assert-Equals $healthyState[4] '' 'fingerprint after recovery'
    if ([long]$healthyState[5] -le 0) { throw 'Recovery notification timestamp was not recorded' }
    Write-Output 'ops-watchdog.ps1 tests passed'
} finally {
    Remove-Item -LiteralPath $stateFile -Force -ErrorAction SilentlyContinue
    Get-ChildItem Env:OPS_* | Remove-Item -ErrorAction SilentlyContinue
}
