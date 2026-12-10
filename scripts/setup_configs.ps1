# setup_configs.ps1 - set up the artemis + segatools configs for this PC: the server IP address and the database password.
# Keep this file in the scripts folder inside the game folder (for example C:\cxbs\scripts).
# It updates segatools.ini and artemis\config\core.yaml in the game folder, one folder up:
#   IP address         segatools.ini ([dns] default and title) and core.yaml (server listen_address and hostname)
#   database password  core.yaml (database: password), the password of the 'aime' user you created in MariaDB
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\setup_configs.ps1                 (auto-detects this PC's LAN IP, asks to confirm, then asks for the database password)
#         powershell -ExecutionPolicy Bypass -File scripts\setup_configs.ps1 192.168.1.50    (use a specific IP)
#         powershell -ExecutionPolicy Bypass -File scripts\setup_configs.ps1 -DryRun         (show what would change, write nothing)
#         powershell -ExecutionPolicy Bypass -File scripts\setup_configs.ps1 -DbPassword xyz (skip the password prompt)
param(
    [string]$NewIP,
    [string]$DbPassword,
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

function ConvertFrom-Secure([System.Security.SecureString]$s) {
    $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
}

# never print the database password to the console
function Hide-Secret([string]$line) {
    return ($line -replace '(?i)(\bpassword:\s*")(?:[^"\\]|\\.)*(")', '${1}********${2}')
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

# ---- work out the database password ----------------------------------------------
# Typed hidden. Leave it empty to keep the password already in core.yaml.
if (-not $PSBoundParameters.ContainsKey('DbPassword')) {
    $p1 = Read-Host 'Database password for the aime user (the one you set in MariaDB). Press Enter to leave it unchanged' -AsSecureString
    $DbPassword = ConvertFrom-Secure $p1
}
# inside a double-quoted YAML string a backslash or a double quote has to be escaped
$yamlPw = if ($DbPassword) { $DbPassword.Replace('\', '\\').Replace('"', '\"') } else { $null }

# ---- what each file needs ------------------------------------------------------
# Each rule: a regex plus either a replacement string (Rep) or a script block (Eval).
# ${1}/${2} keep the text around the value untouched.
$coreRules = @(
    @{ Rx = '(?m)^(\s*listen_address:\s*")[^"\r\n]*(")'; Rep = '${1}' + $NewIP + '${2}' },  # server + aimedb
    @{ Rx = '(?m)^(\s*hostname:\s*")[^"\r\n]*(")';       Rep = '${1}' + $NewIP + '${2}' }
)
if ($DbPassword) {
    # the password line inside the database: section (a script block, so characters like $ in the password are safe)
    $coreRules += @{
        Rx   = '(?ms)(^database:.*?^[ \t]+password:[ \t]*")(?:[^"\\\r\n]|\\.)*(")'
        Eval = { param($m) $m.Groups[1].Value + $yamlPw + $m.Groups[2].Value }.GetNewClosure()
    }
}

$jobs = @(
    @{ File = $coreYaml; Rules = $coreRules },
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
    foreach ($r in $job.Rules) {
        if ($r.Eval) { $new = [regex]::Replace($new, $r.Rx, [System.Text.RegularExpressions.MatchEvaluator]$r.Eval) }
        else         { $new = [regex]::Replace($new, $r.Rx, $r.Rep) }
    }

    if ($new -eq $old) { Write-Host "No change needed: $f"; continue }

    Write-Host "Updating: $f"
    # show the changed lines (the password is masked)
    $oldLines = $old -split "`r?`n"; $newLines = $new -split "`r?`n"
    for ($i = 0; $i -lt $oldLines.Count; $i++) {
        if ($oldLines[$i] -ne $newLines[$i]) {
            Write-Host ("  - " + (Hide-Secret $oldLines[$i].Trim()))
            Write-Host ("  + " + (Hide-Secret $newLines[$i].Trim()))
        }
    }
    if (-not $DryRun) {
        Copy-Item $f "$f.bak_setup" -Force
        [System.IO.File]::WriteAllText($f, $new, $utf8)
    }
}

if ($DryRun) { Write-Host "`nDry run only, nothing was written." }
else { Write-Host "`nDone. Backups of the changed files were saved as .bak_setup. Restart artemis, and allow inbound TCP 80, 8443, and 22345 in Windows Firewall if the game can't connect." }
