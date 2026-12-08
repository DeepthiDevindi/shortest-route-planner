param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8003
)

$ErrorActionPreference = "Stop"
$RepositoryRoot = Split-Path -Parent $PSScriptRoot
$DataDirectory = Join-Path $RepositoryRoot "infrastructure\valhalla\data"
$FixtureDirectory = Join-Path $RepositoryRoot "backend\tests\fixtures"
$FixtureFile = Join-Path $FixtureDirectory "distance_only_network.osm"
$ConfigFile = Join-Path $DataDirectory "valhalla.json"
$AdminDatabase = Join-Path $DataDirectory "admins.sqlite"
$Image = "ghcr.io/valhalla/valhalla-scripted:3.9.3@sha256:d438516425e785442562852d2f38d048478b6895bb15850491b81332f85bc4be"
$TemporaryDirectory = Join-Path $env:TEMP ("srp-day3-fixture-" + [guid]::NewGuid().ToString("N"))
$ContainerName = "srp-day3-fixture-" + [guid]::NewGuid().ToString("N")
$ContainerId = $null
$PreviousLocation = Get-Location
$PreviousRunIntegration = $env:RUN_ROUTING_INTEGRATION
$PreviousFixtureUrl = $env:VALHALLA_FIXTURE_URL

function Invoke-DockerCommand {
    param([string[]]$Arguments)

    $PreviousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        $Output = & docker @Arguments 2>&1
        $ExitCode = $LASTEXITCODE
        return [pscustomobject]@{
            ExitCode = $ExitCode
            Output   = @($Output)
        }
    } finally {
        $ErrorActionPreference = $PreviousPreference
    }
}

if (-not (Test-Path -LiteralPath $FixtureFile)) {
    throw "Controlled OSM fixture not found at $FixtureFile."
}
foreach ($requiredFile in @($ConfigFile, $AdminDatabase)) {
    if (-not (Test-Path -LiteralPath $requiredFile)) {
        throw "Run the Day 2 tile build first; required file is missing: $requiredFile."
    }
}

$listener = [System.Net.Sockets.TcpListener]::new(
    [System.Net.IPAddress]::Loopback,
    $Port
)
try {
    $listener.Start()
} catch {
    throw "Fixture port $Port is already in use."
} finally {
    $listener.Stop()
}

$DockerInfo = Invoke-DockerCommand @("info", "--format", "{{.ServerVersion}}")
if ($DockerInfo.ExitCode -ne 0) {
    throw "Docker daemon is unavailable."
}

New-Item -ItemType Directory -Path $TemporaryDirectory | Out-Null
try {
    $Configuration = Get-Content -Raw -LiteralPath $ConfigFile | ConvertFrom-Json
    $Configuration.mjolnir.tile_dir = "/fixture/tiles"
    $Configuration.mjolnir.tile_extract = "/fixture/distance-only.tar"
    $Configuration.mjolnir.traffic_extract = "/fixture/traffic.tar"
    $Configuration.mjolnir.admin = "/sri_lanka/admins.sqlite"
    $Configuration.mjolnir.max_cache_size = 20000000
    $Configuration.mjolnir.id_table_size = 100000
    $Configuration.mjolnir.concurrency = "1"
    $Configuration.mjolnir.hierarchy = $false
    $Configuration.mjolnir.shortcuts = $false
    $Configuration.service_limits.max_distance_disable_hierarchy_culling = 500000
    $FixtureConfig = Join-Path $TemporaryDirectory "valhalla.json"
    $Utf8WithoutBom = New-Object -TypeName System.Text.UTF8Encoding -ArgumentList $false
    [System.IO.File]::WriteAllText(
        $FixtureConfig,
        ($Configuration | ConvertTo-Json -Depth 100),
        $Utf8WithoutBom
    )

    $DataMount = (Resolve-Path -LiteralPath $DataDirectory).Path
    $FixtureMount = (Resolve-Path -LiteralPath $FixtureDirectory).Path
    $BuildResult = Invoke-DockerCommand @(
        "run",
        "--rm",
        "--mount",
        "type=bind,source=$TemporaryDirectory,target=/fixture",
        "--mount",
        "type=bind,source=$FixtureMount,target=/input,readonly",
        "--mount",
        "type=bind,source=$DataMount,target=/sri_lanka,readonly",
        "--entrypoint",
        "valhalla_build_tiles",
        $Image,
        "--config",
        "/fixture/valhalla.json",
        "/input/distance_only_network.osm"
    )
    if ($BuildResult.ExitCode -ne 0) {
        $BuildResult.Output | Select-Object -Last 30 | Write-Host
        throw "Valhalla failed to build the controlled OSM fixture."
    }
    $BuildResult.Output |
        Where-Object { $_ -match "Finished with .* routable ways|Node Count|Directed Edge Count" } |
        Write-Host

    $RunResult = Invoke-DockerCommand @(
        "run",
        "--detach",
        "--name",
        $ContainerName,
        "--publish",
        "127.0.0.1:${Port}:8002",
        "--mount",
        "type=bind,source=$TemporaryDirectory,target=/fixture",
        "--mount",
        "type=bind,source=$DataMount,target=/sri_lanka,readonly",
        "--entrypoint",
        "valhalla_service",
        $Image,
        "/fixture/valhalla.json",
        "1"
    )
    if ($RunResult.ExitCode -ne 0) {
        $RunResult.Output | Write-Host
        throw "Valhalla fixture service failed to start."
    }
    $ContainerId = ($RunResult.Output | Select-Object -First 1).ToString().Trim()

    $FixtureUrl = "http://127.0.0.1:$Port"
    $Deadline = [DateTimeOffset]::UtcNow.AddSeconds(30)
    $Ready = $false
    while ([DateTimeOffset]::UtcNow -lt $Deadline) {
        try {
            $Status = Invoke-RestMethod -Uri "$FixtureUrl/status" -TimeoutSec 2
            if ($Status.version -eq "3.9.3") {
                $Ready = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    if (-not $Ready) {
        $Logs = Invoke-DockerCommand @("logs", "--tail", "80", $ContainerId)
        $Logs.Output | Write-Host
        throw "Valhalla fixture did not become ready within 30 seconds."
    }

    $env:RUN_ROUTING_INTEGRATION = "1"
    $env:VALHALLA_FIXTURE_URL = $FixtureUrl
    Set-Location (Join-Path $RepositoryRoot "backend")
    $TestResult = & uv run pytest -q tests/integration/test_controlled_fixture.py 2>&1
    if ($LASTEXITCODE -ne 0) {
        $TestResult | Write-Output
        throw "Controlled Valhalla integration tests failed."
    }
    $TestResult | Write-Output
} finally {
    $env:RUN_ROUTING_INTEGRATION = $PreviousRunIntegration
    $env:VALHALLA_FIXTURE_URL = $PreviousFixtureUrl
    Set-Location $PreviousLocation
    if ($ContainerId) {
        $null = Invoke-DockerCommand @("stop", $ContainerId)
        $null = Invoke-DockerCommand @("rm", $ContainerId)
    }
    if (Test-Path -LiteralPath $TemporaryDirectory) {
        Remove-Item -LiteralPath $TemporaryDirectory -Recurse -Force
    }
}
