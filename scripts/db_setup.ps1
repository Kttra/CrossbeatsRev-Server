# db_setup.ps1 - create the ARTEMiS "aime" database and its "aime" user in MariaDB.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\db_setup.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\db_setup.ps1 -MariaDbBin "C:\Program Files\MariaDB 13.0\bin"
#
# You will be asked for two passwords (typed hidden):
#   - the MariaDB password of -User (default: root), the one you set when installing MariaDB
#   - the password to give the "aime" user. ARTEMiS logs in with it, so enter the same one in
#     scripts\config_setup.bat afterwards (or put it in artemis\config\core.yaml by hand).
# It then runs the same statements as the manual setup in the README:
#   CREATE USER 'aime'@'localhost', CREATE DATABASE aime, and GRANT on aime.* to that user.
# It is safe to run again: an existing database is left as it is (nothing is dropped or emptied), and if
# the user already exists its password is set to the one you type, which also fixes a forgotten password.
# If the client is not found automatically, point -MariaDbBin at MariaDB's "bin" folder.
param(
    [string]$User = 'root',
    [string]$DbHost = '127.0.0.1',
    [string]$MariaDbBin
)

$ErrorActionPreference = 'Stop'
$database = 'aime'
$appUser  = 'aime'

# Find a MariaDB client tool. Each tool can have more than one name (newer installs use
# mariadb, older or some Windows installs only have mysql).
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

function Read-Secret([string]$prompt) {
    $secure = Read-Host $prompt -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

$client = Find-Tool @('mariadb', 'mysql')
Write-Host "Using $client"

$rootPw = Read-Secret "MariaDB password for user '$User'"
$appPw  = Read-Secret "Password to give the '$appUser' database user (remember it, config_setup asks for it)"
if (-not $appPw) { throw 'The password cannot be empty. Nothing was changed.' }

# inside a single-quoted SQL string a backslash and a single quote have to be escaped
$sqlPw = $appPw.Replace('\', '\\').Replace("'", "''")

$sql = @"
CREATE USER IF NOT EXISTS '$appUser'@'localhost' IDENTIFIED BY '$sqlPw';
ALTER USER '$appUser'@'localhost' IDENTIFIED BY '$sqlPw';
CREATE DATABASE IF NOT EXISTS $database;
GRANT Alter,Create,Delete,Drop,Index,Insert,References,Select,Update ON $database.* TO '$appUser'@'localhost';
"@

Write-Host "Creating the '$database' database and the '$appUser' user (an existing user only gets its password updated)..."

# The root password goes to the client through the environment and the SQL (which holds the new password)
# goes through standard input, so neither shows up on a command line.
$OutputEncoding = New-Object System.Text.UTF8Encoding($false)
try {
    $env:MYSQL_PWD = $rootPw
    $sql | & $client -h $DbHost -u $User --default-character-set=utf8mb4
    if ($LASTEXITCODE -ne 0) { throw "The MariaDB client failed (exit code $LASTEXITCODE). Nothing else was done." }
}
finally {
    Remove-Item Env:\MYSQL_PWD -ErrorAction SilentlyContinue
}

Write-Host "Done. The '$database' database and the '$appUser' user are ready."
Write-Host 'Next: run scripts\config_setup.bat and enter the same password for the aime user.'
