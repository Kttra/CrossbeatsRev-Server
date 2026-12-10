@echo off
rem Runs config_setup.ps1, which sets the server IP address and the database password in
rem segatools.ini and artemis\config\core.yaml in the game folder (the folder above this scripts folder).
rem Usage: config_setup.bat [IP address] [-DryRun]
pushd "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0config_setup.ps1" %*
popd
echo.
pause
