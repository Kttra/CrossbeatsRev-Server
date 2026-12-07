# db_restore.ps1 - restore the ARTEMiS "aime" database (MariaDB) from a .sql backup.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File db_restore.ps1
#   powershell -ExecutionPolicy Bypass -File db_restore.ps1 -File mybackup.sql
#
# Restores -File, or the newest aime_backup*.sql next to this script.
# This OVERWRITES the tables in the "aime" database, so it asks first.
# The "aime" database user must already exist (see the README).
# You will be asked for the MariaDB password of -User (default: root).
param(
    [string]$File,
    [string]$User = 'root',
    [string]$DbHost = '127.0.0.1'
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$database = 'aime'

# Find a MariaDB client tool: on PATH first, then the default install folders.
function Find-Tool([string]$name) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if (-not $base) { continue }
        $hit = Get-ChildItem -Path (Join-Path $base 'MariaDB*\bin') -Filter "$name.exe" -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
        if ($hit) { return $hit.FullName }
    }
    throw "Could not find $name. Add MariaDB's bin folder to PATH, or install MariaDB."
}

$client = Find-Tool 'mariadb'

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
$answer = Read-Host "Type YES to continue"
if ($answer -ne 'YES') { Write-Host 'Cancelled.'; return }

$proc = Start-Process -FilePath $client -ArgumentList @('-h', $DbHost, '-u', $User, '-p', '--default-character-set=utf8mb4') `
    -RedirectStandardInput $File -NoNewWindow -Wait -PassThru
if ($proc.ExitCode -ne 0) { throw "mariadb failed (exit code $($proc.ExitCode))." }
Write-Host 'Restore complete.'
