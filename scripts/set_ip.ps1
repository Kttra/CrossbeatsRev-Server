# set_ip.ps1 - point artemis + segatools at this PC's IP address.
# Keep this file in the scripts folder inside the game folder (for example C:\cxbs\scripts).
# It updates segatools.ini and artemis\config\core.yaml in the game folder, one folder up.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\set_ip.ps1                 (auto-detects this PC's LAN IP, asks to confirm)
#         powershell -ExecutionPolicy Bypass -File scripts\set_ip.ps1 192.168.1.50    (use a specific IP)
#         powershell -ExecutionPolicy Bypass -File scripts\set_ip.ps1 -DryRun         (show what would change, write nothing)
param(
    [string]$NewIP,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot   # the game folder (this script lives in <game folder>\scripts)
$coreYaml = Join-Path $root 'artemis\config\core.yaml'
$segaIni  = Join-Path $root 'segatools.ini'

function Test-Ipv4([string]$s) {
    $ip = $null
    return ([System.Net.IPAddress]::TryParse($s, [ref]$ip) -and $s -match '^\d{1,3}(\.\d{1,3}){3}$')
}

# ---- work out the new IP -----------------------------------------------------
if (-not $NewIP) {
    $detected = $null
    try {
        $detected = (Get-NetIPConfiguration |
            Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } |
            Select-Object -First 1).IPv4Address.IPAddress
    } catch {}
    if ($detected) {
        $answer = Read-Host "Detected LAN IP $detected. Press Enter to use it, or type another IP"
        $NewIP = if ($answer) { $answer } else { $detected }
    } else {
        $NewIP = Read-Host 'Could not auto-detect an IP. Enter the IP to use'
    }
}
$NewIP = $NewIP.Trim()

if (-not (Test-Ipv4 $NewIP)) { throw "'$NewIP' is not a valid IPv4 address." }
if ($NewIP -match '^127\.' -or $NewIP -eq '0.0.0.0') {
    throw 'segatools rejects 127.x.x.x / localhost, use the real LAN IP.'
}

# ---- what each file needs ------------------------------------------------------
# Each entry: regex, replacement. ${1}/${2} keep the text around the IP untouched.
$jobs = @(
    @{ File = $coreYaml; Rules = @(
        @{ Rx = '(?m)^(\s*listen_address:\s*")[^"\r\n]*(")'; Rep = '${1}' + $NewIP + '${2}' },  # server + aimedb
        @{ Rx = '(?m)^(\s*hostname:\s*")[^"\r\n]*(")';       Rep = '${1}' + $NewIP + '${2}' }
    )},
    @{ File = $segaIni; Rules = @(
        @{ Rx = '(?m)^(default=)[^\r\n]*';       Rep = '${1}' + $NewIP },                   # [dns]
        @{ Rx = '(?m)^(title=http://)[^\r\n]*';  Rep = '${1}' + $NewIP }
    )}
)

$utf8 = New-Object System.Text.UTF8Encoding($false)
foreach ($job in $jobs) {
    $f = $job.File
    if (-not (Test-Path $f)) { Write-Warning "Missing: $f (skipped)"; continue }

    $old = [System.IO.File]::ReadAllText($f)
    $new = $old
    foreach ($r in $job.Rules) { $new = [regex]::Replace($new, $r.Rx, $r.Rep) }

    if ($new -eq $old) { Write-Host "No change needed: $f"; continue }

    Write-Host "Updating: $f"
    # show the changed lines
    $oldLines = $old -split "`r?`n"; $newLines = $new -split "`r?`n"
    for ($i = 0; $i -lt $oldLines.Count; $i++) {
        if ($oldLines[$i] -ne $newLines[$i]) { Write-Host ("  - " + $oldLines[$i].Trim()); Write-Host ("  + " + $newLines[$i].Trim()) }
    }
    if (-not $DryRun) {
        Copy-Item $f "$f.bak_ip" -Force
        [System.IO.File]::WriteAllText($f, $new, $utf8)
    }
}

if ($DryRun) { Write-Host "`nDry run only, nothing was written." }
else { Write-Host "`nDone. Restart artemis, and allow inbound TCP 80, 8443, and 22345 in Windows Firewall if the game can't connect." }
