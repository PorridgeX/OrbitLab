@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  py -3.12 -m venv .venv 2>nul || py -3 -m venv .venv || python -m venv .venv
)
".venv\Scripts\python.exe" -c "import segno,websockets.sync.server,tkinter" 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
  if errorlevel 1 (
    echo Cannot install dependencies. Please check Python and network access.
    pause
    exit /b 1
  )
)
start "" ".venv\Scripts\pythonw.exe" "ipad_player.py"
