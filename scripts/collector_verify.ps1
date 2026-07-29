param(
    [switch]$AllowStopped,
    [switch]$AsJson
)

. (Join-Path $PSScriptRoot "collector_common.ps1")

$expected = Get-CollectorExpected
$root = [string]$expected.external_root
$lockPath = Join-Path $root ([string]$expected.lock)
$processes = @(Get-CollectorProcesses)
if (-not $AllowStopped -and $processes.Count -ne 1) {
    throw "Verification requires exactly one collector process"
}
if ($processes.Count -gt 1) {
    throw "Multiple collector processes detected"
}

$lock = Read-CollectorLock -Path $lockPath
$identityMatch = (
    $processes.Count -eq 1 -and
    $null -ne $lock -and
    (Test-LockProcessIdentity -Lock $lock -Process $processes[0])
)
if ($processes.Count -eq 1 -and -not $identityMatch) {
    throw "Collector PID/creation-time/command-line identity mismatch"
}

$last = Get-LastManifestRecord -Root $root
$manifestVerified = $false
$lastHashVerified = $false
if ($null -ne $last) {
    $closedPath = Join-Path $root ([string]$last.path)
    if (Test-Path -LiteralPath $closedPath -PathType Leaf) {
        $file = Get-Item -LiteralPath $closedPath
        $manifestVerified = $file.Length -eq [long]$last.bytes
        $computed = (Get-FileHash -LiteralPath $closedPath -Algorithm SHA256).Hash.ToLowerInvariant()
        $lastHashVerified = $computed -eq [string]$last.sha256
    }
}

$quality = Get-QualitySnapshot -Root $root
$startedNs = if ($null -ne $quality) { [long]$quality.started_time_ns } else { 0L }
$resyncEvents = @(
    Get-JsonlEventsSince -Path (Join-Path $root "resync.jsonl") -StartedNs $startedNs
)
$disconnectEvents = @(
    Get-JsonlEventsSince -Path (Join-Path $root "disconnects.jsonl") -StartedNs $startedNs
)
$gapResyncs = @(
    $resyncEvents | Where-Object { $_.reason -eq "SEQUENCE_GAP" }
).Count
$restErrors = if ($null -ne $quality) { [int]$quality.counters.rest_errors } else { 0 }
$gapClassification = if ($null -eq $quality -or [int]$quality.counters.depth_gaps -eq 0) {
    "NO_GAPS"
}
elseif ($gapResyncs -ge [int]$quality.counters.depth_gaps) {
    "SELF_HEALED_BY_PUBLIC_SNAPSHOT"
}
else {
    "GAPS_PENDING_REVIEW"
}
$disconnectClassification = if ($disconnectEvents.Count -eq 0) {
    "NONE_CURRENT_RUN"
}
else {
    "RECORDED_FAIL_CLOSED"
}
$active = if ($processes.Count -eq 1) {
    Get-ActiveSegment -Root $root -ProcessId ([int]$processes[0].ProcessId)
}
else {
    $null
}
$expectedMain = Get-ExpectedMainCommit
$collectorCommit = if ($null -ne $lock) { [string]$lock.collector_commit } else { $null }

$result = [ordered]@{
    schema = "collector-verification-v1"
    running = $processes.Count -eq 1
    identity_match = $identityMatch
    expected_main_commit = $expectedMain
    collector_commit = $collectorCommit
    collector_commit_matches_expected_main = (
        $null -ne $collectorCommit -and $collectorCommit -eq $expectedMain
    )
    public_only = if ($null -ne $lock) { $lock.public_only } else { $null }
    credentials_used = if ($null -ne $lock) { $lock.credentials_used } else { $null }
    order_transmission = if ($null -ne $lock) { $lock.order_transmission } else { $null }
    active_segment = $active
    last_closed_manifest_verified = $manifestVerified
    last_closed_hash_verified = $lastHashVerified
    gap_classification = $gapClassification
    gap_resync_events = $gapResyncs
    disconnect_classification = $disconnectClassification
    disconnect_events = $disconnectEvents.Count
    rest_errors = $restErrors
}

if ($AsJson) {
    $result | ConvertTo-Json -Depth 8
}
else {
    $result.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }
}
