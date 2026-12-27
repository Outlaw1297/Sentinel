# Start, stop, or inspect Frostguard.exe for Sentinel stack exit and restart.
# Stop and start run only for an explicit action. Status and Provider never kill a process.

param(
    [ValidateSet("Provider", "Status", "Health", "Start", "Stop", "StopIfActive", "MarkRestartIfRunning", "StartIfRestartRequested")]
    [string]$Action = "Status"
)

$ErrorActionPreference = "Continue"
$MonitorRoot = Split-Path -Parent $PSScriptRoot
$ConfigPath = Join-Path $MonitorRoot "config.json"
$LogDir = Join-Path $MonitorRoot "logs"
$RestartFlag = Join-Path $LogDir "restart-frostguard.flag"

function Read-MonitorConfig {
    if (-not (Test-Path $ConfigPath)) { return $null }
    try {
        return Get-Content $ConfigPath -Raw | ConvertFrom-Json
    } catch {
        return $null
    }
}

function Get-ProcessName([object]$Config, [string]$Key, [string]$Fallback) {
    $value = ""
    if ($Config -and $Config.$Key) { $value = [string]$Config.$Key }
    if (-not $value) { return $Fallback }
    return $value
}

function Test-NamedProcess([string]$Name) {
    if (-not $Name) { return $false }
    return $null -ne (Get-Process -Name $Name -ErrorAction SilentlyContinue | Select-Object -First 1)
}

function Get-FrostguardChannel([object]$Config) {
    $raw = "stable"
    if ($Config -and $Config.frostguard_channel) {
        $raw = ([string]$Config.frostguard_channel).Trim().ToLower()
    }
    if ($raw -eq "nightly_dev") { return "nightly_dev" }
    if ($raw -eq "nightly") { return "nightly" }
    return "stable"
}

function Get-FrostguardAppName([object]$Config) {
    $channel = Get-FrostguardChannel $Config
    $default = switch ($channel) {
        "nightly_dev" { "Frostguard Nightly Dev" }
        "nightly" { "Frostguard Nightly" }
        default { "Frostguard" }
    }
    $raw = ""
    if ($Config -and $Config.frostguard_process_name) { $raw = [string]$Config.frostguard_process_name }
    if ($raw.ToLower().EndsWith(".exe")) { $raw = $raw.Substring(0, $raw.Length - 4).Trim() }
    $folded = $raw.ToLower()
    $known = @("frostguard", "frostguard nightly", "frostguard nightly dev")
    if (-not $raw -or ($known -contains $folded)) { return $default }
    return $raw
}

function Get-ExeInstallChannel([string]$Path) {
    if (-not $Path) { return $null }
    $folder = [IO.Path]::GetFileName([IO.Path]::GetDirectoryName($Path))
    $stem = [IO.Path]::GetFileNameWithoutExtension($Path)
    if ($folder -ieq "Frostguard Nightly Dev" -or $stem -ieq "Frostguard Nightly Dev") { return "nightly_dev" }
    if ($folder -ieq "Frostguard Nightly" -or $stem -ieq "Frostguard Nightly") { return "nightly" }
    if ($folder -ieq "Frostguard" -or $stem -ieq "Frostguard") { return "stable" }
    return $null
}

function Get-ActiveBotProvider([object]$Config) {
    $raw = "gnbots"
    if ($Config -and $Config.bot_provider) {
        $raw = ([string]$Config.bot_provider).Trim().ToLower()
    }
    if ($raw -eq "frostguard" -or $raw -eq "gnbots") { return $raw }
    $gnbots = Get-ProcessName $Config "gnbots_process_name" "GnBots"
    $frostguard = Get-FrostguardAppName $Config
    if (Test-NamedProcess $gnbots) { return "gnbots" }
    if (Test-NamedProcess $frostguard) { return "frostguard" }
    return "gnbots"
}

function Resolve-FrostguardExe([object]$Config) {
    $channel = Get-FrostguardChannel $Config
    if ($Config -and $Config.frostguard_exe) {
        $explicit = [string]$Config.frostguard_exe
        if ($explicit -and (Test-Path -LiteralPath $explicit)) {
            $detected = Get-ExeInstallChannel $explicit
            if (-not $detected -or $detected -eq $channel) { return $explicit }
        }
    }
    $name = Get-FrostguardAppName $Config
    $local = [Environment]::GetFolderPath("LocalApplicationData")
    if ($local) {
        $candidate = Join-Path $local (Join-Path $name "$name.exe")
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}

function Stop-FrostguardProcess([string]$Name) {
    if (-not (Test-NamedProcess $Name)) { return $false }
    $exe = if ($Name.EndsWith(".exe")) { $Name } else { "$Name.exe" }
    & taskkill.exe /F /IM $exe /T 2>$null | Out-Null
    Start-Sleep -Milliseconds 400
    return -not (Test-NamedProcess $Name)
}

function Write-Result([hashtable]$Body) {
    $Body | ConvertTo-Json -Compress
}

function Get-FrostguardBridgePort([object]$Config) {
    $workspace = ""
    if ($Config -and $Config.frostguard_workspace) { $workspace = [string]$Config.frostguard_workspace }
    if ($workspace) {
        $props = Join-Path $workspace "watcher\telegram-watcher.properties"
        if (Test-Path -LiteralPath $props) {
            foreach ($line in @(Get-Content -LiteralPath $props -ErrorAction SilentlyContinue)) {
                if ($line -match '^\s*localPort\s*[=:]\s*(\d+)\s*$') {
                    return [int]$Matches[1]
                }
            }
        }
    }
    if ($Config -and $Config.frostguard_local_port) {
        try { return [int]$Config.frostguard_local_port } catch {}
    }
    return 0
}

function Test-FrostguardBridge([int]$Port) {
    if ($Port -le 0) { return $false }
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/pid" -UseBasicParsing -TimeoutSec 3
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Use-BotStopSuppress([string]$Which) {
    $suppress = Join-Path $PSScriptRoot "gnbots-suppress.ps1"
    if (-not (Test-Path $suppress)) { return }
    . $suppress
    if ($Which -eq "Set") {
        Set-GnBotsUserStopSuppressed $MonitorRoot 120
    } else {
        Clear-GnBotsUserStopSuppressed $MonitorRoot
    }
}

$config = Read-MonitorConfig
$provider = Get-ActiveBotProvider $config
$processName = Get-FrostguardAppName $config
$running = Test-NamedProcess $processName

switch ($Action) {
    "Provider" {
        Write-Result @{ provider = $provider; process = $processName; running = [bool]$running }
    }
    "Status" {
        Write-Result @{ provider = $provider; process = $processName; running = [bool]$running }
    }
    "Health" {
        $port = Get-FrostguardBridgePort $config
        $bridge = $false
        if ($running) { $bridge = Test-FrostguardBridge $port }
        Write-Result @{
            provider = $provider
            process = $processName
            running = [bool]$running
            bridgeHealthy = [bool]$bridge
        }
    }
    "Start" {
        $started = $false
        if ($provider -eq "frostguard") {
            Use-BotStopSuppress "Clear"
            if (Test-NamedProcess $processName) {
                $started = $true
            } else {
                $exe = Resolve-FrostguardExe $config
                if ($exe) {
                    Start-Process -FilePath $exe -WorkingDirectory (Split-Path -Parent $exe) | Out-Null
                    Start-Sleep -Milliseconds 400
                    $started = Test-NamedProcess $processName
                }
            }
        }
        Write-Result @{
            provider = $provider
            started = [bool]$started
            running = [bool](Test-NamedProcess $processName)
        }
    }
    "Stop" {
        $stopped = $false
        if ($provider -eq "frostguard" -and $running) {
            Use-BotStopSuppress "Set"
            $stopped = Stop-FrostguardProcess $processName
        }
        Write-Result @{
            provider = $provider
            stopped = [bool]$stopped
            running = [bool](Test-NamedProcess $processName)
        }
    }
    "StopIfActive" {
        $handled = $provider -eq "frostguard"
        $stopped = $false
        if ($handled -and $running) {
            $stopped = Stop-FrostguardProcess $processName
        }
        Write-Result @{
            provider = $provider
            handled = [bool]$handled
            running = [bool]$running
            stopped = [bool]$stopped
        }
    }
    "MarkRestartIfRunning" {
        $marked = $false
        if ($provider -eq "frostguard" -and $running) {
            if (-not (Test-Path $LogDir)) {
                New-Item -ItemType Directory -Path $LogDir | Out-Null
            }
            Set-Content -Path $RestartFlag -Value (Get-Date -Format "o") -Encoding ASCII
            Stop-FrostguardProcess $processName | Out-Null
            $marked = $true
        }
        Write-Result @{ provider = $provider; marked = [bool]$marked }
    }
    "StartIfRestartRequested" {
        $started = $false
        $requested = Test-Path $RestartFlag
        if ($requested) {
            Remove-Item $RestartFlag -Force -ErrorAction SilentlyContinue
        }
        if ($provider -eq "frostguard" -and $requested) {
            Use-BotStopSuppress "Clear"
            if (Test-NamedProcess $processName) {
                $started = $true
            } else {
                $exe = Resolve-FrostguardExe $config
                if ($exe) {
                    Start-Process -FilePath $exe -WorkingDirectory (Split-Path -Parent $exe) | Out-Null
                    Start-Sleep -Milliseconds 400
                    $started = Test-NamedProcess $processName
                }
            }
        }
        Write-Result @{
            provider = $provider
            requested = [bool]$requested
            started = [bool]$started
        }
    }
}

exit 0
