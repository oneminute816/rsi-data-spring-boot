param(
    [string]$BaseUrl = 'http://localhost:3000/skillTesting-core',
    [string]$Output = 'local-results/unload-jvm.json'
)

$ErrorActionPreference = 'Stop'
$flowId = '@com.horsecoder.common.whuTalent.skillTesting.core/FLOW_RUN'

function Invoke-BenchFlow([string[]]$SkillIds) {
    $elements = @($SkillIds | ForEach-Object {
        @{ id = $_; pendant = @{ data = @{ detail = @{ skillId = $_ } } } }
    })
    $links = @()
    for ($index = 1; $index -lt $SkillIds.Count; $index++) {
        $links += @{ fromElementId = $SkillIds[$index - 1]; toElementId = $SkillIds[$index] }
    }
    $view = @{ id = 'spreadsheetbench-17-35'; elements = $elements; links = $links }
    $request = @{ flowId = $flowId; params = @{ structure = ($view | ConvertTo-Json -Depth 12 -Compress) } } |
        ConvertTo-Json -Depth 15
    return Invoke-RestMethod -Method Post -Uri "$BaseUrl/api/engine/flow" `
        -ContentType 'application/json' -Body $request -TimeoutSec 180
}

$working = @('validate-input', 'filter-date-rows', 'validate-output')
$candidate = @('validate-input', 'text-date-only', 'filter-date-rows', 'validate-output')
$missingCore = @('validate-input', 'validate-output')

$candidateResponse = Invoke-BenchFlow $candidate
if (-not $candidateResponse.result) { throw "Candidate flow failed: $($candidateResponse.message)" }
$candidateReport = $candidateResponse.data.value.result | ConvertFrom-Json

$unloadedResponse = Invoke-BenchFlow $working
if (-not $unloadedResponse.result) { throw "Unloaded flow failed: $($unloadedResponse.message)" }
$unloadedReport = $unloadedResponse.data.value.result | ConvertFrom-Json

try {
    $missingResponse = Invoke-BenchFlow $missingCore
    if ($missingResponse.result) { throw 'Missing required operation was accepted' }
} catch {
    if (-not $_.ErrorDetails.Message) { throw }
    $missingResponse = $_.ErrorDetails.Message | ConvertFrom-Json
}
if ($missingResponse.message -notmatch 'Graph must contain exactly one filter-date-rows Skill') {
    throw "Unexpected missing-core response: $($missingResponse.message)"
}

$rollbackResponse = Invoke-BenchFlow $working
if (-not $rollbackResponse.result) { throw "Rollback flow failed: $($rollbackResponse.message)" }
$rollbackReport = $rollbackResponse.data.value.result | ConvertFrom-Json

$candidateHashes = @($candidateReport.cases | ForEach-Object { $_.input_sha256 })
$unloadedHashes = @($unloadedReport.cases | ForEach-Object { $_.input_sha256 })
$rollbackHashes = @($rollbackReport.cases | ForEach-Object { $_.input_sha256 })
for ($index = 0; $index -lt 3; $index++) {
    if ($candidateHashes[$index] -ne $unloadedHashes[$index] -or
        $candidateHashes[$index] -ne $rollbackHashes[$index]) {
        throw "Input changed for case $($index + 1)"
    }
}

$summary = [ordered]@{
    task_id = '17-35'
    executor = $unloadedReport.executor
    input_sha256 = $unloadedHashes
    candidate = [ordered]@{
        skills = $candidate
        passed_cases = @($candidateReport.cases | Where-Object { $_.after.passed }).Count
        cases = $candidateReport.cases
    }
    after_unload = [ordered]@{
        skills = $working
        passed_cases = @($unloadedReport.cases | Where-Object { $_.after.passed }).Count
        cases = $unloadedReport.cases
    }
    missing_core = [ordered]@{
        skills = $missingCore
        rejected = $true
        reason = $missingResponse.message
    }
    rollback = [ordered]@{
        skills = $working
        passed_cases = @($rollbackReport.cases | Where-Object { $_.after.passed }).Count
        cases = $rollbackReport.cases
    }
}

$destination = Join-Path (Get-Location) $Output
New-Item -ItemType Directory -Force -Path (Split-Path $destination -Parent) | Out-Null
$summary | ConvertTo-Json -Depth 15 | Set-Content -Path $destination -Encoding utf8
"Saved JVM unload evidence to $destination"
