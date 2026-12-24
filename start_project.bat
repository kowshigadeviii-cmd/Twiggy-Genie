@echo off
title Twiggy Genie Launcher

cd /d "%~dp0"

echo Starting Twiggy Genie...

start "Twiggy Genie Backend" cmd /k "cd /d ""%~dp0backend"" && ""%~dp0venv\Scripts\python.exe"" -m uvicorn app.main:app --reload --port 8001"

timeout /t 3 /nobreak >nul

start "Twiggy Genie Frontend" cmd /k "cd /d ""%~dp0"" && ""%~dp0venv\Scripts\python.exe"" -m streamlit run frontend\app.py"

echo Twiggy Genie services started.