$ErrorActionPreference = "Stop"

$DataDirectory = Join-Path $PSScriptRoot "..\infrastructure\valhalla\data"
$PbfUrl = "https://download.geofabrik.de/asia/sri-lanka-latest.osm.pbf"
$ChecksumUrl = "$PbfUrl.md5"
$Output = Join-Path $DataDirectory "sri-lanka-latest.osm.pbf"
$Partial = "$Output.part"
$ChecksumFile = "$Output.md5.part"
$MetadataFile = Join-Path $DataDirectory "dataset_metadata.json"

if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue)) {
    throw "curl.exe is required to download and resume the OSM extract."
}

New-Item -ItemType Directory -Force -Path $DataDirectory | Out-Null

Write-Host "Fetching Geofabrik checksum: $ChecksumUrl"
& curl.exe --fail --location --silent --show-error --retry 3 --max-time 60 `
    --output $ChecksumFile $ChecksumUrl
if ($LASTEXITCODE -ne 0) {
    throw "Unable to download the Geofabrik checksum (curl exit code $LASTEXITCODE)."
}

$ChecksumText = Get-Content -Raw -Path $ChecksumFile
if ($ChecksumText -notmatch '^\s*(?<md5>[0-9a-fA-F]{32})\s+') {
    throw "The Geofabrik checksum response had an unexpected format."
}
$ExpectedMd5 = $Matches.md5.ToLowerInvariant()

$ShouldDownload = $true
if (Test-Path -LiteralPath $Output) {
    $ExistingMd5 = (Get-FileHash -Algorithm MD5 -LiteralPath $Output).Hash.ToLowerInvariant()
    if ($ExistingMd5 -eq $ExpectedMd5) {
        $ShouldDownload = $false
        Write-Host "Existing Sri Lanka extract matches the current Geofabrik checksum."
    } else {
        Write-Host "Existing extract does not match the current checksum; retaining it until the replacement verifies."
    }
}

$ResolvedUrl = $PbfUrl
$DownloadedUtc = [DateTimeOffset]::UtcNow.ToString("o")
if ($ShouldDownload) {
    Write-Host "Downloading or resuming Sri Lanka OSM extract (approximately 140 MB)."
    $ResolvedUrl = & curl.exe --fail --location --silent --show-error --retry 3 `
        --retry-all-errors --retry-delay 2 --continue-at - --max-time 1800 `
        --write-out "%{url_effective}" --output $Partial $PbfUrl
    if ($LASTEXITCODE -ne 0) {
        throw "PBF download failed (curl exit code $LASTEXITCODE); the partial file is retained for resuming."
    }
    if (-not (Test-Path -LiteralPath $Partial) -or (Get-Item -LiteralPath $Partial).Length -lt 1000000) {
        throw "Downloaded PBF is missing or unexpectedly small; the existing dataset was not replaced."
    }
    $DownloadedMd5 = (Get-FileHash -Algorithm MD5 -LiteralPath $Partial).Hash.ToLowerInvariant()
    if ($DownloadedMd5 -ne $ExpectedMd5) {
        Remove-Item -LiteralPath $Partial -Force
        throw "PBF checksum mismatch; the incomplete replacement was discarded and the existing dataset was preserved."
    }
    Move-Item -LiteralPath $Partial -Destination $Output -Force
} elseif (Test-Path -LiteralPath $MetadataFile) {
    try {
        $OldMetadata = Get-Content -Raw -LiteralPath $MetadataFile | ConvertFrom-Json
        if ($OldMetadata.downloaded_utc) {
            $DownloadedUtc = $OldMetadata.downloaded_utc
        }
        if ($OldMetadata.resolved_source_url) {
            $ResolvedUrl = $OldMetadata.resolved_source_url
        }
    } catch {
        Write-Warning "Existing metadata is invalid and will be regenerated."
    }
}

if ($ResolvedUrl -match '^http://download\.geofabrik\.de/') {
    $SecureUrl = $ResolvedUrl -replace '^http://', 'https://'
    & curl.exe --fail --silent --show-error --head --max-time 30 $SecureUrl | Out-Null
    if ($LASTEXITCODE -eq 0) {
        $ResolvedUrl = $SecureUrl
    } else {
        Write-Warning "Geofabrik's resolved URL was reachable only over HTTP; the PBF was still verified against the upstream checksum."
    }
}

$File = Get-Item -LiteralPath $Output
$Md5 = (Get-FileHash -Algorithm MD5 -LiteralPath $Output).Hash.ToLowerInvariant()
$Sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $Output).Hash.ToLowerInvariant()
if ($Md5 -ne $ExpectedMd5) {
    throw "Final PBF does not match the current Geofabrik checksum."
}

$SnapshotDate = $null
if ($ResolvedUrl -match 'sri-lanka-(?<date>\d{6})\.osm\.pbf') {
    $SnapshotDate = "20$($Matches.date.Substring(0, 2))-$($Matches.date.Substring(2, 2))-$($Matches.date.Substring(4, 2))"
}
$Metadata = [ordered]@{
    dataset = "Sri Lanka OpenStreetMap PBF"
    source_url = $PbfUrl
    resolved_source_url = $ResolvedUrl
    upstream_checksum_url = $ChecksumUrl
    upstream_checksum_algorithm = "MD5"
    upstream_checksum = $ExpectedMd5
    local_sha256 = $Sha256
    size_bytes = $File.Length
    size_megabytes = [math]::Round($File.Length / 1MB, 2)
    snapshot_date = $SnapshotDate
    downloaded_utc = $DownloadedUtc
    verified_utc = [DateTimeOffset]::UtcNow.ToString("o")
}
$Metadata | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $MetadataFile -Encoding utf8
Remove-Item -LiteralPath $ChecksumFile -Force -ErrorAction SilentlyContinue

Write-Host "Verified file: $($File.FullName)"
Write-Host "Size: $($Metadata.size_megabytes) MiB ($($File.Length) bytes)"
Write-Host "Snapshot date: $SnapshotDate"
Write-Host "Upstream MD5: $ExpectedMd5"
Write-Host "Local SHA-256: $Sha256"
Write-Host "Metadata: $MetadataFile"
