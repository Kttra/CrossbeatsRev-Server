# db_restore.ps1 - restore the ARTEMiS "aime" database (MariaDB) from a .sql backup.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\db_restore.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\db_restore.ps1 -File mybackup.sql
#   powershell -ExecutionPolicy Bypass -File scripts\db_restore.ps1 -MariaDbBin "C:\Program Files\MariaDB 13.0\bin"
#
# Restores -File (a relative name is looked up in the backups folder), or the newest aime_backup*.sql in the
# "backups" folder in the game folder (next to "scripts").
# This OVERWRITES the tables in the "aime" database, so it asks first. Before restoring, it saves the current
# data to aime_backup_<date>_<time>_before_restore.sql in the backups folder (skipped when the database does not
# exist yet, or with -SkipSafetyBackup). If that safety backup fails, nothing is restored.
# The "aime" database user must already exist (see the README).
# If a file named like the backup but ending in .aime.txt sits next to it (db_backup.ps1 and the TUI save one),
# it is your aime card ID: it is put back as DEVICE\aime.txt after the restore. If a different aime.txt is already
# there, it asks first and keeps the current one in the backups folder. Use -SkipAimeFile to leave aime.txt alone.
# You will be asked for the MariaDB password of -User (default: root).
# If the client is not found automatically, point -MariaDbBin at MariaDB's "bin" folder.
param(
    [string]$File,
    [string]$User = 'root',
    [string]$DbHost = '127.0.0.1',
    [string]$MariaDbBin,
    [switch]$SkipSafetyBackup,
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

$client = Find-Tool @('mariadb', 'mysql')

if (-not $File) {
    $latest = Get-ChildItem -Path $backupDir -Filter 'aime_backup*.sql' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $latest) { throw "No aime_backup*.sql found in $backupDir. Use -File to choose one." }
    $File = $latest.FullName
}
elseif (-not [System.IO.Path]::IsPathRooted($File)) { $File = Join-Path $backupDir $File }

if (-not (Test-Path $File)) { throw "Backup file not found: $File" }

Write-Host "This will overwrite the tables in the '$database' database with the contents of:"
Write-Host "  $File"
Write-Host "Using $client"
$answer = Read-Host "Type YES to continue"
if ($answer -ne 'YES') { Write-Host 'Cancelled.'; return }

# Ask for the password once and hand it to the MariaDB tools through the environment
# (otherwise each tool would ask for it again).
$secure = Read-Host "Password for MariaDB user '$User'" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $env:MYSQL_PWD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)

    if (-not $SkipSafetyBackup) {
        $exists = & $client -h $DbHost -u $User -N -B -e "SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = '$database'"
        if ($LASTEXITCODE -ne 0) { throw "Could not check the current database (exit code $LASTEXITCODE). Nothing was restored." }

        if ("$exists".Trim() -eq '1') {   # a brand new install has nothing to save yet
            $dump = Find-Tool @('mariadb-dump', 'mysqldump')
            $safety = Join-Path $backupDir ("aime_backup_{0}_before_restore.sql" -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
            New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
            Write-Host "Saving the current data first to $safety"
            & $dump -h $DbHost -u $User --single-transaction --routines --triggers --events `
                --default-character-set=utf8mb4 --databases $database --result-file="$safety"
            if ($LASTEXITCODE -ne 0) {
                if (Test-Path $safety) { Remove-Item $safety -Force }
                throw "The safety backup failed (exit code $LASTEXITCODE). Nothing was restored. Use -SkipSafetyBackup to restore anyway."
            }
        }
    }

    $proc = Start-Process -FilePath $client -ArgumentList @('-h', $DbHost, '-u', $User, '--default-character-set=utf8mb4') `
        -RedirectStandardInput $File -NoNewWindow -Wait -PassThru
    if ($proc.ExitCode -ne 0) { throw "The restore failed (exit code $($proc.ExitCode))." }
}
finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    Remove-Item Env:\MYSQL_PWD -ErrorAction SilentlyContinue
}
Write-Host 'Restore complete.'

# ---- aime card ID (DEVICE\aime.txt) saved with the backup ----------------------------
if (-not $SkipAimeFile) {
    $aimeSaved = Get-AimeBackupPath $File

    if (Test-Path $aimeSaved) {
        $current = if (Test-Path $aimeFile) { "$(Get-Content $aimeFile -Raw)".Trim() } else { $null }
        $saved = "$(Get-Content $aimeSaved -Raw)".Trim()

        if ($null -ne $current -and $current -eq $saved) {
            Write-Host 'DEVICE\aime.txt already matches the backup.'
        }
        else {
            $replace = $true
            if ($null -ne $current) {
                Write-Host 'DEVICE\aime.txt is different from the one saved with this backup.'
                $replace = (Read-Host 'Type YES to replace it with the saved one (the current one is kept in the backups folder)') -eq 'YES'
            }

            if ($replace) {
                New-Item -ItemType Directory -Force -Path (Split-Path $aimeFile -Parent) | Out-Null
                if ($null -ne $current) {
                    $keep = Join-Path $backupDir ("aime_backup_{0}_before_restore.aime.txt" -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
                    New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
                    Copy-Item $aimeFile $keep
                    Write-Host "Kept the current aime.txt as $keep"
                }
                Copy-Item $aimeSaved $aimeFile -Force
                Write-Host 'Restored DEVICE\aime.txt from the backup.'
            }
            else {
                Write-Host 'Left DEVICE\aime.txt as it is.'
            }
        }
    }
    elseif (-not (Test-Path $aimeFile)) {
        Write-Host 'Note: no aime card ID was saved with this backup, and DEVICE\aime.txt does not exist.'
        Write-Host 'Copy your old DEVICE\aime.txt into the DEVICE folder, or you will start as a new user.'
    }
}
