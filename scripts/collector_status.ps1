param(
    [switch]$AsJson
)

. (Join-Path $PSScriptRoot "collector_common.ps1")

$expected = Get-CollectorExpected
$root = [string]$expected.external_root
$lockPath = Join-Path $root ([string]$expected.lock)
$processes = @(Get-CollectorProcesses)
$lock = Read-CollectorLock -Path $lockPath
$quality = Get-QualitySnapshot -Root $root
$lastClosed = Get-LastManifestRecord -Root $root
$expectedMain = Get-ExpectedMainCommit
$collectorCommit = if ($null -ne $lock) { [string]$lock.collector_commit } else { $null }

$state = if ($processes.Count -eq 0) {
    "STOPPED"
}
elseif ($processes.Count -eq 1) {
    "RUNNING"
}
else {
    "ERROR_MULTIPLE_INSTANCES"
}

$identities = @($processes | ForEach-Object { Get-ProcessIdentity -Process $_ })
$identityMatch = (
    $processes.Count -eq 1 -and
    $null -ne $lock -and
    (Test-LockProcessIdentity -Lock $lock -Process $processes[0])
)
$active = if ($processes.Count -eq 1) {
    Get-ActiveSegment -Root $root -ProcessId ([int]$processes[0].ProcessId)
}
else {
    $null
}

$result = [ordered]@{
    schema = "collector-status-v1"
    state = $state
    expected_main_commit = $expectedMain
    collector_commit = $collectorCommit
    collector_commit_matches_expected_main = (
        $null -ne $collectorCommit -and $collectorCommit -eq $expectedMain
    )
    process_count = $processes.Count
    processes = $identities
    lock_path = $lockPath
    lock_present = $null -ne $lock
    lock_process_identity_match = $identityMatch
    lock = $lock
    active_segment = $active
    last_closed_segment = $lastClosed
    quality = $quality
}

if ($AsJson) {
    $result | ConvertTo-Json -Depth 10
}
else {
    "state=$state"
    "process_count=$($processes.Count)"
    "identity_match=$identityMatch"
    "expected_main_commit=$expectedMain"
    "collector_commit=$collectorCommit"
    "collector_commit_matches_expected_main=$($null -ne $collectorCommit -and $collectorCommit -eq $expectedMain)"
    if ($processes.Count -eq 1) {
        "pid=$($processes[0].ProcessId)"
        "creation_time_utc=$($processes[0].CreationDate.ToUniversalTime().ToString('o'))"
    }
    if ($null -ne $active) {
        "active_segment=$($active.path)"
        "active_segment_bytes=$($active.bytes)"
    }
    if ($null -ne $lastClosed) {
        "last_closed_segment=$($lastClosed.path)"
        "last_closed_records=$($lastClosed.records)"
    }
    if ($null -ne $quality) {
        "messages=$($quality.counters.messages)"
        "gaps=$($quality.counters.depth_gaps)"
        "disconnects=$($quality.counters.disconnects)"
        "rest_errors=$($quality.counters.rest_errors)"
    }
}
