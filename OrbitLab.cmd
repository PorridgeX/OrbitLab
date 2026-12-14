@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" goto bootstrap
goto run

:bootstrap
echo Orbit Lab: first run, preparing .venv (needs network once)...
py -3.12 -m venv .venv 2>nul || py -3 -m venv .venv 2>nul || python -m venv .venv
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo Failed to create .venv. Install Python 3.12 from https://www.python.org/downloads/
    echo Then run this file again.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo.
    echo Dependency install failed. Check the network and run this file again.
    pause
    exit /b 1
)

:run
if not exist "research\oc\slides.py" (
    echo Orbit Lab: restoring pinned OrbitChart modules...
    ".venv\Scripts\python.exe" fetch_renderer.py
    if errorlevel 1 (
        pause
        exit /b 1
    )
)
start "" ".venv\Scripts\pythonw.exe" "canvas_player.py" --library %*
