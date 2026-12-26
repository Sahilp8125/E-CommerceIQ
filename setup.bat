@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul || (echo Install Python 3.12 or later and add it to PATH. & exit /b 1)
if not exist ".venv\Scripts\python.exe" python -m venv .venv || exit /b 1
call ".venv\Scripts\activate.bat" || exit /b 1
python -m pip install -r requirements.txt || exit /b 1
python -m flask --app run db upgrade || exit /b 1
python -m flask --app run init-roles || exit /b 1
echo.
echo To create your first Super Admin, run python -m flask --app run create-admin
echo For a local project, run python -m flask --app run seed-project --accounts
echo Run start.bat to open E-CommereceIQ.
