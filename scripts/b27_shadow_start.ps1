param(
    [int]$StartupTimeoutSeconds = 90
)

# Starts the repaired frozen B27.2R shadow as one detached writer.
# Public data only: durable collector reads, zero credentials, zero orders.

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
$head = (& git -C $repositoryRoot rev-parse HEAD).Trim()
$originMain = (& git -C $repositoryRoot rev-parse origin/main).Trim()
if ($head -ne $originMain) {
    throw "Shadow requires synchronized main; HEAD differs from origin/main"
}

New-Item -ItemType Directory -Force $shadowRoot | Out-Null
$stdout = Join-Path $shadowRoot "shadow.stdout.log"
$stderr = Join-Path $shadowRoot "shadow.stderr.log"
$python = (Get-Command python).Source

$collector = & (Join-Path $PSScriptRoot "collector_status.ps1") -AsJson |
    ConvertFrom-Json
if (
    $collector.process_count -ne 1 -or
    $collector.lock_process_identity_match -ne $true -or
    $collector.collector_commit -ne $head
) {
    throw "Shadow requires exactly one identity-valid collector from synchronized main"
}

& $python -m b27flow init-epoch
if ($LASTEXITCODE -ne 0) {
    throw "Repaired immutable epoch initialization failed"
}

$process = Start-Process `
    -FilePath $python `
    -ArgumentList @("-m", "b27flow", "shadow") `
    -WorkingDirectory $repositoryRoot `
    -WindowStyle Hidden `
    -RedirectStandardOutput $stdout `
    -RedirectStandardError $stderr `
    -PassThru

$heartbeat = Join-Path $shadowRoot "b27-2-heartbeat.json"
$deadline = [DateTime]::UtcNow.AddSeconds($StartupTimeoutSeconds)
$heartbeatValid = $false
do {
    Start-Sleep -Seconds 2
    $live = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.Id)"
    if ($null -eq $live) {
        throw "Shadow exited during startup; see $stderr"
    }
    if (Test-Path -LiteralPath $heartbeat) {
        try {
            $heartbeatPayload = Get-Content -Raw -LiteralPath $heartbeat |
                ConvertFrom-Json -ErrorAction Stop
            $heartbeatValid = (
                [int]$heartbeatPayload.pid -eq [int]$process.Id -and
                [string]$heartbeatPayload.code_commit -eq $head -and
                [string]$heartbeatPayload.collector_build -eq $head -and
                [string]$heartbeatPayload.schema -eq "b27-2r-heartbeat-v2"
            )
        }
        catch {
            $heartbeatValid = $false
        }
    }
}
while (-not $heartbeatValid -and [DateTime]::UtcNow -lt $deadline)

if (-not $heartbeatValid) {
    throw "Shadow heartbeat did not establish repaired process/build authority"
}

"started_pid=$($process.Id)"
"shadow_root=$shadowRoot"
"heartbeat_valid=$heartbeatValid"
"code_commit=$head"
"mode=public_only_zero_orders"
