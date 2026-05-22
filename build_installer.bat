@echo off
echo Building Keithley Control Installer...

REM Parse command line arguments
set SILENT=0
set SKIP_DEPS=0
:parse_args
if "%~1"=="/silent" set SILENT=1 & shift & goto parse_args
if "%~1"=="/skipdeps" set SKIP_DEPS=1 & shift & goto parse_args
if "%~1"=="" goto end_parse_args
shift
goto parse_args
:end_parse_args

REM Check if Inno Setup is installed
if not exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" (
    echo Inno Setup is not installed!
    echo Please install Inno Setup from: https://jrsoftware.org/isdl.php
    if %SILENT%==0 pause
    exit /b 1
)

if %SKIP_DEPS%==0 (
    REM Check for dependencies
    if not exist "installer\windows\dependencies\NIVISA\setup.exe" (
        echo NI-VISA installer not found!
        echo Please download it and place in: installer\windows\dependencies\NIVISA\setup.exe
        if %SILENT%==0 pause
        exit /b 1
    )

    if not exist "installer\windows\dependencies\Keithley_USB_Driver" (
        echo Keithley USB drivers not found!
        echo Please download and extract to: installer\windows\dependencies\Keithley_USB_Driver
        if %SILENT%==0 pause
        exit /b 1
    )
)

REM Create resources directory if it doesn't exist
if not exist "installer\windows\resources" mkdir "installer\windows\resources"

REM Build the Python application first
echo Building Python application...
call install_windows.bat
if errorlevel 1 (
    echo Failed to build Python application!
    if %SILENT%==0 pause
    exit /b 1
)

REM Build the installer
echo Building installer...
set INNO_PARAMS=/Q
if %SILENT%==1 set INNO_PARAMS=%INNO_PARAMS% /SILENT

"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" %INNO_PARAMS% "installer\windows\installer.iss"
if errorlevel 1 (
    echo Failed to build installer!
    if %SILENT%==0 pause
    exit /b 1
)

echo Done! Installer is in installer\windows\Output folder.
if %SILENT%==0 pause

REM Create a version info file
echo Creating version info file...
echo {> "installer\windows\Output\version.json"
echo   "version": "1.0.0",>> "installer\windows\Output\version.json"
echo   "min_nivisa_version": "23.0",>> "installer\windows\Output\version.json"
echo   "min_driver_version": "1.5",>> "installer\windows\Output\version.json"
echo   "build_date": "%DATE%",>> "installer\windows\Output\version.json"
echo   "build_time": "%TIME%">> "installer\windows\Output\version.json"
echo }>> "installer\windows\Output\version.json"
