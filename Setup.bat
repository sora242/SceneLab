@echo off
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python and enable "Add python.exe to PATH".
  pause
  exit /b 1
)
echo Installing SceneLab Python dependencies...
python -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
  echo Python dependency installation failed.
  pause
  exit /b 1
)
python "%~dp0app\setup_h3_skill.py"
set "result=%errorlevel%"
pause
exit /b %result%
