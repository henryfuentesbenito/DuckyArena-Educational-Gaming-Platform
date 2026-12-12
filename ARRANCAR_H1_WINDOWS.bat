@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat || exit /b 1
python manage.py check_production_readiness || exit /b 1
python manage.py runserver
