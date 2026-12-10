@echo off
rem Runs db_setup.ps1, which creates the ARTEMiS "aime" database and its "aime" user in MariaDB.
rem Usage: db_setup.bat [-MariaDbBin "C:\path\to\MariaDB\bin"]
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0db_setup.ps1" %*
echo.
pause
