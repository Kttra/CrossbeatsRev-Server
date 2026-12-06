@echo off
rem Starts the ARTEMiS server, then launches the game.
rem Keep this file in the game folder (next to inject.exe and cxbhook.dll).
rem If your patched game exe has a different name, change GAME_EXE below.
set "GAME_EXE=Rev_v11_automount.exe"

pushd "%~dp0"

echo Starting ARTEMiS...
start "ARTEMiS Server" /d "%~dp0artemis" cmd /k "venv\Scripts\activate.bat && python index.py"

echo Waiting 4 seconds for ARTEMiS to initialize...
timeout /t 4 /nobreak >nul

echo Starting Crossbeats...
inject -d -k "%~dp0cxbhook.dll" "%~dp0%GAME_EXE%"

echo.
echo Game processes have terminated
popd
pause
