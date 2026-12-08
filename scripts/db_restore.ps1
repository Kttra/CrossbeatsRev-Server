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
# You will be asked for the MariaDB password of -User (default: root).
# If the client is not found automatically, point -MariaDbBin at MariaDB's "bin" folder.
param(
    [string]$File,
    [string]$User = 'root',
    [string]$DbHost = '127.0.0.1',
    [string]$MariaDbBin,
    [switch]$SkipSafetyBackup
)

$ErrorActionPreference = 'Stop'
$backupDir = Join-Path (Split-Path $PSScriptRoot -Parent) 'backups'
$database = 'aime'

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
