param(
    [switch]$Rebuild,
    [ValidateRange(1, 240)]
    [int]$TimeoutMinutes = 120
)

$ErrorActionPreference = "Stop"
$RepositoryRoot = Split-Path -Parent $PSScriptRoot
$DataDirectory = Join-Path $RepositoryRoot "infrastructure\valhalla\data"
$PbfFile = Join-Path $DataDirectory "sri-lanka-latest.osm.pbf"
$TileArchive = Join-Path $DataDirectory "sri_lanka.tar"
$ValhallaConfigFile = Join-Path $DataDirectory "valhalla.json"
$MaxDistanceDisableHierarchyCullingMeters = 500000

function Invoke-DockerCommand {
    param([string[]]$Arguments)

    $PreviousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        $Output = & docker @Arguments 2>&1
        $ExitCode = $LASTEXITCODE
        return [pscustomobject]@{
            ExitCode = $ExitCode
            Output   = @($Output)
        }
    } finally {
        $ErrorActionPreference = $PreviousErrorActionPreference
    }
}

if (-not (Test-Path -LiteralPath $PbfFile)) {
    throw "Sri Lanka PBF not found. Run .\scripts\download_sri_lanka_osm.ps1 first."
}
if (-not $Rebuild -and (Test-Path -LiteralPath $TileArchive)) {
    Write-Host "Existing Valhalla tile archive found; startup will reuse it."
}

$DockerInfo = Invoke-DockerCommand @("info", "--format", "{{.ServerVersion}}")
if ($DockerInfo.ExitCode -ne 0) {
    throw "Docker daemon is unavailable. Start Docker Desktop and retry."
}

$PreviousForceRebuild = $env:VALHALLA_FORCE_REBUILD
$PreviousIgnorePbf = $env:VALHALLA_USE_TILES_IGNORE_PBF
try {
    if ($Rebuild) {
        $env:VALHALLA_FORCE_REBUILD = "True"
        $env:VALHALLA_USE_TILES_IGNORE_PBF = "False"
    } else {
        $env:VALHALLA_FORCE_REBUILD = "False"
        $env:VALHALLA_USE_TILES_IGNORE_PBF = "True"
    }

    $ComposeArgs = @("--profile", "routing", "up", "-d")
    if ($Rebuild) {
        $ComposeArgs += "--force-recreate"
    }
    $ComposeArgs += "valhalla"
    $ComposeCommandArgs = @("compose") + $ComposeArgs
    $ComposeResult = Invoke-DockerCommand $ComposeCommandArgs
    if ($ComposeResult.ExitCode -ne 0) {
        throw "Docker Compose could not start Valhalla."
    }

    $Deadline = [DateTimeOffset]::UtcNow.AddMinutes($TimeoutMinutes)
    $LastProgress = [DateTimeOffset]::UtcNow
    $ResetRebuildOptions = -not $Rebuild
    $Status = $null
    while ([DateTimeOffset]::UtcNow -lt $Deadline) {
        $StatusResult = Invoke-DockerCommand @(
            "compose", "--profile", "routing", "exec", "-T", "valhalla",
            "curl", "--fail", "--silent", "--show-error", "http://127.0.0.1:8002/status"
        )
        if ($StatusResult.ExitCode -eq 0) {
            try {
                $Status = ($StatusResult.Output -join [Environment]::NewLine) | ConvertFrom-Json
                if ($Status.version) {
                    if (-not $ResetRebuildOptions) {
                        $env:VALHALLA_FORCE_REBUILD = "False"
                        $env:VALHALLA_USE_TILES_IGNORE_PBF = "True"
                        $RestartResult = Invoke-DockerCommand @(
                            "compose", "--profile", "routing", "up", "-d", "--force-recreate", "valhalla"
                        )
                        if ($RestartResult.ExitCode -ne 0) {
                            throw "Valhalla rebuilt tiles but failed to restart with automatic rebuilding disabled."
                        }
                        $ResetRebuildOptions = $true
                        $Status = $null
                        continue
                    }
                    Write-Host "Valhalla status is available (version $($Status.version))."
                    break
                }
            } catch {
                Write-Warning "Valhalla returned status data that could not be parsed yet."
            }
        }

        if (([DateTimeOffset]::UtcNow - $LastProgress).TotalSeconds -ge 60) {
            Write-Host "Valhalla tile generation or startup is still in progress..."
            $LastProgress = [DateTimeOffset]::UtcNow
        }
        Start-Sleep -Seconds 10
    }

    if (-not $Status -or -not $Status.version) {
        throw "Valhalla did not become ready within $TimeoutMinutes minutes. Inspect with docker compose --profile routing logs valhalla."
    }

    if (-not (Test-Path -LiteralPath $ValhallaConfigFile)) {
        throw "Valhalla generated no configuration file at $ValhallaConfigFile."
    }
    $ValhallaConfig = Get-Content -Raw -LiteralPath $ValhallaConfigFile | ConvertFrom-Json
    $CurrentCullingLimit = $ValhallaConfig.service_limits.max_distance_disable_hierarchy_culling
    if ($CurrentCullingLimit -ne $MaxDistanceDisableHierarchyCullingMeters) {
        $ValhallaConfig.service_limits.max_distance_disable_hierarchy_culling =
            $MaxDistanceDisableHierarchyCullingMeters
        $ConfigJson = $ValhallaConfig | ConvertTo-Json -Depth 100
        $Utf8WithoutBom = New-Object -TypeName System.Text.UTF8Encoding -ArgumentList $false
        [System.IO.File]::WriteAllText($ValhallaConfigFile, $ConfigJson, $Utf8WithoutBom)

        $RestartResult = Invoke-DockerCommand @(
            "compose", "--profile", "routing", "restart", "valhalla"
        )
        if ($RestartResult.ExitCode -ne 0) {
            throw "Valhalla config was updated but the service could not be restarted."
        }

        $Status = $null
        $Deadline = [DateTimeOffset]::UtcNow.AddMinutes($TimeoutMinutes)
        while ([DateTimeOffset]::UtcNow -lt $Deadline) {
            $StatusResult = Invoke-DockerCommand @(
                "compose", "--profile", "routing", "exec", "-T", "valhalla",
                "curl", "--fail", "--silent", "--show-error", "http://127.0.0.1:8002/status"
            )
            if ($StatusResult.ExitCode -eq 0) {
                try {
                    $Status = ($StatusResult.Output -join [Environment]::NewLine) | ConvertFrom-Json
                    if ($Status.version) {
                        break
                    }
                } catch {
                    Write-Warning "Valhalla returned status data that could not be parsed yet."
                }
            }
            Start-Sleep -Seconds 10
        }
        if (-not $Status -or -not $Status.version) {
            throw "Valhalla did not restart with the configured hierarchy-culling limit."
        }
    }

    $LocateJson = '{"locations":[{"lat":6.9337271,"lon":79.8500803}]}'
    $LocateUrl = "http://127.0.0.1:8002/locate?json=$([Uri]::EscapeDataString($LocateJson))"
    $LocateResult = Invoke-DockerCommand @(
        "compose", "--profile", "routing", "exec", "-T", "valhalla",
        "curl", "--fail", "--silent", "--show-error", $LocateUrl
    )
    if ($LocateResult.ExitCode -ne 0) {
        throw "Valhalla could not locate Colombo Fort on its routing graph."
    }
    $LocateData = ($LocateResult.Output -join [Environment]::NewLine) | ConvertFrom-Json
    if (-not $LocateData -or -not $LocateData[0].edges) {
        throw "Valhalla has no routable graph edge near Colombo Fort."
    }
    Write-Host "Colombo Fort is snapped to $($LocateData[0].edges.Count) routing edge(s)."
    Write-Host "Persistent tile storage: $DataDirectory"
} finally {
    $env:VALHALLA_FORCE_REBUILD = $PreviousForceRebuild
    $env:VALHALLA_USE_TILES_IGNORE_PBF = $PreviousIgnorePbf
}
