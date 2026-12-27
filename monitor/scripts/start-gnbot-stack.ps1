# Starts the headless monitor stack and launches GnBots.
# Run via StartGnBotStack.bat (handles UAC elevation).

param(
    [switch]$Quiet,
    [switch]$Elevated,
    [string]$StatusFile = ""
)

$ErrorActionPreference = "Stop"
$MonitorRoot = Split-Path -Parent $PSScriptRoot
$ConfigPath = Join-Path $MonitorRoot "config.json"
$WatcherScript = Join-Path $PSScriptRoot "stack-watcher.ps1"
$StartScript = Join-Path $PSScriptRoot "start-stack.ps1"
$GnBotsScript = Join-Path $PSScriptRoot "gnbots-process.ps1"
$LogDir = Join-Path $MonitorRoot "logs"
$LogFile = Join-Path $LogDir "stack-start.log"

. (Join-Path $PSScriptRoot "gnbots-elevation.ps1")

function Write-Info([string]$Message) {
    if (-not (Test-Path $LogDir)) {
        New-Item -ItemType Directory -Path $LogDir | Out-Null
    }
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    try {
        Add-Content -Path $LogFile -Value $line -ErrorAction Stop
    } catch {}
    if ($StatusFile) {
        try {
            Set-Content -Path $StatusFile -Value $Message -Encoding UTF8 -ErrorAction Stop
        } catch {}
    }
    if (-not $Quiet) {
        Write-Host $Message
    }
}

function Sync-ReleaseConfigFromDashboard {
    # The packaged app and monitor\config.json are two copies of the same
    # settings. Keep the copy that was saved last so a Nightly Dev selection
    # is not replaced by an older stable file on the next startup.
    $releaseName = Split-Path -Leaf $MonitorRoot
    $parentName = Split-Path -Leaf (Split-Path -Parent $MonitorRoot)
    if ($releaseName -ne "GnBotsMonitor-Release" -or $parentName -ne "dist") { return }
    $dashboardConfig = Join-Path (Split-Path -Parent (Split-Path -Parent $MonitorRoot)) "config.json"
    if (-not (Test-Path -LiteralPath $dashboardConfig)) { return }
    if (-not (Test-Path -LiteralPath $ConfigPath)) {
        Copy-Item -LiteralPath $dashboardConfig -Destination $ConfigPath -Force
        Write-Info "Created release config from dashboard config."
        return
    }
    $dashboardFull = (Resolve-Path -LiteralPath $dashboardConfig).Path
    $localFull = (Resolve-Path -LiteralPath $ConfigPath).Path
    if ($dashboardFull -eq $localFull) { return }
    $dashboardTime = (Get-Item -LiteralPath $dashboardConfig).LastWriteTimeUtc
    $localTime = (Get-Item -LiteralPath $ConfigPath).LastWriteTimeUtc
    if ($dashboardTime -gt $localTime) {
        Copy-Item -LiteralPath $dashboardConfig -Destination $ConfigPath -Force
        Write-Info "Using newer dashboard config for the startup program."
    } elseif ($localTime -gt $dashboardTime) {
        Copy-Item -LiteralPath $ConfigPath -Destination $dashboardConfig -Force
        Write-Info "Keeping newer release config for the startup program."
    }
}

function Get-Config {
    Sync-ReleaseConfigFromDashboard
    if (-not (Test-Path $ConfigPath)) {
        throw "Missing config.json at $ConfigPath"
    }
    return Get-Content $ConfigPath -Raw | ConvertFrom-Json
}

function Resolve-StartupProvider([object]$Config) {
    $raw = ""
    if ($Config -and $Config.bot_provider) {
        $raw = ([string]$Config.bot_provider).Trim().ToLower()
    }
    if ($raw -eq "frostguard" -or $raw -eq "gnbots") { return $raw }
    $providerScript = Join-Path $PSScriptRoot "frostguard-process.ps1"
    if (Test-Path -LiteralPath $providerScript) {
        try {
            $detected = [string](& $providerScript -Action Provider | ConvertFrom-Json).provider
            if ($detected -eq "frostguard" -or $detected -eq "gnbots") { return $detected }
        } catch {
            Write-Info "Could not read the active program: $($_.Exception.Message)"
        }
    }
    return "gnbots"
}

function Test-ProcessElevated([int]$ProcessId) {
    if ($ProcessId -le 0) { return $false }
    if (-not ("Sentinel_ProcessElevation" -as [type])) {
        Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class Sentinel_ProcessElevation {
    [DllImport("kernel32.dll")]
    static extern IntPtr OpenProcess(uint access, bool inherit, int pid);
    [DllImport("advapi32.dll", SetLastError=true)]
    static extern bool OpenProcessToken(IntPtr proc, uint access, out IntPtr token);
    [DllImport("advapi32.dll", SetLastError=true)]
    static extern bool GetTokenInformation(IntPtr token, int cls, out int elev, int len, out int ret);
    [DllImport("kernel32.dll")]
    static extern bool CloseHandle(IntPtr handle);
    public static bool IsElevated(int pid) {
        IntPtr proc = OpenProcess(0x1000, false, pid);
        if (proc == IntPtr.Zero) return false;
        try {
            IntPtr token;
            if (!OpenProcessToken(proc, 0x0008, out token)) return false;
            try {
                int elev;
                int ret;
                if (!GetTokenInformation(token, 20, out elev, 4, out ret)) return false;
                return elev != 0;
            } finally { CloseHandle(token); }
        } finally { CloseHandle(proc); }
    }
}
"@ -ErrorAction Stop
    }
    return [Sentinel_ProcessElevation]::IsElevated($ProcessId)
}

function Get-CommandArguments([string]$CommandLine, [string]$ExePath) {
    if (-not $CommandLine) { return @() }
    if (-not ("Sentinel_CommandLineSplit" -as [type])) {
        Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class Sentinel_CommandLineSplit {
    [DllImport("shell32.dll", SetLastError=true)]
    static extern IntPtr CommandLineToArgvW([MarshalAs(UnmanagedType.LPWStr)] string cmd, out int argc);
    [DllImport("kernel32.dll")]
    static extern IntPtr LocalFree(IntPtr hMem);
    public static string[] Split(string commandLine) {
        int argc;
        IntPtr argv = CommandLineToArgvW(commandLine, out argc);
        if (argv == IntPtr.Zero) return new string[0];
        try {
            string[] args = new string[argc];
            for (int i = 0; i < argc; i++) {
                IntPtr item = Marshal.ReadIntPtr(argv, i * IntPtr.Size);
                args[i] = Marshal.PtrToStringUni(item);
            }
            return args;
        } finally { LocalFree(argv); }
    }
}
"@ -ErrorAction Stop
    }
    $parts = @([Sentinel_CommandLineSplit]::Split($CommandLine))
    if ($parts.Count -le 1) { return @() }
    return @($parts | Select-Object -Skip 1)
}

function Get-DashboardWorkDir([string]$ExePath, [string[]]$Arguments) {
    $runsApp = $false
    foreach ($arg in $Arguments) {
        if ($arg -and $arg -like "*app.py") {
            $runsApp = $true
            if ([IO.Path]::IsPathRooted($arg)) { return (Split-Path -Parent $arg) }
        }
    }
    if ($runsApp) {
        $appHere = Join-Path $MonitorRoot "app.py"
        if (Test-Path -LiteralPath $appHere) { return $MonitorRoot }
        $devApp = Join-Path (Split-Path -Parent (Split-Path -Parent $MonitorRoot)) "app.py"
        if (Test-Path -LiteralPath $devApp) { return (Split-Path -Parent $devApp) }
    }
    if ($ExePath) { return (Split-Path -Parent $ExePath) }
    return $MonitorRoot
}

function Get-PortOwnerPid([int]$Port) {
    # Get-NetTCPConnection does not see this listener. netstat does, and the
    # accepting process owns the local side of connections on the dashboard port.
    $counts = @{}
    foreach ($line in @(netstat.exe -ano -p tcp)) {
        if ($line -notmatch ":$Port\s") { continue }
        if ($line -match "^\s*TCP\s+\S+:$Port\s+\S+\s+(\S+)\s+(\d+)\s*$") {
            $pidValue = [int]$Matches[2]
            if ($pidValue -le 0) { continue }
            if ($Matches[1] -eq "LISTENING") { return $pidValue }
            if (-not $counts.ContainsKey($pidValue)) { $counts[$pidValue] = 0 }
            $counts[$pidValue]++
        }
    }
    $best = 0
    $bestCount = 0
    foreach ($key in @($counts.Keys)) {
        if ([int]$counts[$key] -gt $bestCount) {
            $best = [int]$key
            $bestCount = [int]$counts[$key]
        }
    }
    return $best
}

function Restart-UnelevatedDashboard([int]$Port) {
    if (-not (Test-IsAdmin)) {
        Write-Info "Dashboard elevate skipped: this startup is not Administrator."
        return $false
    }
    $ownerPid = Get-PortOwnerPid $Port
    if ($ownerPid -le 0) {
        Write-Info "No dashboard process found on port $Port."
        return $false
    }
    $already = Test-ProcessElevated $ownerPid
    Write-Info "Dashboard on port $Port is PID $ownerPid elevated=$already."
    if ($already) { return $false }

    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$ownerPid" -ErrorAction SilentlyContinue
    $exe = if ($proc) { [string]$proc.ExecutablePath } else { "" }
    if (-not $exe -or -not (Test-Path -LiteralPath $exe)) {
        Write-Info "Dashboard PID $ownerPid is not elevated, and its program path could not be read."
        return $false
    }
    $argList = @(Get-CommandArguments -CommandLine ([string]$proc.CommandLine) -ExePath $exe)
    $workDir = Get-DashboardWorkDir -ExePath $exe -Arguments $argList
    Write-Info "Restarting dashboard PID $ownerPid as Administrator ($exe)."
    Stop-Process -Id $ownerPid -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
    $startParams = @{
        FilePath         = $exe
        WorkingDirectory = $workDir
        WindowStyle      = "Hidden"
    }
    if ($argList.Count -gt 0) { $startParams.ArgumentList = $argList }
    Start-Process @startParams | Out-Null
    Start-Sleep -Seconds 2
    $newPid = Get-PortOwnerPid $Port
    if ($newPid -gt 0) {
        $newElevated = Test-ProcessElevated $newPid
        Write-Info "Replacement dashboard PID $newPid elevated=$newElevated."
        return [bool]$newElevated
    }
    Write-Info "Replacement dashboard has not opened port $Port yet."
    return $true
}

function Test-MonitorHealthy([int]$Port) {
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/api/ping" -UseBasicParsing -TimeoutSec 5
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Stop-StaleWatchers {
    $lock = Join-Path $LogDir "watcher.lock"
    $keepPid = 0
    if (Test-Path $lock) {
        $keepPid = [int](Get-Content $lock -ErrorAction SilentlyContinue)
    }

    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*stack-watcher.ps1*" } |
        ForEach-Object {
            $wpid = [int]$_.ProcessId
            if ($wpid -gt 0 -and $wpid -ne $keepPid) {
                Write-Info "Stopping stale watcher PID $wpid"
                Stop-Process -Id $wpid -Force -ErrorAction SilentlyContinue
            }
        }
}

function Stop-StaleLaunchers {
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*start-stack.ps1*" } |
        ForEach-Object {
            $lpid = [int]$_.ProcessId
            if ($lpid -gt 0 -and $lpid -ne $PID) {
                Write-Info "Stopping stale monitor launcher PID $lpid"
                Stop-Process -Id $lpid -Force -ErrorAction SilentlyContinue
            }
        }
}

function Start-Watcher {
    $lock = Join-Path $LogDir "watcher.lock"
    if (Test-Path $lock) {
        $watcherPid = [int](Get-Content $lock -ErrorAction SilentlyContinue)
        if ($watcherPid -gt 0 -and (Get-Process -Id $watcherPid -ErrorAction SilentlyContinue)) {
            Write-Info "Watcher already running (PID $watcherPid)."
            return $watcherPid
        }
    }

    Write-Info "Starting headless watcher ..."
    . (Join-Path $PSScriptRoot "hidden-powershell.ps1")
    $proc = Start-HiddenPowerShellFile -ScriptPath $WatcherScript -WorkingDirectory $MonitorRoot

    Start-Sleep -Seconds 3

    if (Test-Path $lock) {
        $watcherPid = [int](Get-Content $lock -ErrorAction SilentlyContinue)
        if ($watcherPid -gt 0) {
            Write-Info "Watcher started (PID $watcherPid)."
            return $watcherPid
        }
    }

    $watcherProc = Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*stack-watcher.ps1*" } |
        Select-Object -First 1
    if ($watcherProc) {
        $wpid = [int]$watcherProc.ProcessId
        Write-Info "Watcher process started (PID $wpid)."
        return $wpid
    }

    throw "Watcher did not start."
}

function Wait-MonitorHealthy([int]$Port, [int]$TimeoutSeconds) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        if (Test-MonitorHealthy $Port) { return $true }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    return $false
}

$config = Get-Config
$dashboardPort = [int]$config.dashboard_port
if ($dashboardPort -le 0) { $dashboardPort = 8787 }
$activeProvider = Resolve-StartupProvider $config
Write-Info "Startup program from config: $activeProvider"

$elevation = Get-GnBotsElevationInfo -Config $config -MonitorRoot $MonitorRoot
Write-Info "Stack start (elevated=$Elevated admin=$($elevation.isAdmin) requiresAdmin=$($elevation.requiresAdmin))"

if ($elevation.requiresAdmin -and -not $elevation.isAdmin) {
    throw "Not running as Administrator. Use StartGnBotStack.bat and approve UAC."
}

Stop-StaleWatchers
Stop-StaleLaunchers
Write-Info "Preparing services..."
Start-Watcher | Out-Null

Write-Info "Ensuring monitor on port $dashboardPort ..."
$relaunchedElevated = $false
if ($elevation.isAdmin) {
    $relaunchedElevated = Restart-UnelevatedDashboard $dashboardPort
}
if (-not $relaunchedElevated) {
    $ownerPid = Get-PortOwnerPid $dashboardPort
    $ownerElevated = ($ownerPid -gt 0) -and (Test-ProcessElevated $ownerPid)
    if ($elevation.isAdmin -and (Test-MonitorHealthy $dashboardPort) -and -not $ownerElevated) {
        Write-Info "Dashboard is still not Administrator. Replacing it with the elevated monitor ..."
        & $StartScript -Quiet -ForceRestart
    } elseif (Test-MonitorHealthy $dashboardPort) {
        & $StartScript -Quiet
    } else {
        & $StartScript -Quiet -ForceRestart
    }
}
if ($LASTEXITCODE -ne 0) {
    Write-Info "start-stack.ps1 returned exit $LASTEXITCODE (continuing if monitor is healthy)."
}

if (-not (Wait-MonitorHealthy $dashboardPort 60)) {
    $msg = "Monitor did not become healthy on port $dashboardPort. Check logs\monitor.log"
    Write-Info $msg
    throw $msg
}

$FrostguardScript = Join-Path $PSScriptRoot "frostguard-process.ps1"
$restartedFrostguard = $false
if ($activeProvider -eq "frostguard" -and (Test-Path $FrostguardScript)) {
    try {
        $restarted = & $FrostguardScript -Action StartIfRestartRequested | ConvertFrom-Json
        $restartedFrostguard = [bool]$restarted.requested
        if ($restartedFrostguard) {
            Write-Info "Launching Frostguard ..."
            Write-Info "Frostguard restart result: started=$($restarted.started)"
        }
    } catch {
        Write-Info "Frostguard launch check failed: $($_.Exception.Message)"
    }
}

if ($activeProvider -eq "frostguard") {
    if ($restartedFrostguard) {
        $launchResult = "frostguard"
        $launchExit = 0
    } else {
        Write-Info "Launching Frostguard ..."
        $launchResult = & $FrostguardScript -Action Start
        $launchExit = $LASTEXITCODE
    }
} else {
    Write-Info "Launching GnBots ..."
    $launchResult = & $GnBotsScript -Action Start
    $launchExit = $LASTEXITCODE
}
Write-Info "Launch result (exit $launchExit): $launchResult"
if (-not $Quiet) {
    Write-Host $launchResult
}

if ($launchExit -ne 0) {
    Write-Info "Startup launch returned exit $launchExit (monitor may still be running)."
}

Write-Info "Stack is up. Monitor: http://127.0.0.1:$dashboardPort"
if (-not $Quiet) {
    Write-Host "Stack is up. Monitor: http://127.0.0.1:$dashboardPort"
    Write-Host "Watcher stays running in the background."
    Write-Host "Logs: $LogFile"
}

$trayScript = Join-Path $PSScriptRoot "start-tray.ps1"
if (Test-Path $trayScript) {
    try {
        & $trayScript -Quiet | Out-Null
        Write-Info "Tray icon started."
    } catch {
        Write-Info "Tray icon start failed: $($_.Exception.Message)"
    }
}

exit 0
