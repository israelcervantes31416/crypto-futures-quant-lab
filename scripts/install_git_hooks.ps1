Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$hook = Join-Path $repositoryRoot ".githooks\pre-push"
if (-not (Test-Path -LiteralPath $hook -PathType Leaf)) {
    throw "Missing pre-push hook: $hook"
}

& git -C $repositoryRoot config --local core.hooksPath .githooks
if ($LASTEXITCODE -ne 0) {
    throw "Unable to configure core.hooksPath"
}
$configured = (& git -C $repositoryRoot config --local --get core.hooksPath).Trim()
if ($configured -ne ".githooks") {
    throw "core.hooksPath verification failed"
}

"core.hooksPath=$configured"
"pre_push_hook=$hook"
"bypass=ALLOW_CANONICAL_MAIN_PUSH=1"
