@echo off
rem Starts the ARTEMiS server (if it isn't already running), then launches the game.
rem Keep this file in the game folder (next to inject.exe and cxbhook.dll).
rem If your patched game exe has a different name, change GAME_EXE below.
set "GAME_EXE=Rev_v11_patched.exe"
rem ARTEMiS counts as already running if something is listening on this port (the aimedb port in core.yaml).
set "ARTEMIS_PORT=22345"

pushd "%~dp0"

rem The game changes its working directory to resource\, so tell segatools exactly where the ini is.
set "SEGATOOLS_CONFIG_PATH=%~dp0segatools.ini"

netstat -an -p tcp | findstr /R /C:":%ARTEMIS_PORT% .*:0 " >nul
if errorlevel 1 (
    echo Starting ARTEMiS...
    start "ARTEMiS Server" /d "%~dp0artemis" cmd /k "venv\Scripts\activate.bat && python index.py"

    echo Waiting 4 seconds for ARTEMiS to initialize...
    timeout /t 4 /nobreak >nul
) else (
    echo ARTEMiS is already running, skipping startup.
)

echo Starting Crossbeats...
inject -d -k "%~dp0cxbhook.dll" "%~dp0%GAME_EXE%"

echo.
echo Game processes have terminated
popd
pause
