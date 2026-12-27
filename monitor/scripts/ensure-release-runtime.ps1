# Prepare dist/GnBotsMonitor-Release for local runs (same layout as GitHub release).

param(
    [switch]$Quiet
)

$ErrorActionPreference = "Stop"
$MonitorRoot = Split-Path -Parent $PSScriptRoot
$ReleaseDir = Join-Path $MonitorRoot "dist\GnBotsMonitor-Release"

if (-not (Test-Path (Join-Path $ReleaseDir "Sentinel.exe"))) {
    throw "Release folder not built. Run: monitor\build\build.ps1"
}

$devConfig = Join-Path $MonitorRoot "config.json"
$releaseConfig = Join-Path $ReleaseDir "config.json"
$exampleConfig = Join-Path $ReleaseDir "config.example.json"

if (Test-Path $devConfig) {
    if (-not (Test-Path $releaseConfig)) {
        Copy-Item -LiteralPath $devConfig -Destination $releaseConfig -Force
    } else {
        $devTime = (Get-Item -LiteralPath $devConfig).LastWriteTimeUtc
        $releaseTime = (Get-Item -LiteralPath $releaseConfig).LastWriteTimeUtc
        if ($devTime -gt $releaseTime) {
            Copy-Item -LiteralPath $devConfig -Destination $releaseConfig -Force
        } elseif ($releaseTime -gt $devTime) {
            Copy-Item -LiteralPath $releaseConfig -Destination $devConfig -Force
        }
    }
} elseif (-not (Test-Path $releaseConfig) -and (Test-Path $exampleConfig)) {
    Copy-Item -LiteralPath $exampleConfig -Destination $releaseConfig -Force
}

New-Item -ItemType Directory -Path (Join-Path $ReleaseDir "logs") -Force | Out-Null

if (-not $Quiet) {
    Write-Host "Using release runtime: $ReleaseDir"
}

Write-Output $ReleaseDir
