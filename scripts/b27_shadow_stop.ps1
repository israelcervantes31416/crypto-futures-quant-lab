param(
    [int]$ShutdownTimeoutSeconds = 45
)

# Requests a graceful stop from the exact repaired B27.2R campaign writer.
# The process records SHADOW_STOPPED durably before releasing its kernel lock.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$processes = @(
    Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine -match "(?i)-m\s+b27flow\s+shadow(\s|$)" }
)
if ($processes.Count -eq 0) {
    "shadow_already_stopped=true"
    exit 0
}
if ($processes.Count -ne 1) {
    throw "Refusing stop because shadow process count is $($processes.Count)"
}

$process = $processes[0]
$shadowRoot = "$env:USERPROFILE\TradingData\crypto-futures-quant-lab-data\track_b\b27_shadow"
$heartbeatPath = Join-Path $shadowRoot "b27-2-heartbeat.json"
if (-not (Test-Path -LiteralPath $heartbeatPath)) {
    throw "Refusing stop because the campaign heartbeat is absent"
}
$heartbeat = Get-Content -Raw -LiteralPath $heartbeatPath |
    ConvertFrom-Json -ErrorAction Stop
if (
    [string]$heartbeat.schema -ne "b27-2r-heartbeat-v2" -or
    [int]$heartbeat.pid -ne [int]$process.ProcessId
) {
    throw "Refusing stop because heartbeat PID/schema does not identify the process"
}

$repositoryRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$python = (Get-Command python).Source
& $python -m b27flow request-stop --pid $process.ProcessId
if ($LASTEXITCODE -ne 0) {
    throw "Shadow stop request was not accepted"
}

$deadline = [DateTime]::UtcNow.AddSeconds($ShutdownTimeoutSeconds)
do {
    Start-Sleep -Milliseconds 500
    $live = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.ProcessId)"
}
while ($null -ne $live -and [DateTime]::UtcNow -lt $deadline)

if ($null -ne $live) {
    throw "Shadow did not stop gracefully within the timeout; no force stop attempted"
}

$stoppedHeartbeat = Get-Content -Raw -LiteralPath $heartbeatPath |
    ConvertFrom-Json -ErrorAction Stop
if ([string]$stoppedHeartbeat.state -ne "STOPPED") {
    throw "Shadow process exited without a durable STOPPED heartbeat"
}
"stopped_pid=$($process.ProcessId)"
"campaign_id=$($heartbeat.campaign_id)"
"stop_recorded=true"
