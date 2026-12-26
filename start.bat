@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Run setup.bat first. & exit /b 1)
call ".venv\Scripts\activate.bat" || exit /b 1
set "COMMERCEIQ_OPEN_BROWSER=1"
python run.py
