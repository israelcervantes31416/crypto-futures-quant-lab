param(
    [int]$ShutdownTimeoutSeconds = 45
)

# Stops the B27.2 prospective shadow. The journal, snapshots and ledger are
# append-only, so a stop loses at most the boundary being written.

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
Stop-Process -Id $process.ProcessId
$deadline = [DateTime]::UtcNow.AddSeconds($ShutdownTimeoutSeconds)
do {
    Start-Sleep -Milliseconds 500
    $live = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.ProcessId)"
}
while ($null -ne $live -and [DateTime]::UtcNow -lt $deadline)

if ($null -ne $live) {
    throw "Shadow did not stop within the timeout"
}
"stopped_pid=$($process.ProcessId)"
