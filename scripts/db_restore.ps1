# db_restore.ps1 - restore the ARTEMiS "aime" database (MariaDB) from a .sql backup.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\db_restore.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\db_restore.ps1 -File mybackup.sql
#   powershell -ExecutionPolicy Bypass -File scripts\db_restore.ps1 -MariaDbBin "C:\Program Files\MariaDB 13.0\bin"
#
# Restores -File, or the newest aime_backup*.sql next to this script.
# This OVERWRITES the tables in the "aime" database, so it asks first.
# The "aime" database user must already exist (see the README).
# You will be asked for the MariaDB password of -User (default: root).
# If the client is not found automatically, point -MariaDbBin at MariaDB's "bin" folder.
param(
    [string]$File,
    [string]$User = 'root',
    [string]$DbHost = '127.0.0.1',
    [string]$MariaDbBin
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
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
    $latest = Get-ChildItem -Path $root -Filter 'aime_backup*.sql' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $latest) { throw "No aime_backup*.sql found in $root. Use -File to choose one." }
    $File = $latest.FullName
}
elseif (-not [System.IO.Path]::IsPathRooted($File)) { $File = Join-Path $root $File }

if (-not (Test-Path $File)) { throw "Backup file not found: $File" }

Write-Host "This will overwrite the tables in the '$database' database with the contents of:"
Write-Host "  $File"
Write-Host "Using $client"
$answer = Read-Host "Type YES to continue"
if ($answer -ne 'YES') { Write-Host 'Cancelled.'; return }

$proc = Start-Process -FilePath $client -ArgumentList @('-h', $DbHost, '-u', $User, '-p', '--default-character-set=utf8mb4') `
    -RedirectStandardInput $File -NoNewWindow -Wait -PassThru
if ($proc.ExitCode -ne 0) { throw "The restore failed (exit code $($proc.ExitCode))." }
Write-Host 'Restore complete.'
