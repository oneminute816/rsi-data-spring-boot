param(
    [string]$BaseUrl = 'http://localhost:3000/skillTesting-core',
    [string]$FrontendBaseUrl = 'http://localhost:3000',
    [string]$OutputDirectory = 'local-results/cases'
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot -Parent
$outputRoot = if ([IO.Path]::IsPathRooted($OutputDirectory)) {
    $OutputDirectory
} else {
    Join-Path $repoRoot $OutputDirectory
}
New-Item -ItemType Directory -Force -Path $outputRoot | Out-Null

$tasks = Get-Content -LiteralPath (Join-Path $repoRoot 'bench/tasks.json') -Raw | ConvertFrom-Json
if ($tasks.Count -ne 10) { throw "Expected ten tasks, got $($tasks.Count)" }
$summary = foreach ($task in ($tasks | Sort-Object case_number)) {
    $caseNumber = [int]$task.case_number
    $name = "case$caseNumber.json"
    $requestPath = Join-Path $repoRoot "bench/cases/$name"
    $requestBody = Get-Content -LiteralPath $requestPath -Raw
    $request = $requestBody | ConvertFrom-Json
    $backendView = $request.params.structure | ConvertFrom-Json
    $frontendUrl = "$($FrontendBaseUrl.TrimEnd('/'))/cases/$name"
    $frontendView = Invoke-RestMethod -Uri $frontendUrl -TimeoutSec 30
    if ($request.flowId -ne '@com.horsecoder.common.whuTalent.skillTesting.core/FLOW_RUN' -or
        $backendView.id -ne "spreadsheetbench-$($task.id)" -or
        ($frontendView | ConvertTo-Json -Depth 30 -Compress) -cne
        ($backendView | ConvertTo-Json -Depth 30 -Compress)) {
        throw "$name does not match the frontend case or FLOW_RUN contract"
    }

    $response = Invoke-RestMethod -Method Post -Uri "$($BaseUrl.TrimEnd('/'))/api/engine/flow" `
        -ContentType 'application/json' -Body $requestBody -TimeoutSec 180
    if (-not $response.result -or -not $response.data.value.result) {
        throw "FLOW_RUN failed for $name : $($response.message)"
    }
    $reportText = $response.data.value.result
    $report = $reportText | ConvertFrom-Json
    if ($report.task.id -ne $task.id -or $report.cases.Count -ne 3) {
        throw "Unexpected result for $name"
    }
    Set-Content -LiteralPath (Join-Path $outputRoot "result$caseNumber.json") `
        -Value $reportText -Encoding utf8
    $beforePassed = @($report.cases | Where-Object { $_.before.passed }).Count
    $afterPassed = @($report.cases | Where-Object { $_.after.passed }).Count
    Write-Host ("case{0} / {1}: before {2}/3, after {3}/3" -f
        $caseNumber, $task.id, $beforePassed, $afterPassed)
    [pscustomobject]@{
        case_number = $caseNumber
        task_id = $task.id
        before_passed = $beforePassed
        after_passed = $afterPassed
        passed = [bool]$report.passed
        frontend_case = "/cases/$name"
        backend_case = "bench/cases/$name"
        result = "result$caseNumber.json"
    }
}

$summary | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $outputRoot 'summary.json') -Encoding utf8
if (@($summary | Where-Object { -not $_.passed -or $_.after_passed -ne 3 }).Count -gt 0) {
    throw "At least one fixed case did not pass; inspect $outputRoot"
}
"Saved ten fixed-case reports to $outputRoot"
