@echo off
rem Builds the release zips: asks for a version, then runs make_release.ps1.
rem Leave the version blank to build crossbeats-rev-server.zip and crossbeats-rev-server-update.zip.
rem Any extra arguments are passed on to make_release.ps1 (for example -OutDir or -KeepStaging).
setlocal

set "VERSION="
set /p "VERSION=Version (for example 1.0.0, blank for none): "

if defined VERSION goto withversion
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0make_release.ps1" %*
goto done

:withversion
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0make_release.ps1" -Version "%VERSION%" %*

:done
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
