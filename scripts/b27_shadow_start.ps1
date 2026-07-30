param(
    [int]$StartupTimeoutSeconds = 90
)

# Starts the frozen B27.2 prospective shadow as a detached, restart-safe process.
# Public data only: it reads the collector's durable segments and transmits nothing.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$shadowRoot = "$env:USERPROFILE\TradingData\crypto-futures-quant-lab-data\track_b\b27_shadow"

$existing = @(
    Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine -match "(?i)-m\s+b27flow\s+shadow(\s|$)" }
)
if ($existing.Count -ne 0) {
    throw "Shadow already running (pid $($existing[0].ProcessId)); refusing a second writer"
}

$branch = (& git -C $repositoryRoot branch --show-current).Trim()
if ($branch -ne "main") {
    throw "Shadow may start only from main; current branch is $branch"
}

New-Item -ItemType Directory -Force $shadowRoot | Out-Null
$stdout = Join-Path $shadowRoot "shadow.stdout.log"
$stderr = Join-Path $shadowRoot "shadow.stderr.log"
$python = (Get-Command python).Source
$process = Start-Process `
    -FilePath $python `
    -ArgumentList @("-m", "b27flow", "shadow") `
    -WorkingDirectory $repositoryRoot `
    -WindowStyle Hidden `
    -RedirectStandardOutput $stdout `
    -RedirectStandardError $stderr `
    -PassThru

$deadline = [DateTime]::UtcNow.AddSeconds($StartupTimeoutSeconds)
$heartbeat = Join-Path $shadowRoot "b27-2-heartbeat.json"
do {
    Start-Sleep -Seconds 2
    $live = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.Id)"
    if ($null -eq $live) {
        throw "Shadow exited during startup; see $stderr"
    }
}
while (-not (Test-Path -LiteralPath $heartbeat) -and [DateTime]::UtcNow -lt $deadline)

"started_pid=$($process.Id)"
"shadow_root=$shadowRoot"
"heartbeat_present=$(Test-Path -LiteralPath $heartbeat)"
"mode=public_only_zero_orders"
