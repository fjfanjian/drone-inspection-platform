param()

$ErrorActionPreference = 'Stop'

function Get-Setting([string]$Name, [string]$Default) {
    $value = [Environment]::GetEnvironmentVariable($Name)
    if ([string]::IsNullOrWhiteSpace($value)) { return $Default }
    return $value
}

function Convert-ToBool([string]$Value) {
    return @('1', 'true', 'yes', 'on') -contains $Value.ToLowerInvariant()
}

function Get-Fingerprint([string]$Message) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($Message.ToLowerInvariant().Trim())
        return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}

function Read-State([string]$Path) {
    $result = @{}
    if (-not (Test-Path -LiteralPath $Path)) { return $result }
    foreach ($line in Get-Content -LiteralPath $Path) {
        $parts = $line -split '\|', 6
        if ($parts.Count -ne 6) { continue }
        $result[$parts[0]] = [pscustomobject]@{
            Id = $parts[0]
            Status = $parts[1]
            Failures = [int]$parts[2]
            Successes = [int]$parts[3]
            Fingerprint = $parts[4]
            LastNotifiedAt = [long]$parts[5]
        }
    }
    return $result
}

function Write-State([string]$Path, [hashtable]$State) {
    $directory = Split-Path -Parent $Path
    if ($directory -and -not (Test-Path -LiteralPath $directory)) {
        New-Item -ItemType Directory -Path $directory -Force | Out-Null
    }
    $temporary = "$Path.tmp"
    $lines = $State.Keys | Sort-Object | ForEach-Object {
        $item = $State[$_]
        '{0}|{1}|{2}|{3}|{4}|{5}' -f $item.Id, $item.Status, $item.Failures, $item.Successes, $item.Fingerprint, $item.LastNotifiedAt
    }
    [System.IO.File]::WriteAllLines($temporary, $lines, [System.Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $temporary -Destination $Path -Force
}

function Invoke-Probe([pscustomobject]$Target, [int]$TimeoutSeconds, [bool]$TestMode) {
    if ($TestMode) {
        $override = Get-Setting "OPS_TEST_$($Target.Id.ToUpperInvariant())_RESULT" 'success'
        if ($override -eq 'success') {
            return [pscustomobject]@{ Success = $true; Error = '' }
        }
        $errorDetail = Get-Setting "OPS_TEST_$($Target.Id.ToUpperInvariant())_ERROR" "simulated $($Target.Id) failure"
        return [pscustomobject]@{ Success = $false; Error = $errorDetail }
    }
    try {
        $response = Invoke-WebRequest -Uri $Target.Url -UseBasicParsing -TimeoutSec $TimeoutSeconds
        $healthy = $response.StatusCode -ge 200 -and $response.StatusCode -lt 400
        return [pscustomobject]@{ Success = $healthy; Error = $(if ($healthy) { '' } else { "HTTP status $($response.StatusCode)" }) }
    } catch {
        return [pscustomobject]@{ Success = $false; Error = $_.Exception.Message }
    }
}

function Send-Notification(
    [string]$Webhook,
    [pscustomobject]$Target,
    [string]$Action,
    [string]$Detail,
    [bool]$DryRun
) {
    $resolved = $Action -eq 'RESOLVED'
    $title = $(if ($resolved) { '服务已恢复' } else { '线上入口故障' })
    $status = $(if ($resolved) { '正常' } else { '故障' })
    $content = "## $title`n`n> **监控节点**: $nodeName`n> **服务**: $($Target.Name)`n> **地址**: ``$($Target.Url)```n> **状态**: $status`n> **详情**: $Detail"
    $body = @{ msgtype = 'markdown'; markdown = @{ content = $content } } | ConvertTo-Json -Depth 4 -Compress
    if ($DryRun) {
        return $true
    }
    if ([string]::IsNullOrWhiteSpace($Webhook)) {
        Write-Error 'OPS_WECHAT_WEBHOOK is required when a notification must be sent'
        return $false
    }
    try {
        $response = Invoke-RestMethod -Method Post -Uri $Webhook -ContentType 'application/json; charset=utf-8' -Body $body -TimeoutSec 10
        return $response.errcode -eq 0
    } catch {
        Write-Error "Enterprise WeChat notification failed: $($_.Exception.Message)"
        return $false
    }
}

$healthUrl = Get-Setting 'OPS_DISYS_HEALTH_URL' 'http://127.0.0.1:6789/health'
$frontendUrl = Get-Setting 'OPS_FRONTEND_URL' 'http://127.0.0.1:3000/'
$nodeName = Get-Setting 'OPS_NODE_NAME' $env:COMPUTERNAME
$disysName = Get-Setting 'OPS_DISYS_NAME' 'DISys 后端'
$frontendName = Get-Setting 'OPS_FRONTEND_NAME' '前端公网入口'
$webhook = Get-Setting 'OPS_WECHAT_WEBHOOK' ''
$stateFile = Get-Setting 'OPS_STATE_FILE' (Join-Path $env:TEMP 'dronecloud-ops-watchdog.state')
$failureThreshold = [Math]::Max(1, [int](Get-Setting 'OPS_FAILURE_THRESHOLD' '2'))
$recoveryThreshold = [Math]::Max(1, [int](Get-Setting 'OPS_RECOVERY_THRESHOLD' '2'))
$reminderSeconds = [Math]::Max(0, [int](Get-Setting 'OPS_REMINDER_SECONDS' (Get-Setting 'OPS_DEDUP_SECONDS' '86400')))
$reminderEnabled = Convert-ToBool (Get-Setting 'OPS_REMINDER_ENABLED' 'false')
$timeoutSeconds = [Math]::Max(1, [int](Get-Setting 'OPS_TIMEOUT_SECONDS' '5'))
$dryRun = Convert-ToBool (Get-Setting 'OPS_DRY_RUN' 'false')
$testMode = Convert-ToBool (Get-Setting 'OPS_TEST_MODE' 'false')
$noFailureExit = Convert-ToBool (Get-Setting 'OPS_NO_FAILURE_EXIT' 'false')
if ($testMode -and -not $dryRun) { throw 'OPS_TEST_MODE requires OPS_DRY_RUN=true' }

$targets = @(
    [pscustomobject]@{ Id = 'DISYS'; Name = $disysName; Url = $healthUrl },
    [pscustomobject]@{ Id = 'FRONTEND'; Name = $frontendName; Url = $frontendUrl }
)
$state = Read-State $stateFile
$now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()

foreach ($target in $targets) {
    if (-not $state.ContainsKey($target.Id)) {
        $state[$target.Id] = [pscustomobject]@{ Id = $target.Id; Status = 'UNKNOWN'; Failures = 0; Successes = 0; Fingerprint = ''; LastNotifiedAt = 0L }
    }
    $current = $state[$target.Id]
    $previousStatus = $current.Status
    $probe = Invoke-Probe $target $timeoutSeconds $testMode
    $action = 'NONE'
    $detail = $probe.Error

    if ($probe.Success) {
        $current.Failures = 0
        $current.Successes++
        if ($previousStatus -eq 'DOWN' -and $current.Successes -ge $recoveryThreshold) {
            $current.Status = 'HEALTHY'
            $current.Fingerprint = ''
            $action = 'RESOLVED'
            $detail = '连续健康探测通过，入口已恢复'
        } elseif ($previousStatus -ne 'DOWN') {
            $current.Status = 'HEALTHY'
        }
    } else {
        $current.Failures++
        $current.Successes = 0
        $fingerprint = Get-Fingerprint $probe.Error
        if ($current.Failures -ge $failureThreshold) {
            $current.Status = 'DOWN'
            if ($previousStatus -ne 'DOWN') {
                $action = 'OPENED'
            } elseif ($reminderEnabled -and $current.Fingerprint -ne $fingerprint) {
                $action = 'UPDATED'
            } elseif ($reminderEnabled -and ($now - $current.LastNotifiedAt) -ge $reminderSeconds) {
                $action = 'REMINDER'
            }
            $current.Fingerprint = $fingerprint
        } elseif ($previousStatus -ne 'DOWN') {
            $current.Status = 'DEGRADED'
            $current.Fingerprint = $fingerprint
        }
    }

    if ($action -ne 'NONE') {
        if ($dryRun) { Write-Output "OPS_WATCHDOG_DRY_RUN $action $($target.Id) $nodeName $($target.Name)" }
        if (Send-Notification $webhook $target $action $detail $dryRun) {
            $current.LastNotifiedAt = $now
        }
    }
}

Write-State $stateFile $state
$hasDownTarget = @($state.Values | Where-Object { $_.Status -eq 'DOWN' }).Count -gt 0
if ($hasDownTarget -and -not $noFailureExit) { exit 1 }
exit 0
