@echo off
chcp 65001 > nul
cd "d:\NIU project\backend"

echo ================================================
echo   Setting Up Backend Environment
echo ================================================
echo.

REM Activate venv
if not exist "venv\" (
    echo ERROR: Virtual environment not found!
    echo Please run: python -m venv venv
    pause
    exit /b 1
)

call venv\Scripts\activate.bat

echo Installing required packages...
pip install --upgrade pip setuptools wheel
pip install python-multipart
pip install uvicorn[standard]
pip install fastapi
pip install -r requirements.txt

echo.
echo ================================================
echo   Setup Complete!
echo ================================================
echo.
echo You can now run: python main.py
echo.
pause