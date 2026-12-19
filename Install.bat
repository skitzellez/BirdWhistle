@echo off
setlocal
cd /d "%~dp0"
echo Installing Bird Whistle. This downloads a few hundred MB and can take a while.
py -3.12 --version >nul 2>&1
if errorlevel 1 (
  echo.
  echo Python 3.12 is needed. Get it from https://www.python.org/downloads/ and run this again.
  if not defined BW_NOPAUSE pause
  exit /b 1
)
if not exist "venv\Scripts\python.exe" py -3.12 -m venv venv
if errorlevel 1 goto failed
"venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
"venv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-deps -r requirements-nodeps.txt
if errorlevel 1 goto failed
echo.
echo All set. Open "Bird Whistle.bat" to start.
if not defined BW_NOPAUSE pause
exit /b 0
:failed
echo.
echo Something went wrong. Read the lines above, then run this again.
if not defined BW_NOPAUSE pause
exit /b 1
