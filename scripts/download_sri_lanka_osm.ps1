$ErrorActionPreference = "Stop"
$DataDirectory = Join-Path $PSScriptRoot "..\infrastructure\valhalla\data"
New-Item -ItemType Directory -Force -Path $DataDirectory | Out-Null
$Url = "https://download.geofabrik.de/asia/sri-lanka-latest.osm.pbf"
$Output = Join-Path $DataDirectory "sri-lanka-latest.osm.pbf"
Write-Host "Downloading Sri Lanka OSM extract from $Url"
Invoke-WebRequest -Uri $Url -OutFile $Output
$Hash = Get-FileHash -Algorithm SHA256 $Output
Write-Host "SHA256=$($Hash.Hash)"
