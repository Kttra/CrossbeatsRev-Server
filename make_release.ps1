# make_release.ps1 - bundle everything into a release zip that users can extract into their game folder.
#
# Before running this, build segatools once (cd segatools; .\docker-build.bat). This script
# takes inject.exe, cxbhook.dll and the DEVICE files from segatools\build\zip\cxb.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File make_release.ps1
#   powershell -ExecutionPolicy Bypass -File make_release.ps1 -Version 1.0     (writes release-1.0.zip)
#
# Output: release\release.zip (or release\release-<Version>.zip)
#
# What goes into the zip (the layout of the game folder):
#   artemis\            the server, with a default config\ made from example_config
#   scripts\            set_ip.bat/.ps1, db_backup.ps1, db_restore.ps1
#   DEVICE\             ca.crt, billing.pub
#   crossbeats_sunrise.bat, segatools.ini, inject.exe, cxbhook.dll, Rev_v11_patched.exe,
#   CommIo.dll, CommIo.dll.orig
#   README.md
#
# Does not include: real artemis\config (database password, aimedb key), venv, logs,
# __pycache__, .git folders, Docker files, database backups.
param(
    [string]$Version,
    [string]$OutDir,
    [switch]$KeepStaging
)

$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
if (-not $OutDir) { $OutDir = Join-Path $repo 'release' }

$zipName = if ($Version) { "release-$Version.zip" } else { 'release.zip' }
$zipPath = Join-Path $OutDir $zipName
$staging = Join-Path $OutDir 'staging'

$artemis = Join-Path $repo 'artemis'
$scripts = Join-Path $repo 'scripts'
$built   = Join-Path $repo 'segatools\build\zip\cxb'

# ---- check that everything we need exists ---------------------------------------
$required = @(
    (Join-Path $artemis 'index.py'),
    (Join-Path $artemis 'example_config\core.yaml'),
    (Join-Path $scripts 'crossbeats_sunrise.bat'),
    (Join-Path $scripts 'set_ip.bat'),
    (Join-Path $scripts 'set_ip.ps1'),
    (Join-Path $scripts 'db_backup.ps1'),
    (Join-Path $scripts 'db_restore.ps1'),
    (Join-Path $scripts 'segatools.ini'),
    (Join-Path $scripts 'Rev_v11_patched.exe'),
    (Join-Path $scripts 'CommIo.dll'),
    (Join-Path $scripts 'CommIo.dll.orig'),
    (Join-Path $built 'inject.exe'),
    (Join-Path $built 'cxbhook.dll'),
    (Join-Path $built 'DEVICE\ca.crt'),
    (Join-Path $built 'DEVICE\billing.pub'),
    (Join-Path $repo 'README.md')
)
$missing = $required | Where-Object { -not (Test-Path $_) }
if ($missing) {
    $list = ($missing | ForEach-Object { "  $_" }) -join "`n"
    throw "Missing files:`n$list`n`nIf the segatools files are missing, build segatools first (cd segatools; .\docker-build.bat)."
}

# ---- start from a clean staging folder -------------------------------------------
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
if (Test-Path $staging) { Remove-Item $staging -Recurse -Force }
New-Item -ItemType Directory -Force -Path $staging | Out-Null

# ---- artemis (without secrets, venv, logs, git folders, Docker files) -------------
Write-Host 'Copying artemis...'
$excludeDirs = @('.git', '.vs', 'venv', 'logs', 'config', 'cert', 'deliver') | ForEach-Object { Join-Path $artemis $_ }
$excludeDirs += '__pycache__'
$excludeFiles = @('.gitignore', '.gitattributes', 'Dockerfile', 'docker-compose.yml', 'entrypoint.sh', '*.log*', '*.pyc')
robocopy $artemis (Join-Path $staging 'artemis') /E /NFL /NDL /NJH /NJS /NP /XD $excludeDirs /XF $excludeFiles | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy failed copying artemis (exit code $LASTEXITCODE)." }

# default config, made from the example (the user only has to fill in a few values)
$configDst = Join-Path $staging 'artemis\config'
New-Item -ItemType Directory -Force -Path $configDst | Out-Null
Copy-Item (Join-Path $artemis 'example_config\*') -Destination $configDst -Recurse

# only the stock certificates / keys
$certDst = Join-Path $staging 'artemis\cert'
New-Item -ItemType Directory -Force -Path $certDst | Out-Null
foreach ($f in 'billing.key', 'server.key', 'server.pem') {
    $p = Join-Path $artemis "cert\$f"
    if (Test-Path $p) { Copy-Item $p $certDst } else { Write-Warning "artemis\cert\$f not found, leaving it out." }
}

# ---- scripts folder ----------------------------------------------------------------
Write-Host 'Copying scripts...'
$scriptsDst = Join-Path $staging 'scripts'
New-Item -ItemType Directory -Force -Path $scriptsDst | Out-Null
$notInScripts = @('crossbeats_sunrise.bat', 'segatools.ini', 'Rev_v11_patched.exe', 'CommIo.dll', 'CommIo.dll.orig')   # these go in the game folder itself
Get-ChildItem $scripts -File |
    Where-Object { $_.Name -notin $notInScripts -and $_.Name -notlike 'aime_backup*.sql' -and $_.Name -notlike '*.bak_ip' } |
    Copy-Item -Destination $scriptsDst

# ---- game folder files -------------------------------------------------------------
Write-Host 'Copying game folder files...'
Copy-Item (Join-Path $scripts 'crossbeats_sunrise.bat') $staging
Copy-Item (Join-Path $scripts 'segatools.ini') $staging
Copy-Item (Join-Path $scripts 'Rev_v11_patched.exe') $staging
Copy-Item (Join-Path $scripts 'CommIo.dll') $staging
Copy-Item (Join-Path $scripts 'CommIo.dll.orig') $staging
Copy-Item (Join-Path $built 'inject.exe') $staging
Copy-Item (Join-Path $built 'cxbhook.dll') $staging
Copy-Item (Join-Path $repo 'README.md') $staging

$deviceDst = Join-Path $staging 'DEVICE'
New-Item -ItemType Directory -Force -Path $deviceDst | Out-Null
Copy-Item (Join-Path $built 'DEVICE\ca.crt') $deviceDst
Copy-Item (Join-Path $built 'DEVICE\billing.pub') $deviceDst

# ---- last check: nothing private slipped in ----------------------------------------
$unwanted = Get-ChildItem $staging -Recurse -Force -File |
    Where-Object { $_.Name -like 'aime_backup*' -or $_.Name -like '*.bak*' -or $_.Name -like '*.log*' -or $_.Name -eq 'aime.txt' }
if ($unwanted) {
    $list = ($unwanted | ForEach-Object { "  $($_.FullName)" }) -join "`n"
    throw "These files should not be in a release:`n$list"
}

# ---- zip it ------------------------------------------------------------------------
Write-Host "Creating $zipPath ..."
Add-Type -AssemblyName System.IO.Compression.FileSystem
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
[System.IO.Compression.ZipFile]::CreateFromDirectory($staging, $zipPath, [System.IO.Compression.CompressionLevel]::Optimal, $false)

$fileCount = (Get-ChildItem $staging -Recurse -File).Count
$sizeMb = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
$topLevel = (Get-ChildItem $staging | Sort-Object { -not $_.PSIsContainer }, Name | ForEach-Object { if ($_.PSIsContainer) { "$($_.Name)\" } else { $_.Name } })

if (-not $KeepStaging) { Remove-Item $staging -Recurse -Force }

Write-Host ''
Write-Host "Done: $zipPath ($fileCount files, $sizeMb MB)"
Write-Host 'Top level of the zip:'
$topLevel | ForEach-Object { Write-Host "  $_" }
