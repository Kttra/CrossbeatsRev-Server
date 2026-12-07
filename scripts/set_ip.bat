@echo off
rem Runs set_ip.ps1, which updates segatools.ini and artemis\config\core.yaml in the
rem game folder (the folder above this scripts folder).
rem Usage: set_ip.bat [IP address] [-DryRun]
pushd "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0set_ip.ps1" %*
popd
echo.
pause
