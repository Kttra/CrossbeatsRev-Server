# db_backup.ps1 - back up the ARTEMiS "aime" database (MariaDB) to a .sql file.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File db_backup.ps1
#   powershell -ExecutionPolicy Bypass -File db_backup.ps1 -File mybackup.sql
#
# Writes aime_backup_<date>_<time>.sql next to this script, or to -File.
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

$dump = Find-Tool 'mariadb-dump'

if (-not $File) { $File = Join-Path $root ("aime_backup_{0}.sql" -f (Get-Date -Format 'yyyyMMdd_HHmmss')) }
elseif (-not [System.IO.Path]::IsPathRooted($File)) { $File = Join-Path $root $File }

if (Test-Path $File) { throw "$File already exists. Pick another name or delete it first." }

Write-Host "Backing up '$database' to $File"
& $dump -h $DbHost -u $User -p --single-transaction --routines --triggers --events `
    --default-character-set=utf8mb4 --databases $database --result-file="$File"
if ($LASTEXITCODE -ne 0) {
    if (Test-Path $File) { Remove-Item $File -Force }
    throw "mariadb-dump failed (exit code $LASTEXITCODE)."
}
Write-Host "Done: $File"
