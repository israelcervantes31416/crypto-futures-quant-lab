Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$script:RepositoryRoot = [IO.Path]::GetFullPath(
    (Join-Path $PSScriptRoot "..")
)
$script:ExpectedPath = Join-Path $script:RepositoryRoot "runtime\collector.expected.json"

function Get-CollectorExpected {
    Get-Content -LiteralPath $script:ExpectedPath -Raw | ConvertFrom-Json
}

function Get-ExpectedMainCommit {
    $commit = (& git -C $script:RepositoryRoot rev-parse origin/main).Trim()
    if ($LASTEXITCODE -ne 0 -or $commit -notmatch "^[0-9a-f]{40}$") {
        throw "Unable to derive expected commit from origin/main"
    }
    return $commit
}

function Get-CollectorProcesses {
    @(
        Get-CimInstance Win32_Process |
            Where-Object {
                $_.CommandLine -match "(?i)-m\s+b26engine\s+collect(?:\s|$)"
            }
    )
}

function Read-CollectorLock {
    param([Parameter(Mandatory)][string]$Path)

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        return $null
    }
    try {
        return Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
    }
    catch {
        $stream = [IO.File]::Open(
            $Path,
            [IO.FileMode]::Open,
            [IO.FileAccess]::Read,
            [IO.FileShare]::ReadWrite
        )
        $reader = $null
        try {
            [void]$stream.Seek(1, [IO.SeekOrigin]::Begin)
            $reader = [IO.StreamReader]::new($stream)
            return ("{" + $reader.ReadToEnd()) | ConvertFrom-Json
        }
        finally {
            if ($null -ne $reader) {
                $reader.Dispose()
            }
            else {
                $stream.Dispose()
            }
        }
    }
}

function Test-CollectorLockAvailable {
    param([Parameter(Mandatory)][string]$Path)

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        return $true
    }
    $stream = [IO.File]::Open(
        $Path,
        [IO.FileMode]::Open,
        [IO.FileAccess]::ReadWrite,
        [IO.FileShare]::ReadWrite
    )
    try {
        $stream.Lock(0, 1)
        $stream.Unlock(0, 1)
        return $true
    }
    catch {
        return $false
    }
    finally {
        $stream.Dispose()
    }
}

function Get-ProcessIdentity {
    param([Parameter(Mandatory)]$Process)

    [ordered]@{
        pid = [int]$Process.ProcessId
        creation_time_utc = $Process.CreationDate.ToUniversalTime().ToString("o")
        command_line = [string]$Process.CommandLine
    }
}

function Test-LockProcessIdentity {
    param(
        [Parameter(Mandatory)]$Lock,
        [Parameter(Mandatory)]$Process
    )

    $created = if ($Lock.created_utc -is [DateTime]) {
        [DateTimeOffset]::new([DateTime]$Lock.created_utc)
    }
    elseif ($Lock.created_utc -is [DateTimeOffset]) {
        [DateTimeOffset]$Lock.created_utc
    }
    else {
        [DateTimeOffset]::Parse(
            [string]$Lock.created_utc,
            [Globalization.CultureInfo]::InvariantCulture,
            [Globalization.DateTimeStyles]::RoundtripKind
        )
    }
    $processCreated = [DateTimeOffset]$Process.CreationDate
    $creationDelta = [Math]::Abs(
        ($created.ToUniversalTime() - $processCreated.ToUniversalTime()).TotalSeconds
    )
    return (
        [int]$Lock.pid -eq [int]$Process.ProcessId -and
        $creationDelta -le 5 -and
        [string]$Process.CommandLine -match "(?i)-m\s+b26engine\s+collect(?:\s|$)"
    )
}

function Get-LastManifestRecord {
    param([Parameter(Mandatory)][string]$Root)

    $manifestPath = Join-Path $Root "manifest.jsonl"
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        return $null
    }
    $line = Get-Content -LiteralPath $manifestPath -Tail 1
    if ([string]::IsNullOrWhiteSpace($line)) {
        return $null
    }
    return $line | ConvertFrom-Json
}

function Get-ActiveSegment {
    param(
        [Parameter(Mandatory)][string]$Root,
        [Parameter(Mandatory)][int]$ProcessId
    )

    $segmentRoot = Join-Path $Root "segments"
    if (-not (Test-Path -LiteralPath $segmentRoot -PathType Container)) {
        return $null
    }
    $match = @(
        Get-ChildItem -LiteralPath $segmentRoot -File -Filter "*.partial" |
            Where-Object { $_.Name -match "-$ProcessId-" } |
            Sort-Object LastWriteTimeUtc -Descending
    ) | Select-Object -First 1
    if ($null -eq $match) {
        return $null
    }
    return [ordered]@{
        path = $match.FullName
        bytes = $match.Length
        last_write_utc = $match.LastWriteTimeUtc.ToString("o")
    }
}

function Get-QualitySnapshot {
    param([Parameter(Mandatory)][string]$Root)

    $path = Join-Path $Root "quality-current.json"
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        return $null
    }
    return Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
}

function Get-JsonlEventsSince {
    param(
        [Parameter(Mandatory)][string]$Path,
        [Parameter(Mandatory)][long]$StartedNs
    )

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        return @()
    }
    $events = @()
    foreach ($line in [IO.File]::ReadLines($Path)) {
        if ([string]::IsNullOrWhiteSpace($line)) {
            continue
        }
        $record = $line | ConvertFrom-Json
        if ([long]$record.receive_time_ns -ge $StartedNs) {
            $events += $record
        }
    }
    return $events
}
