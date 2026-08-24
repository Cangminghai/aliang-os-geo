param(
    [string]$Python = "python",
    [string]$DbPath = "output/smoke/geo_smoke.sqlite",
    [string]$OutputRoot = "output/smoke",
    [switch]$KeepDatabase
)

$ErrorActionPreference = "Stop"

function Invoke-GeoStep {
    param(
        [string]$Name,
        [string[]]$Arguments
    )

    Write-Host "==> $Name"
    & $Python -X utf8 -m geo_mvp.cli @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Step failed: $Name"
    }
}

$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$env:GEO_PUBLISH_MODE = "mock"
$env:GEO_PUBLISH_VENDOR = "mock"
$env:GEO_DETECTION_MODE = "mock"
$env:GEO_DRAFT_MODE = "ollama"

$repoRoot = Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")
Set-Location -LiteralPath $repoRoot

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$runDir = Join-Path $OutputRoot "prod_smoke_$timestamp"
$campaignDir = Join-Path $runDir "campaign"
$branchDir = Join-Path $runDir "branch"
$reportDir = Join-Path $runDir "report"

New-Item -ItemType Directory -Force -Path $runDir, $campaignDir, $branchDir, $reportDir | Out-Null
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $DbPath) | Out-Null

if (-not $KeepDatabase -and (Test-Path -LiteralPath $DbPath)) {
    Remove-Item -LiteralPath $DbPath -Force
}

$campaignOutput = Join-Path $runDir "01_campaign.json"
$baselineOutput = Join-Path $runDir "02_baseline.json"
$stealthOutput = Join-Path $runDir "03_stealth.json"
$publishOutput = Join-Path $runDir "04_publish.json"
$detectOutput = Join-Path $runDir "05_detection.json"
$branchOutput = Join-Path $runDir "06_branch.json"
$reportOutput = Join-Path $runDir "07_report.json"
$summaryOutput = Join-Path $runDir "smoke_summary.json"

Invoke-GeoStep "build local campaign" @(
    "run-local-campaign",
    "--input", "examples/demo_company_intake.json",
    "--output-dir", $campaignDir,
    "--output", $campaignOutput,
    "--db-path", $DbPath,
    "--skip-ollama",
    "--max-article-tasks", "4",
    "--channels-per-keyword", "1"
)

$campaign = Get-Content -LiteralPath $campaignOutput -Raw -Encoding UTF8 | ConvertFrom-Json
$projectId = $campaign.storage.project_id
if ([string]::IsNullOrWhiteSpace($projectId)) {
    throw "Campaign output did not include storage.project_id"
}

Invoke-GeoStep "create baseline session" @(
    "create-baseline-session",
    "--project-id", $projectId,
    "--db-path", $DbPath,
    "--question-count", "8",
    "--output", $baselineOutput
)

Invoke-GeoStep "verify stealth environment" @(
    "verify-stealth-environment",
    "--project-id", $projectId,
    "--db-path", $DbPath,
    "--mode", "mock",
    "--proxy-profile", "mock-local",
    "--fingerprint-profile", "mock-isolated",
    "--note", "生产 smoke 使用 mock 环境验证无痕采集门禁配置。",
    "--output", $stealthOutput
)

Invoke-GeoStep "publish pending tasks" @(
    "publish-pending-tasks",
    "--project-id", $projectId,
    "--db-path", $DbPath,
    "--output", $publishOutput
)

Invoke-GeoStep "run detection cycle" @(
    "run-detection-cycle",
    "--project-id", $projectId,
    "--checkpoint", "T+1",
    "--force",
    "--db-path", $DbPath,
    "--output", $detectOutput
)

Invoke-GeoStep "build branch decision" @(
    "build-branch-decision",
    "--project-id", $projectId,
    "--db-path", $DbPath,
    "--output-dir", $branchDir,
    "--output", $branchOutput
)

$branch = Get-Content -LiteralPath $branchOutput -Raw -Encoding UTF8 | ConvertFrom-Json
$reportMode = if ($branch.branch_key -eq "deliver") { "delivery" } else { "manual_review" }

Invoke-GeoStep "build branch-aware report ($reportMode)" @(
    "build-delivery-report",
    "--project-id", $projectId,
    "--db-path", $DbPath,
    "--output-dir", $reportDir,
    "--report-mode", $reportMode,
    "--output", $reportOutput
)

$publish = Get-Content -LiteralPath $publishOutput -Raw -Encoding UTF8 | ConvertFrom-Json
$baseline = Get-Content -LiteralPath $baselineOutput -Raw -Encoding UTF8 | ConvertFrom-Json
$stealth = Get-Content -LiteralPath $stealthOutput -Raw -Encoding UTF8 | ConvertFrom-Json
$detection = Get-Content -LiteralPath $detectOutput -Raw -Encoding UTF8 | ConvertFrom-Json

$summary = [ordered]@{
    ok = $true
    project_id = $projectId
    db_path = (Resolve-Path -LiteralPath $DbPath).Path
    run_dir = (Resolve-Path -LiteralPath $runDir).Path
    baseline_session_id = $baseline.session.session_id
    baseline_question_count = $baseline.session.total_questions
    stealth_ok = $stealth.stealth_environment.ok
    stealth_verified_at = $stealth.verified_at
    processed_publish_tasks = $publish.processed_count
    blocked_publish_tasks = $publish.blocked_count
    detected_tasks = $detection.detected_count
    generated_republish_tasks = $detection.generated_republish_tasks
    branch_key = $branch.branch_key
    report_mode = $reportMode
    outputs = [ordered]@{
        campaign = (Resolve-Path -LiteralPath $campaignOutput).Path
        baseline = (Resolve-Path -LiteralPath $baselineOutput).Path
        stealth = (Resolve-Path -LiteralPath $stealthOutput).Path
        publish = (Resolve-Path -LiteralPath $publishOutput).Path
        detection = (Resolve-Path -LiteralPath $detectOutput).Path
        branch = (Resolve-Path -LiteralPath $branchOutput).Path
        report = (Resolve-Path -LiteralPath $reportOutput).Path
    }
}

$summary | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $summaryOutput -Encoding UTF8
Write-Host "Smoke test passed."
Write-Host "Summary: $summaryOutput"
