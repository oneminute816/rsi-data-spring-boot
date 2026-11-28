param(
    [string]$BaseUrl = 'http://localhost:3000/skillTesting-core',
    [string]$Output = 'local-results/results-jvm.json'
)

$ErrorActionPreference = 'Stop'
$tasks = (Invoke-RestMethod "$BaseUrl/api/bench/tasks").tasks
$reports = foreach ($task in $tasks) {
    $ids = @('validate-input', $task.skill, 'validate-output')
    $elements = @($ids | ForEach-Object {
        @{ id = $_; pendant = @{ data = @{ detail = @{ skillId = $_ } } } }
    })
    $links = @(
        @{ fromElementId = $ids[0]; toElementId = $ids[1] },
        @{ fromElementId = $ids[1]; toElementId = $ids[2] }
    )
    $view = @{ id = "spreadsheetbench-$($task.id)"; elements = $elements; links = $links }
    $request = @{
        flowId = '@com.horsecoder.common.whuTalent.skillTesting.core/FLOW_RUN'
        params = @{ structure = ($view | ConvertTo-Json -Depth 12 -Compress) }
    } | ConvertTo-Json -Depth 15
    $response = Invoke-RestMethod -Method Post -Uri "$BaseUrl/api/engine/flow" `
        -ContentType 'application/json' -Body $request -TimeoutSec 180
    if (-not $response.result -or -not $response.data.value.result) {
        throw "FLOW_RUN failed for $($task.id): $($response.message)"
    }
    $report = $response.data.value.result | ConvertFrom-Json
    if ($report.task.id -ne $task.id -or $report.cases.Count -ne 3) {
        throw "Unexpected result for $($task.id)"
    }
    Write-Host ("{0}: {1}/3" -f $task.id, @($report.cases | Where-Object { $_.after.passed }).Count)
    $report
}

$destination = Join-Path (Get-Location) $Output
$directory = Split-Path $destination -Parent
New-Item -ItemType Directory -Force -Path $directory | Out-Null
$reports | ConvertTo-Json -Depth 15 | Set-Content -Path $destination -Encoding utf8
"Saved $($reports.Count) JVM reports to $destination"
