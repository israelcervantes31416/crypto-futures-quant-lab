param(
    [int]$ShutdownTimeoutSeconds = 45,
    # Opt-in, never silent: a detached collector started from a console that no
    # longer exists cannot receive CTRL_C, so the graceful path can be
    # unreachable through no fault of the process. -Force terminates it and
    # records the unclean stop durably instead of pretending it was graceful.
    [switch]$Force
)

. (Join-Path $PSScriptRoot "collector_common.ps1")

$processes = @(Get-CollectorProcesses)
if ($processes.Count -eq 0) {
    "collector_already_stopped=true"
    exit 0
}
if ($processes.Count -ne 1) {
    throw "Refusing stop because collector process count is $($processes.Count)"
}

$expected = Get-CollectorExpected
$root = [string]$expected.external_root
$lockPath = Join-Path $root ([string]$expected.lock)
$lock = Read-CollectorLock -Path $lockPath
$process = $processes[0]
if ($null -eq $lock -or -not (Test-LockProcessIdentity -Lock $lock -Process $process)) {
    throw "Refusing stop because PID/creation-time/command-line identity does not match the lock"
}

if (-not ("CollectorConsoleSignal" -as [type])) {
    Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class CollectorConsoleSignal {
    [DllImport("kernel32.dll", SetLastError=true)]
    public static extern bool FreeConsole();
    [DllImport("kernel32.dll", SetLastError=true)]
    public static extern bool AttachConsole(uint processId);
    [DllImport("kernel32.dll", SetLastError=true)]
    public static extern bool GenerateConsoleCtrlEvent(uint ctrlEvent, uint processGroupId);
    [DllImport("kernel32.dll", SetLastError=true)]
    public static extern bool SetConsoleCtrlHandler(IntPtr handler, bool add);
}
"@
}

[void][CollectorConsoleSignal]::FreeConsole()
if (-not [CollectorConsoleSignal]::AttachConsole([uint32]$process.ProcessId)) {
    throw "Unable to attach to collector console; no force-stop attempted"
}
try {
    [void][CollectorConsoleSignal]::SetConsoleCtrlHandler([IntPtr]::Zero, $true)
    if (-not [CollectorConsoleSignal]::GenerateConsoleCtrlEvent(0, 0)) {
        throw "Unable to send graceful CTRL_C; no force-stop attempted"
    }
}
finally {
    Start-Sleep -Milliseconds 500
    [void][CollectorConsoleSignal]::FreeConsole()
    [void][CollectorConsoleSignal]::SetConsoleCtrlHandler([IntPtr]::Zero, $false)
}

$deadline = [DateTime]::UtcNow.AddSeconds($ShutdownTimeoutSeconds)
do {
    Start-Sleep -Milliseconds 500
    $live = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.ProcessId)"
}
while ($null -ne $live -and [DateTime]::UtcNow -lt $deadline)

if ($null -ne $live) {
    if (-not $Force) {
        throw "Collector did not stop gracefully; rerun with -Force to record an auditable unclean stop"
    }
    $recoveryPath = Join-Path $root "recovery.jsonl"
    $partial = @(
        Get-ChildItem -LiteralPath (Join-Path $root "segments") -File -Filter "*.partial" |
            Where-Object { $_.Name -match "-$($process.ProcessId)-" } |
            Sort-Object LastWriteTimeUtc -Descending
    ) | Select-Object -First 1
    $before = [ordered]@{
        type = "UNCLEAN_STOP_REQUESTED"
        pid = [int]$process.ProcessId
        creation_time_utc = $process.CreationDate.ToUniversalTime().ToString("o")
        reason = "graceful CTRL_C unreachable for a detached process"
        requested_utc = [DateTime]::UtcNow.ToString("o")
        partial_path = if ($null -ne $partial) { $partial.FullName } else { $null }
        partial_bytes = if ($null -ne $partial) { [long]$partial.Length } else { $null }
        deleted = $false
    }
    Add-Content -LiteralPath $recoveryPath -Value ($before | ConvertTo-Json -Compress)

    Stop-Process -Id $process.ProcessId -ErrorAction Stop
    $forceDeadline = [DateTime]::UtcNow.AddSeconds(30)
    do {
        Start-Sleep -Milliseconds 500
        $live = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.ProcessId)"
    }
    while ($null -ne $live -and [DateTime]::UtcNow -lt $forceDeadline)
    if ($null -ne $live) {
        throw "Collector survived termination; investigate before restarting"
    }
    if (-not (Test-CollectorLockAvailable -Path $lockPath)) {
        throw "Collector terminated but the lock was not released"
    }
    $partialAfter = if ($null -ne $partial -and (Test-Path -LiteralPath $partial.FullName)) {
        $item = Get-Item -LiteralPath $partial.FullName
        [ordered]@{
            path = $item.FullName
            bytes = [long]$item.Length
            sha256 = (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        }
    }
    else { $null }
    $after = [ordered]@{
        type = "UNCLEAN_STOP_COMPLETED"
        pid = [int]$process.ProcessId
        completed_utc = [DateTime]::UtcNow.ToString("o")
        lock_released = $true
        partial_preserved = $partialAfter
        note = "no manifest record exists for this run; the partial stays for the next start to preserve"
    }
    Add-Content -LiteralPath $recoveryPath -Value ($after | ConvertTo-Json -Compress -Depth 4)

    "stopped_pid=$($process.ProcessId)"
    "stop_mode=unclean_forced"
    "lock_released=true"
    if ($null -ne $partialAfter) {
        "preserved_partial=$($partialAfter.path)"
        "preserved_bytes=$($partialAfter.bytes)"
        "preserved_sha256=$($partialAfter.sha256)"
    }
    exit 0
}
if (-not (Test-CollectorLockAvailable -Path $lockPath)) {
    throw "Collector exited but lock was not released"
}

$manifestLines = Get-Content -LiteralPath (Join-Path $root "manifest.jsonl") -Tail 20
$record = $manifestLines |
    ForEach-Object { $_ | ConvertFrom-Json } |
    Where-Object { [string]$_.collector_run_id -like "$($process.ProcessId)-*" } |
    Select-Object -Last 1
if ($null -eq $record) {
    throw "Graceful stop did not publish a manifest record for this PID"
}
$closedPath = Join-Path $root ([string]$record.path)
$file = Get-Item -LiteralPath $closedPath
$hash = (Get-FileHash -LiteralPath $closedPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($file.Length -ne [long]$record.bytes -or $hash -ne [string]$record.sha256) {
    throw "Closed segment failed size/hash verification"
}

"stopped_pid=$($process.ProcessId)"
"lock_released=true"
"closed_segment=$($record.path)"
"records=$($record.records)"
"bytes=$($record.bytes)"
"sha256_verified=true"
