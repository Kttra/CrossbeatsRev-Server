# db_backup.ps1 - back up the ARTEMiS "aime" database (MariaDB) to a .sql file.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\db_backup.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\db_backup.ps1 -File mybackup.sql
#   powershell -ExecutionPolicy Bypass -File scripts\db_backup.ps1 -MariaDbBin "C:\Program Files\MariaDB 13.0\bin"
#
# Writes aime_backup_<date>_<time>.sql into the "backups" folder in the game folder (next to "scripts"),
# or to -File (a relative name goes in the backups folder too). The folder is created if needed.
# It also copies DEVICE\aime.txt (your aime card ID, which is what ties you to your data) next to the
# backup as aime_backup_<date>_<time>.aime.txt. Use -SkipAimeFile to leave that out.
# You will be asked for the MariaDB password of -User (default: root).
# If the dump tool is not found automatically, point -MariaDbBin at MariaDB's "bin" folder.
param(
    [string]$File,
    [string]$User = 'root',
    [string]$DbHost = '127.0.0.1',
    [string]$MariaDbBin,
    [switch]$SkipAimeFile
)

$ErrorActionPreference = 'Stop'
$gameDir = Split-Path $PSScriptRoot -Parent
$backupDir = Join-Path $gameDir 'backups'
$aimeFile = Join-Path $gameDir 'DEVICE\aime.txt'
$database = 'aime'

# aime_backup_x.sql -> aime_backup_x.aime.txt
function Get-AimeBackupPath([string]$sqlFile) {
    if ($sqlFile -match '\.sql$') { return ($sqlFile -replace '\.sql$', '.aime.txt') }
    return "$sqlFile.aime.txt"
}

# Find a MariaDB client tool. Each tool can have more than one name (newer installs use
# mariadb-dump / mariadb, older or some Windows installs only have mysqldump / mysql).
# Looks in -MariaDbBin, then PATH, then the installed MariaDB service, then Program Files.
function Find-Tool([string[]]$names) {
    $bins = @()

    if ($MariaDbBin) {
        $bins += $MariaDbBin
    }
    else {
        foreach ($n in $names) {
            $cmd = Get-Command $n -ErrorAction SilentlyContinue
            if ($cmd) { return $cmd.Source }
        }

        # the folder of the MariaDB / MySQL Windows service
        try {
            $svc = Get-CimInstance Win32_Service -ErrorAction Stop |
                Where-Object { $_.Name -like 'MariaDB*' -or $_.Name -like 'MySQL*' } | Select-Object -First 1
            if ($svc -and $svc.PathName -match '^"?([^"]+)\\[^\\"]+\.exe') { $bins += $Matches[1] }
        } catch {}

        # default install folders, e.g. C:\Program Files\MariaDB 13.0\bin
        foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
            if (-not $base) { continue }
            Get-ChildItem -Path $base -Directory -Filter 'MariaDB*' -ErrorAction SilentlyContinue |
                ForEach-Object { $bins += (Join-Path $_.FullName 'bin') }
        }
    }

    foreach ($b in $bins) {
        foreach ($n in $names) {
            $p = Join-Path $b "$n.exe"
            if (Test-Path $p) { return $p }
        }
    }

    $tried = $names -join ' or '
    throw "Could not find $tried. Add MariaDB's bin folder to PATH, or run again with -MariaDbBin `"C:\path\to\MariaDB\bin`"."
}

$dump = Find-Tool @('mariadb-dump', 'mysqldump')

if (-not $File) { $File = Join-Path $backupDir ("aime_backup_{0}.sql" -f (Get-Date -Format 'yyyyMMdd_HHmmss')) }
elseif (-not [System.IO.Path]::IsPathRooted($File)) { $File = Join-Path $backupDir $File }

if (Test-Path $File) { throw "$File already exists. Pick another name or delete it first." }
New-Item -ItemType Directory -Force -Path (Split-Path $File -Parent) | Out-Null

Write-Host "Backing up '$database' to $File"
Write-Host "Using $dump"
& $dump -h $DbHost -u $User -p --single-transaction --routines --triggers --events `
    --default-character-set=utf8mb4 --databases $database --result-file="$File"
if ($LASTEXITCODE -ne 0) {
    if (Test-Path $File) { Remove-Item $File -Force }
    throw "The dump failed (exit code $LASTEXITCODE)."
}
Write-Host "Done: $File"

if (-not $SkipAimeFile) {
    if (Test-Path $aimeFile) {
        $aimeCopy = Get-AimeBackupPath $File
        Copy-Item $aimeFile $aimeCopy -Force
        Write-Host "Also saved your aime card ID: $aimeCopy"
    }
    else {
        Write-Host "Note: $aimeFile was not found, so no aime card ID was saved with this backup."
    }
}
