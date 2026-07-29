Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$branch = (& git -C $repositoryRoot branch --show-current).Trim()
$head = (& git -C $repositoryRoot rev-parse HEAD).Trim()
$divergence = ((& git -C $repositoryRoot rev-list --left-right --count "HEAD...origin/main").Trim() -split "\s+")
$trackedStatus = @(& git -C $repositoryRoot status --short --untracked-files=no)
$collector = & (Join-Path $PSScriptRoot "collector_status.ps1") -AsJson | ConvertFrom-Json

$b25 = Get-Content -LiteralPath (
    Join-Path $repositoryRoot "docs\gates\b25\evidence\B25_TRAIN_RESULT.json"
) -Raw | ConvertFrom-Json
$b26 = Get-Content -LiteralPath (
    Join-Path $repositoryRoot "docs\gates\b26\evidence\confirmation_2\B26_CONFIRMATION_2_TRAIN_RESULT.json"
) -Raw | ConvertFrom-Json
$validation = Get-Content -LiteralPath (
    Join-Path $repositoryRoot "docs\gates\b26\evidence\B26_FINAL_VALIDATION_2026-07-28.json"
) -Raw | ConvertFrom-Json

"branch=$branch"
"head=$head"
"origin_divergence_ahead=$($divergence[0]) behind=$($divergence[1])"
"tracked_status=$($(if ($trackedStatus.Count -eq 0) { 'CLEAN' } else { 'DIRTY' }))"
"collector_state=$($collector.state)"
"collector_process_count=$($collector.process_count)"
"collector_lock_identity=$($collector.lock_process_identity_match)"
"collector_expected_main_commit=$($collector.expected_main_commit)"
"collector_commit=$($collector.collector_commit)"
"collector_commit_matches_expected_main=$($collector.collector_commit_matches_expected_main)"
if ($null -ne $collector.active_segment) {
    "active_segment=$($collector.active_segment.path)"
    "active_segment_bytes=$($collector.active_segment.bytes)"
}
if ($null -ne $collector.last_closed_segment) {
    "last_closed_segment=$($collector.last_closed_segment.path)"
}
if ($null -ne $collector.quality) {
    "gaps=$($collector.quality.counters.depth_gaps)"
    "disconnects=$($collector.quality.counters.disconnects)"
}
"train_b25=$($b25.classification)"
"train_b26=$($b26.classification)"
"validation_opened=$($validation.validation_opened)"
"test_opened=$($validation.test_opened)"
"profitable_strategy_demonstrated=$($b26.profitable_strategy_demonstrated)"
