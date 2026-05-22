@echo off
echo Installing Keithley Control Software...

REM Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo Python is not installed! Please install Python 3.8 or later.
    pause
    exit /b 1
)

REM Create virtual environment if it doesn't exist
if not exist .venv (
    echo Creating virtual environment...
    python -m venv .venv
)

REM Activate virtual environment
call .venv\Scripts\activate.bat

REM Install requirements
echo Installing dependencies...
python -m pip install -r requirements.txt

REM Build the executable
echo Building executable...
pyinstaller --clean build_windows.spec

echo Installation complete!
echo The executable can be found in the "dist" folder.
pause
