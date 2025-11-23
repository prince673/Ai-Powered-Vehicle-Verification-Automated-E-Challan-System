@echo off
chcp 65001 > nul
cd "d:\NIU project\backend"

call venv\Scripts\activate.bat

echo.
echo ================================================
echo   Starting Vehicle Verification System
echo ================================================
echo.

python -m api.main
