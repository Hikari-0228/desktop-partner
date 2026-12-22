@echo off
rem Double-click to start. The first run installs the packages (a few minutes).
cd /d "%~dp0"
if not exist ".venv\installed.txt" (
  py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" || goto nopython
  if not exist ".venv" py -3 -m venv .venv || goto failed
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
  echo ok> ".venv\installed.txt"
)
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0

:nopython
echo Please install Python 3.11 or newer: https://www.python.org/downloads/
pause
exit /b 1

:failed
echo Installation failed. Please check the messages above.
pause
exit /b 1
