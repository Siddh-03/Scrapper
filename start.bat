@echo off
rem Double-click to start Job Scraper on this PC. First run installs what it needs.
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python is not installed. Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo First run: setting up, this takes a minute...
  python -m venv .venv || goto :fail
  ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
  ".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt || goto :fail
)
".venv\Scripts\python.exe" -m jobscraper serve %*
pause
exit /b 0
:fail
echo Setup failed. Check your internet connection and try again.
pause
exit /b 1
