@echo off
title Twiggy Genie Launcher

set "PROJECT=C:\Users\Admin\Twiggy_Genie"
set "PYTHON=%PROJECT%\venv\Scripts\python.exe"

echo Starting Twiggy Genie...

if not exist "%PYTHON%" (
    echo ERROR: Python virtual environment not found.
    pause
    exit /b 1
)

if not exist "%PROJECT%\frontend\app.py" (
    echo ERROR: frontend\app.py not found.
    pause
    exit /b 1
)

start "Twiggy Genie Backend" cmd /k "cd /d "%PROJECT%\backend" && "%PYTHON%" -m uvicorn app.main:app --reload --port 8001"

timeout /t 3 /nobreak >nul

start "Twiggy Genie Frontend" cmd /k "cd /d "%PROJECT%" && "%PYTHON%" -m streamlit run frontend\app.py"

echo Launcher started.