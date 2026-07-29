param(
    [int]$StartupTimeoutSeconds = 20
)

. (Join-Path $PSScriptRoot "collector_common.ps1")

$branch = (& git -C $script:RepositoryRoot branch --show-current).Trim()
$head = (& git -C $script:RepositoryRoot rev-parse HEAD).Trim()
$expectedMain = Get-ExpectedMainCommit
if ($branch -ne "main") {
    throw "Collector may start only from main; current branch is $branch"
}
if ($head -ne $expectedMain) {
    throw "Local main is not synchronized with origin/main"
}

$existing = @(Get-CollectorProcesses)
if ($existing.Count -ne 0) {
    throw "Collector already running; refusing a second instance"
}

$expected = Get-CollectorExpected
$python = (Get-Command python).Source
$arguments = @(
    "-m",
    "b26engine",
    "collect",
    "--segment-seconds",
    [string]$expected.segment_duration_seconds
)
$process = Start-Process `
    -FilePath $python `
    -ArgumentList $arguments `
    -WorkingDirectory $script:RepositoryRoot `
    -WindowStyle Hidden `
    -PassThru

$deadline = [DateTime]::UtcNow.AddSeconds($StartupTimeoutSeconds)
do {
    Start-Sleep -Milliseconds 500
    $live = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.Id)"
    if ($null -eq $live) {
        throw "Collector exited during startup"
    }
    $lockPath = Join-Path ([string]$expected.external_root) ([string]$expected.lock)
    $lock = Read-CollectorLock -Path $lockPath
    if (
        $null -ne $lock -and
        (Test-LockProcessIdentity -Lock $lock -Process $live)
    ) {
        break
    }
}
while ([DateTime]::UtcNow -lt $deadline)

if ($null -eq $lock -or -not (Test-LockProcessIdentity -Lock $lock -Process $live)) {
    throw "Collector did not acquire its identity-bound lock"
}
if ([string]$lock.collector_commit -ne $expectedMain) {
    throw "Collector lock commit differs from origin/main"
}
if ($lock.public_only -ne $true -or $lock.credentials_used -ne $false -or $lock.order_transmission -ne $false) {
    throw "Collector lock violates public-only invariants"
}

"started_pid=$($process.Id)"
"creation_time_utc=$($live.CreationDate.ToUniversalTime().ToString('o'))"
"collector_commit=$($lock.collector_commit)"
"mode=public_only"
