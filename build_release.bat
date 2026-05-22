@echo off
setlocal enabledelayedexpansion

echo Building Keithley Control Release Package...
echo =========================================

REM Set version
set VERSION=1.0.0

REM Create release directory
set RELEASE_DIR=release\KeithleyControl-%VERSION%
mkdir %RELEASE_DIR% 2>nul

REM Step 1: Build Python Application
echo.
echo Step 1/5: Building Python Application...
call install_windows.bat
if errorlevel 1 (
    echo Failed to build Python application!
    exit /b 1
)

REM Step 2: Build Repair and Logging Tools
echo.
echo Step 2/5: Building Tools...
cd installer\windows\tools
call build_tools.bat
cd ..\..\..
if errorlevel 1 (
    echo Failed to build tools!
    exit /b 1
)

REM Step 3: Download Dependencies
echo.
echo Step 3/5: Checking Dependencies...

REM Check NI-VISA
if not exist "installer\windows\dependencies\NIVISA\setup.exe" (
    echo WARNING: NI-VISA installer not found!
    echo Please download NI-VISA Runtime from:
    echo https://www.ni.com/en/support/downloads/drivers/download.ni-visa.html
    echo and place setup.exe in: installer\windows\dependencies\NIVISA\
    echo.
    choice /C YN /M "Continue without NI-VISA"
    if errorlevel 2 exit /b 1
)

REM Check Keithley USB Driver
if not exist "installer\windows\dependencies\Keithley_USB_Driver" (
    echo WARNING: Keithley USB drivers not found!
    echo Please download USB driver package from:
    echo https://www.tek.com/en/support/software/driver/2280s-instrument-driver
    echo and extract to: installer\windows\dependencies\Keithley_USB_Driver\
    echo.
    choice /C YN /M "Continue without USB drivers"
    if errorlevel 2 exit /b 1
)

REM Step 4: Build Installer
echo.
echo Step 4/5: Building Installer...
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /Q "installer\windows\installer.iss"
if errorlevel 1 (
    echo Failed to build installer!
    exit /b 1
)

REM Step 5: Create Release Package
echo.
echo Step 5/5: Creating Release Package...

REM Copy installer
copy /Y "installer\windows\Output\KeithleyControl_Setup.exe" "%RELEASE_DIR%\"

REM Copy documentation
copy /Y "README.md" "%RELEASE_DIR%\README.md"
copy /Y "LICENSE" "%RELEASE_DIR%\LICENSE.txt"

REM Create version info
echo {> "%RELEASE_DIR%\version.json"
echo   "version": "%VERSION%",>> "%RELEASE_DIR%\version.json"
echo   "build_date": "%DATE%",>> "%RELEASE_DIR%\version.json"
echo   "build_time": "%TIME%">> "%RELEASE_DIR%\version.json"
echo }>> "%RELEASE_DIR%\version.json"

REM Create release notes
echo # Keithley Control v%VERSION% Release Notes> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo.>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo ## Installation>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo 1. Run `KeithleyControl_Setup.exe`>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo 2. Follow the installation wizard>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo.>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo ## Requirements>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo - Windows 7 SP1 or later>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo - NI-VISA Runtime>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo - Keithley USB Drivers>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo.>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo ## Features>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo - Real-time data acquisition>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo - Bias Mode: Constant voltage/current output>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo - List Sweep Mode: Automated sequences>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo - Data logging and export>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo - Installation repair tool>> "%RELEASE_DIR%\RELEASE_NOTES.md"
echo - Detailed logging>> "%RELEASE_DIR%\RELEASE_NOTES.md"

REM Create ZIP archive
echo Creating ZIP archive...
powershell Compress-Archive -Path "%RELEASE_DIR%\*" -DestinationPath "release\KeithleyControl-%VERSION%.zip" -Force

echo.
echo Release package created successfully!
echo Location: release\KeithleyControl-%VERSION%.zip
echo.
echo Contents:
echo - KeithleyControl_Setup.exe (Main installer)
echo - README.md (Installation instructions)
echo - RELEASE_NOTES.md (Version information and features)
echo - LICENSE.txt (License information)
echo - version.json (Build information)

pause
