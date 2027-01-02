# make_release.ps1 - bundle everything into release zips that users can extract into their game folder.
#
# Segatools is built with Docker first (the same thing segatools\docker-build.bat does, but without its
# "pause" at the end), so Docker Desktop must be running. This script then takes inject.exe,
# cxbhook.dll and the DEVICE files from segatools\build\zip\cxb, and segatools.ini from
# segatools\dist\cxb (the file the segatools build packages, so edit it there). Add
# -SkipSegatoolsBuild to skip the Docker build and use the existing output in segatools\build.
#
# Usage (or run make_release.bat, which asks for the version and then runs this script):
#   powershell -ExecutionPolicy Bypass -File make_release.ps1
#   powershell -ExecutionPolicy Bypass -File make_release.ps1 -Version 1.0.0     (writes crossbeats-rev-server-v1.0.0.zip and crossbeats-rev-server-v1.0.0-update.zip)
#   powershell -ExecutionPolicy Bypass -File make_release.ps1 -Version 1.0.0 -SkipSegatoolsBuild
#
# Output (two zips, in the release folder):
#   crossbeats-rev-server-v<Version>.zip         full package, for new installs
#   crossbeats-rev-server-v<Version>-update.zip  same contents minus artemis\config\core.yaml and
#                                                segatools.ini, so people who already have working
#                                                configs can extract it over their install without
#                                                their configs being overwritten
# Without -Version the names are crossbeats-rev-server.zip and crossbeats-rev-server-update.zip.
#
# What goes into the full zip (the layout of the game folder):
#   artemis\            the server, with a default config\ made from example_config
#   scripts\            config_setup.bat/.ps1, db_setup.bat/.ps1, db_backup.ps1, db_restore.ps1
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
    [switch]$SkipSegatoolsBuild,
    [switch]$KeepStaging
)

$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
if (-not $OutDir) { $OutDir = Join-Path $repo 'release' }

$baseName = if ($Version) { "crossbeats-rev-server-v$($Version.TrimStart('v', 'V'))" } else { 'crossbeats-rev-server' }
$zipName = "$baseName.zip"
$zipPath = Join-Path $OutDir $zipName
$updateZipName = "$baseName-update.zip"
$updateZipPath = Join-Path $OutDir $updateZipName
$staging = Join-Path $OutDir 'staging'

# files left out of the update zip (paths relative to the zip root) so existing configs are never overwritten
$configFiles = @('artemis\config\core.yaml', 'segatools.ini')

$artemis = Join-Path $repo 'artemis'
$scripts = Join-Path $repo 'scripts'
$built   = Join-Path $repo 'segatools\build\zip\cxb'
$segaDist = Join-Path $repo 'segatools\dist\cxb'

# ---- build segatools (Docker) -------------------------------------------------------
if ($SkipSegatoolsBuild) {
    Write-Host 'Skipping the segatools build (-SkipSegatoolsBuild), using the existing output in segatools\build.'
} else {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'docker was not found. Install and start Docker Desktop, or run with -SkipSegatoolsBuild to use the existing segatools build.'
    }
    $segatoolsDir = Join-Path $repo 'segatools'
    $dockerImage = 'djhackers/segatools-build:latest'
    Write-Host 'Building segatools (Docker)...'
    Push-Location $segatoolsDir
    try {
        docker build . -t $dockerImage
        if ($LASTEXITCODE -ne 0) { throw "docker build failed (exit code $LASTEXITCODE)." }
        docker run --rm -v "${segatoolsDir}:/segatools" --name segatools-build $dockerImage
        if ($LASTEXITCODE -ne 0) { throw "The segatools build failed (exit code $LASTEXITCODE)." }
    } finally {
        Pop-Location
    }
    Write-Host 'segatools build finished.'
}

# ---- check that everything we need exists ---------------------------------------
$required = @(
    (Join-Path $artemis 'index.py'),
    (Join-Path $artemis 'example_config\core.yaml'),
    (Join-Path $scripts 'crossbeats_sunrise.bat'),
    (Join-Path $scripts 'config_setup.bat'),
    (Join-Path $scripts 'config_setup.ps1'),
    (Join-Path $scripts 'db_setup.bat'),
    (Join-Path $scripts 'db_setup.ps1'),
    (Join-Path $scripts 'db_backup.ps1'),
    (Join-Path $scripts 'db_restore.ps1'),
    (Join-Path $segaDist 'segatools.ini'),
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
    throw "Missing files:`n$list`n`nIf the segatools files are missing, run without -SkipSegatoolsBuild so segatools gets built (needs Docker)."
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

$robocopyExitCode = $LASTEXITCODE

if ($robocopyExitCode -ge 8) {
    throw "robocopy failed copying artemis (exit code $robocopyExitCode)."
}

# Reset LASTEXITCODE so GitHub Actions doesn't mistake it for a failure.
$global:LASTEXITCODE = 0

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
$notInScripts = @('crossbeats_sunrise.bat', 'Rev_v11_patched.exe', 'CommIo.dll', 'CommIo.dll.orig')   # these go in the game folder itself
Get-ChildItem $scripts -File |
    Where-Object { $_.Name -notin $notInScripts -and $_.Name -notlike 'aime_backup*.sql' -and $_.Name -notlike '*.bak*' } |
    Copy-Item -Destination $scriptsDst

# ---- game folder files -------------------------------------------------------------
Write-Host 'Copying game folder files...'
Copy-Item (Join-Path $scripts 'crossbeats_sunrise.bat') $staging
Copy-Item (Join-Path $segaDist 'segatools.ini') $staging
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

# ---- zip it (full release) -----------------------------------------------------------
Write-Host "Creating $zipPath ..."
Add-Type -AssemblyName System.IO.Compression.FileSystem
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
[System.IO.Compression.ZipFile]::CreateFromDirectory($staging, $zipPath, [System.IO.Compression.CompressionLevel]::Optimal, $false)

$fileCount = (Get-ChildItem $staging -Recurse -File).Count
$sizeMb = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
$topLevel = (Get-ChildItem $staging | Sort-Object { -not $_.PSIsContainer }, Name | ForEach-Object { if ($_.PSIsContainer) { "$($_.Name)\" } else { $_.Name } })

# ---- zip it (update release: same, but without the config files) ---------------------
# Remove the config files from staging, then zip what is left.
foreach ($rel in $configFiles) {
    $p = Join-Path $staging $rel
    if (-not (Test-Path $p)) { throw "Expected $rel in staging but it was not found." }
    Remove-Item $p -Force
}

Write-Host "Creating $updateZipPath ..."
if (Test-Path $updateZipPath) { Remove-Item $updateZipPath -Force }
[System.IO.Compression.ZipFile]::CreateFromDirectory($staging, $updateZipPath, [System.IO.Compression.CompressionLevel]::Optimal, $false)

$updateFileCount = (Get-ChildItem $staging -Recurse -File).Count
$updateSizeMb = [math]::Round((Get-Item $updateZipPath).Length / 1MB, 1)

if (-not $KeepStaging) { Remove-Item $staging -Recurse -Force }

Write-Host ''
Write-Host "Done: $zipPath ($fileCount files, $sizeMb MB)"
Write-Host "      $updateZipPath ($updateFileCount files, $updateSizeMb MB, no $($configFiles -join ', '))"
Write-Host 'Top level of the full zip:'
$topLevel | ForEach-Object { Write-Host "  $_" }
