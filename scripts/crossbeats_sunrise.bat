@echo off
rem Starts the ARTEMiS server (if it isn't already running), then launches the game.
rem Keep this file in the game folder (next to inject.exe and cxbhook.dll).
rem If your patched game exe has a different name, change GAME_EXE below.
set "GAME_EXE=Rev_v11_patched.exe"

rem Port 80 is the title server the game connects to; aimedb (22345)
set "ARTEMIS_PORT=80"

pushd "%~dp0"

rem The game changes its working directory to resource\, so tell segatools exactly where the ini is.
set "SEGATOOLS_CONFIG_PATH=%~dp0segatools.ini"

netstat -an -p tcp | findstr /R /C:":%ARTEMIS_PORT% .*:0 " >nul
if errorlevel 1 goto startartemis
echo ARTEMiS is already running, skipping startup.
goto serverup

:startartemis
echo Starting ARTEMiS...
start "ARTEMiS Server" /d "%~dp0artemis" cmd /k "venv\Scripts\activate.bat && python index.py"

echo Waiting for ARTEMiS to start listening on port %ARTEMIS_PORT%...
set "WAITED=0"
:waitloop
netstat -an -p tcp | findstr /R /C:":%ARTEMIS_PORT% .*:0 " >nul
if not errorlevel 1 goto settle
rem ping delay works even when stdin is redirected (timeout fails instantly then)
ping -n 2 127.0.0.1 >nul
set /a WAITED+=1
if %WAITED% lss 30 goto waitloop
echo.
echo WARNING: ARTEMiS did not start listening on port %ARTEMIS_PORT% within 30 seconds.

:settle
rem A short settle delay avoids the rare mid-load hang in the game.
echo Letting ARTEMiS settle for 5 seconds...
ping -n 6 127.0.0.1 >nul

:serverup

echo Starting Crossbeats...
"%~dp0inject.exe" -d -k "%~dp0cxbhook.dll" "%~dp0%GAME_EXE%"

echo.
echo Game processes have terminated
popd
pause
