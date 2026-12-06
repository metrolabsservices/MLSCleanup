@echo off
title Metrolabs Employee Data Cleanup Engine
echo ========================================================
echo    Metrolabs Employee Data Cleanup Engine
echo    Static SQLite (sql.js) Dashboard Server
echo ========================================================
echo.
echo Starting Static Dashboard Server on http://127.0.0.1:8000 ...
echo Press CTRL+C to stop the server anytime.
echo.

:: Automatically open default browser
start "" http://127.0.0.1:8000

:: Serve docs/ directly (same static build as GitHub Pages)
python -m http.server 8000 --directory docs

pause
