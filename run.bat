@echo off
title Metrolabs Employee Data Cleanup Engine
echo ========================================================
echo    Metrolabs Employee Data Cleanup Engine
echo    SQLite Staging, Schema Explorer ^& Audit Dashboard
echo ========================================================
echo.
echo Starting FastAPI Dashboard Server on http://127.0.0.1:8000 ...
echo Press CTRL+C to stop the server anytime.
echo.

:: Automatically open default browser after a brief delay
start "" http://127.0.0.1:8000

:: Start Uvicorn Server
python -m uvicorn app.server:app --host 127.0.0.1 --port 8000 --reload

pause
