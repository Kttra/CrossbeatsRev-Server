@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0set_ip.ps1" %*
echo.
pause
