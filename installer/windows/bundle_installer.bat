@echo off
setlocal enabledelayedexpansion

echo Creating Self-Contained Installer Package
echo ======================================

REM Set version and paths
set VERSION=1.0.0
set PACKAGE_DIR=bundle
set INSTALLER_NAME=KeithleyControl_Setup_%VERSION%.exe

REM Create package directory
mkdir %PACKAGE_DIR% 2>nul

echo.
echo Step 1/4: Downloading Dependencies...

REM Download NI-VISA (replace URL with actual download link)
if not exist "dependencies\NIVISA\setup.exe" (
    echo Downloading NI-VISA Runtime...
    powershell -Command "& {Invoke-WebRequest -Uri 'https://download.ni.com/support/nipkg/products/ni-v/ni-visa/23.0/offline/ni-visa_23.0_offline.iso' -OutFile 'dependencies\NIVISA\setup.exe'}"
)

REM Download Keithley USB Driver (replace URL with actual download link)
if not exist "dependencies\Keithley_USB_Driver\setup.exe" (
    echo Downloading Keithley USB Driver...
    powershell -Command "& {Invoke-WebRequest -Uri 'https://download.tek.com/drivers/KI-2280S_driver_1_5.exe' -OutFile 'dependencies\Keithley_USB_Driver\setup.exe'}"
)

echo.
echo Step 2/4: Building Application...

REM Build Python application
cd ..\..
call install_windows.bat
if errorlevel 1 goto error
cd installer\windows

REM Build repair and logging tools
cd tools
call build_tools.bat
if errorlevel 1 goto error
cd ..

echo.
echo Step 3/4: Creating Installer...

REM Build installer
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /Q installer.iss
if errorlevel 1 goto error

echo.
echo Step 4/4: Bundling Files...

REM Copy files to bundle directory
copy /Y Output\KeithleyControl_Setup.exe %PACKAGE_DIR%\
copy /Y dependencies\NIVISA\setup.exe %PACKAGE_DIR%\nivisa_setup.exe
copy /Y dependencies\Keithley_USB_Driver\setup.exe %PACKAGE_DIR%\keithley_driver_setup.exe
copy /Y ..\..\docs\INSTALLATION.md %PACKAGE_DIR%\INSTALL.txt

REM Create bundle script
echo @echo off > %PACKAGE_DIR%\install.bat
echo echo Installing Keithley Control Software... >> %PACKAGE_DIR%\install.bat
echo echo. >> %PACKAGE_DIR%\install.bat
echo echo Step 1/3: Installing NI-VISA Runtime... >> %PACKAGE_DIR%\install.bat
echo start /wait nivisa_setup.exe /q /AcceptLicenses=1 >> %PACKAGE_DIR%\install.bat
echo echo Step 2/3: Installing Keithley USB Driver... >> %PACKAGE_DIR%\install.bat
echo start /wait keithley_driver_setup.exe /quiet >> %PACKAGE_DIR%\install.bat
echo echo Step 3/3: Installing Keithley Control... >> %PACKAGE_DIR%\install.bat
echo start /wait KeithleyControl_Setup.exe /SILENT >> %PACKAGE_DIR%\install.bat
echo echo. >> %PACKAGE_DIR%\install.bat
echo echo Installation complete! >> %PACKAGE_DIR%\install.bat
echo pause >> %PACKAGE_DIR%\install.bat

REM Create self-extracting archive
"C:\Program Files\7-Zip\7z.exe" a -sfx7z.sfx %INSTALLER_NAME% %PACKAGE_DIR%\*

echo.
echo Success! Created self-contained installer: %INSTALLER_NAME%
echo.
echo Instructions for users:
echo 1. Run %INSTALLER_NAME%
echo 2. Follow the installation wizard
echo 3. All dependencies will be installed automatically
echo.
pause
goto :eof

:error
echo.
echo Error occurred during build process!
pause
exit /b 1
