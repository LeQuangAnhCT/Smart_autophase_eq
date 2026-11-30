@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1 || (echo Install Python 3.12 x64 from https://www.python.org/downloads/ and enable Python Launcher.& pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv || goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
".venv\Scripts\python.exe" -m unittest discover -s tests -v || goto fail
".venv\Scripts\python.exe" main.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Setup or application failed. Check the messages above.
pause
exit /b 1
