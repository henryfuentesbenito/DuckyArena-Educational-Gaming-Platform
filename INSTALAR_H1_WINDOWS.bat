@echo off
cd /d "%~dp0"
py -m venv .venv || exit /b 1
call .venv\Scripts\activate.bat || exit /b 1
python -m pip install -r requirements.txt || exit /b 1
python manage.py migrate || exit /b 1
python manage.py bootstrap_production_catalog --apply || exit /b 1
python manage.py check_production_readiness || exit /b 1
python manage.py check || exit /b 1
