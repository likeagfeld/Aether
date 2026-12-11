# online/service/install.ps1 -- the Aether Online helper on a Windows PC: a Scheduled Task that starts at log-on and
# runs aether_service.py (the helper, restarted if it stops, updated hourly but never in a call or a game).
# Needs Python 3.5 or newer from python.org ("Add python.exe to PATH", or pass -Python C:\path\to\python.exe).
#   powershell -ExecutionPolicy Bypass -File install.ps1 [-NetlinkDir C:\path\to\netlink] [-DryRun]
# -NetlinkDir: the folder holding eaudunord's netlink.py (the PC tunnel); its netlink_config.ini gets the [server:7926]
# block. Adds %LOCALAPPDATA%\aether-sbhelper and the task "Aether sbhelper"; uninstall.ps1 undoes all of it.
param([string]$NetlinkDir = "", [string]$Python = "", [switch]$DryRun)
$ErrorActionPreference = "Stop"

$Here = $PSScriptRoot
$Sb = Join-Path $Here "sbhelper.py"
if (-not (Test-Path $Sb)) { $Sb = Join-Path (Split-Path $Here) "switchboard\helper\sbhelper.py" }   # the vendored switchboard helper
$Theme = Join-Path $Here "aether_theme.json"                                                         # its companion page's Aether look
if (-not (Test-Path $Theme)) { $Theme = Join-Path (Split-Path $Sb) "themes\aether.json" }
$Svc = Join-Path $Here "aether_service.py"
foreach ($f in $Sb, $Svc) { if (-not (Test-Path $f)) { throw "$f is missing next to install.ps1" } }
$Root = if ($env:AETHER_HOME) { $env:AETHER_HOME } else { $env:LOCALAPPDATA }
$Dest = Join-Path $Root "aether-sbhelper"
$Task = "Aether sbhelper"
function Say($m) { Write-Output "aether-install: $m" }

if (-not $Python) {
    $c = Get-Command python -ErrorAction SilentlyContinue
    if (-not $c) { $c = Get-Command py -ErrorAction SilentlyContinue }
    if (-not $c) { throw "Python 3 is not installed: get it from python.org, then run this again" }
    $Python = $c.Source
}
$Exe = & $Python -c "import sys; print(sys.executable) if sys.version_info >= (3, 5) else sys.exit(1)" 2>$null
if ($LASTEXITCODE -ne 0 -or -not $Exe) { throw "$Python is not Python 3.5 or newer (the Store's python alias does not count: install python.org's)" }
$Pyw = Join-Path (Split-Path $Exe) "pythonw.exe"
if (-not (Test-Path $Pyw)) { $Pyw = $Exe }
$Arg = "-u `"$Dest\aether_service.py`" run -- --host 127.0.0.1 --port 20011 --udp-port 20011 --room -1 --web-port 7926 --web-host auto"
$Config = if ($NetlinkDir) { Join-Path $NetlinkDir "netlink_config.ini" } else { "" }

if ($DryRun) {
    Say "would copy sbhelper.py and aether_service.py to $Dest"
    if ($Config) { Say "would add [server:7926] -> 127.0.0.1:20011 to $Config (an old [server:199469] of ours repointed; a dated backup of the file first)" }
    Say "would: Register-ScheduledTask '$Task' at log-on of $env:USERNAME`: $Pyw $Arg"
    exit 0
}

# a running copy first (ending a task kills the runner; its job object takes the helper with it)
Stop-ScheduledTask -TaskName $Task -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -like "*$Dest*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

New-Item -ItemType Directory -Force $Dest | Out-Null
Copy-Item $Sb (Join-Path $Dest "sbhelper.py") -Force
Copy-Item $Svc (Join-Path $Dest "aether_service.py") -Force
if (Test-Path $Theme) {
    New-Item -ItemType Directory -Force (Join-Path $Dest "themes") | Out-Null
    Copy-Item $Theme (Join-Path $Dest "themes\aether.json") -Force
}
Set-Content (Join-Path $Dest "python.txt") $Exe
Say "helper in $Dest"

if ($Config) {
    & $Exe (Join-Path $Dest "aether_service.py") add-dial-code $Config --backup
    if ($LASTEXITCODE -ne 0) { throw "could not edit $Config" }
    Set-Content (Join-Path $Dest "netlink-config.txt") $Config
}

$action = New-ScheduledTaskAction -Execute $Pyw -Argument $Arg -WorkingDirectory $Dest
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $Task -Action $action -Trigger $trigger -Settings $settings -Force `
    -Description "Aether Online helper (dial code 7926)" | Out-Null
Start-ScheduledTask -TaskName $Task
Say "done: task '$Task' runs at log-on (logs: $Dest\aether_service.log). If Windows asks, allow Python on private networks."
