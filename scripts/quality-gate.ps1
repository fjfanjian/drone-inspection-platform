param(
    [ValidateSet("backend", "frontend", "detection", "simulator", "integration", "pr", "release")]
    [string]$Target = "pr"
)

$ErrorActionPreference = "Stop"
$RootDir = Resolve-Path (Join-Path $PSScriptRoot "..")
$ReportDir = Join-Path $RootDir "logs/quality-gate"
$ClosedLoopReportDir = if ($env:CLOSED_LOOP_ACCEPTANCE_OUTPUT_DIR) {
    $env:CLOSED_LOOP_ACCEPTANCE_OUTPUT_DIR
} else {
    Join-Path $RootDir "logs/closed-loop-acceptance"
}
$script:ClosedLoopManifest = $null

function Assert-NativeCommandSucceeded {
    param([Parameter(Mandatory = $true)][string]$Name)
    if ($LASTEXITCODE -ne 0) {
        throw "$Name failed with exit code $LASTEXITCODE"
    }
}

function Invoke-InDirectory {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][scriptblock]$Command
    )

    Push-Location $Path
    try {
        & $Command
    }
    finally {
        Pop-Location
    }
}

function Invoke-BackendGate {
    Invoke-InDirectory (Join-Path $RootDir "DISys/source/backend_service") {
        mvn test -pl sample -am
        Assert-NativeCommandSucceeded "Backend Maven tests"
    }
}

function Invoke-FrontendGate {
    param(
        [ValidateSet("pr", "release")]
        [string]$Mode = "pr"
    )

    Invoke-InDirectory (Join-Path $RootDir "DroneCloudSystem-web") {
        npm ci
        Assert-NativeCommandSucceeded "Frontend npm ci"
        npm run quality:pr
        Assert-NativeCommandSucceeded "Frontend PR quality gate"
        if ($Mode -eq "release") {
            npm run test:e2e
            Assert-NativeCommandSucceeded "Frontend release E2E run 1"
            npm run test:e2e
            Assert-NativeCommandSucceeded "Frontend release E2E run 2"
        }
    }
}

function Assert-ReleaseInputs {
    if ($env:RUN_FRONTEND_E2E -ne "true") {
        throw "Release gate requires RUN_FRONTEND_E2E=true; skipped P0/P1 E2E is not releasable"
    }
    if ([string]::IsNullOrWhiteSpace($env:CLOSED_LOOP_ACCEPTANCE_MANIFEST)) {
        throw "Release gate requires CLOSED_LOOP_ACCEPTANCE_MANIFEST pointing to real P0-P5 evidence"
    }
    if (-not (Test-Path -LiteralPath $env:CLOSED_LOOP_ACCEPTANCE_MANIFEST -PathType Leaf)) {
        throw "Closed-loop acceptance manifest does not exist: $($env:CLOSED_LOOP_ACCEPTANCE_MANIFEST)"
    }
    $script:ClosedLoopManifest = (Resolve-Path -LiteralPath $env:CLOSED_LOOP_ACCEPTANCE_MANIFEST).Path
}

function Invoke-ClosedLoopAcceptance {
    $pythonCommand = if ($env:ACCEPTANCE_PYTHON) { $env:ACCEPTANCE_PYTHON } else { "python" }
    & $pythonCommand (Join-Path $RootDir "scripts/run-closed-loop-acceptance.py") `
        --manifest $script:ClosedLoopManifest `
        --output-dir $ClosedLoopReportDir
    Assert-NativeCommandSucceeded "P0-P5 closed-loop production acceptance"
}

function Invoke-DetectionGate {
    Invoke-InDirectory (Join-Path $RootDir "DroneCloudSystem_detection-server") {
        $pythonCommand = if ($env:DETECTION_PYTHON) { $env:DETECTION_PYTHON } else { "python" }
        & $pythonCommand -m pip install -r requirements.txt
        Assert-NativeCommandSucceeded "Detection dependency installation"
        & $pythonCommand -m pytest tests -q -m "not gpu and not external"
        Assert-NativeCommandSucceeded "Detection pytest"
    }
}

function Invoke-SimulatorGate {
    param(
        [ValidateSet("pr", "release")]
        [string]$Mode = "pr"
    )

    Invoke-InDirectory (Join-Path $RootDir "DroneCloudSystem_virtual-dock-simulator") {
        npm ci
        Assert-NativeCommandSucceeded "Simulator npm ci"
        if ($Mode -eq "release") {
            npm run quality:release
            Assert-NativeCommandSucceeded "Simulator release quality gate"
        }
        else {
            npm run quality:pr
            Assert-NativeCommandSucceeded "Simulator PR quality gate"
        }
    }
}

function Invoke-IntegrationGate {
    $requiredPaths = @(
        "DISys/source/backend_service",
        "DroneCloudSystem-web/package.json",
        "DroneCloudSystem_detection-server/tests",
        "DroneCloudSystem_virtual-dock-simulator/package.json",
        "docs/qa/RELEASE-GATE.md",
        "scripts/run-closed-loop-acceptance.py",
        "scripts/tests/test_closed_loop_acceptance.py",
        "scripts/tests/test_ai_closed_loop_contracts.py"
    )

    foreach ($path in $requiredPaths) {
        $resolved = Join-Path $RootDir $path
        if (-not (Test-Path $resolved)) {
            throw "Missing required integration gate path: $path"
        }
    }

    $pythonCommand = if ($env:ACCEPTANCE_PYTHON) { $env:ACCEPTANCE_PYTHON } else { "python" }
    & $pythonCommand -m unittest discover -s (Join-Path $RootDir "scripts/tests") -p "test_*.py" -v
    Assert-NativeCommandSucceeded "Closed-loop acceptance validator tests"

    Write-Host "Cross-repository contract preflight passed."
    Write-Host "Full Docker Compose smoke can be added once CI has service credentials and EMQX strategy."
}

function Write-ReleaseReport {
    New-Item -ItemType Directory -Path $ReportDir -Force | Out-Null
    $commit = "unknown"
    try {
        $commit = (git -C $RootDir rev-parse --short HEAD).Trim()
        Assert-NativeCommandSucceeded "Git commit lookup"
    }
    catch {
        $commit = "unknown"
    }
    $timestamp = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")

    @"
# Release Test Report

- Commit: $commit
- Generated at: $timestamp
- Gate: scripts/quality-gate.ps1 release
- Result: passed
- Frontend E2E consecutive runs: 2
- Closed-loop acceptance: passed
- Closed-loop manifest: $script:ClosedLoopManifest
- Closed-loop report directory: $ClosedLoopReportDir
- Automated P0/P1 blockers: 0

See docs/qa/RELEASE-GATE.md for the required release criteria.
"@ | Set-Content -Path (Join-Path $ReportDir "release-test-report.md") -Encoding UTF8

    @"
{
  "commit": "$commit",
  "generatedAt": "$timestamp",
  "gate": "scripts/quality-gate.ps1 release",
  "result": "passed",
  "frontendE2eConsecutiveRuns": 2,
  "closedLoopAcceptance": "passed",
  "closedLoopManifest": "$($script:ClosedLoopManifest -replace '\\', '\\\\')",
  "closedLoopReportDirectory": "$($ClosedLoopReportDir -replace '\\', '\\\\')",
  "automatedBlockers": { "P0": 0, "P1": 0 }
}
"@ | Set-Content -Path (Join-Path $ReportDir "release-test-report.json") -Encoding UTF8
}

function Invoke-PrGate {
    Invoke-BackendGate
    Invoke-FrontendGate
    Invoke-DetectionGate
    Invoke-SimulatorGate
}

function Invoke-ReleaseGate {
    Assert-ReleaseInputs
    Invoke-BackendGate
    Invoke-FrontendGate -Mode release
    Invoke-DetectionGate
    Invoke-SimulatorGate -Mode release
    Invoke-IntegrationGate
    Invoke-ClosedLoopAcceptance
    Write-ReleaseReport
}

switch ($Target) {
    "backend" { Invoke-BackendGate }
    "frontend" { Invoke-FrontendGate }
    "detection" { Invoke-DetectionGate }
    "simulator" { Invoke-SimulatorGate }
    "integration" { Invoke-IntegrationGate }
    "pr" { Invoke-PrGate }
    "release" { Invoke-ReleaseGate }
}
