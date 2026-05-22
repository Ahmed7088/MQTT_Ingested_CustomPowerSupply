#!/bin/bash

echo "Creating Keithley Control Installer Package"
echo "========================================"

# Set version and paths
VERSION="1.0.0"
PACKAGE_DIR="bundle"
INSTALLER_NAME="KeithleyControl_Setup_${VERSION}"

# Create package directory
mkdir -p "$PACKAGE_DIR"

echo
echo "Step 1/4: Preparing Dependencies..."

# Create dependency directories
mkdir -p "dependencies/NIVISA"
mkdir -p "dependencies/Keithley_USB_Driver"

# Create placeholder files for Windows dependencies
# These will need to be replaced with actual installers on Windows
echo "NI-VISA Runtime placeholder" > "dependencies/NIVISA/setup.exe"
echo "Keithley USB Driver placeholder" > "dependencies/Keithley_USB_Driver/setup.exe"

echo
echo "Step 2/4: Building Python Application..."

# Build Python application
cd ../..
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python setup.py build
deactivate
cd installer/windows

echo
echo "Step 3/4: Building Tools..."

# Build repair and logging tools
cd tools
python3 repair.py --help
python3 logviewer.py --help
cd ..

echo
echo "Step 4/4: Creating Distribution Package..."

# Create distribution directory
mkdir -p "dist/${INSTALLER_NAME}"

# Copy files
cp -r ../../dist/* "dist/${INSTALLER_NAME}/"
cp -r tools "dist/${INSTALLER_NAME}/"
cp -r ../../docs "dist/${INSTALLER_NAME}/"
cp installer.iss "dist/${INSTALLER_NAME}/"

# Create ZIP archive
cd dist
zip -r "${INSTALLER_NAME}.zip" "${INSTALLER_NAME}"
cd ..

echo
echo "Package created: dist/${INSTALLER_NAME}.zip"
echo
echo "Next steps:"
echo "1. Copy this package to a Windows machine with Inno Setup"
echo "2. Download the required dependencies:"
echo "   - NI-VISA Runtime: https://www.ni.com/en/support/downloads/drivers/download.ni-visa.html"
echo "   - Keithley USB Driver: https://www.tek.com/en/support/software/driver/2280s-instrument-driver"
echo "3. Run the Windows build script to create the final installer"
echo
