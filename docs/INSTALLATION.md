# Keithley Control Software Installation Guide

## Quick Start
1. Download `KeithleyControl_Setup.exe`
2. Double-click to run the installer
3. Follow the installation wizard
4. Launch Keithley Control from your desktop or Start menu

## System Requirements
- Windows 7 SP1 or later (64-bit)
- 4GB RAM minimum
- 500MB free disk space
- USB port for instrument connection

## Installation Steps

### 1. Run the Installer
- Double-click `KeithleyControl_Setup.exe`
- If Windows SmartScreen appears, click "More info" then "Run anyway"
- The installer includes:
  - Keithley Control Software
  - NI-VISA Runtime
  - USB Drivers
  - Repair and logging tools

### 2. Choose Components
- **Full Installation (Recommended)**
  - Installs all components
  - Creates desktop and Start menu shortcuts
  - Installs for current user

- **Custom Installation**
  - Select specific components to install
  - Choose installation location
  - Configure shortcuts and user access

### 3. First Launch
1. Connect your Keithley instrument via USB
2. Launch Keithley Control
3. Select your instrument from the device list
4. Begin taking measurements

## Troubleshooting

### Verify Installation
1. Open Start menu
2. Go to Keithley Control folder
3. Click "Repair Keithley Control"
4. Choose "Verify Files"

### Common Issues

#### Instrument Not Detected
1. Check USB connection
2. Open Device Manager
3. Look for "Keithley Instruments" under "Test and Measurement Devices"
4. If not found, try:
   - Unplugging and reconnecting the device
   - Running "Repair Keithley Control"
   - Manually installing drivers from tools/drivers

#### NI-VISA Errors
1. Open Start menu
2. Go to National Instruments
3. Run "NI-VISA Configuration"
4. Verify USB devices are detected

#### Data Logging Issues
1. Ensure write permissions in installation directory
2. Check available disk space
3. View logs through "View Logs" in Start menu

## Uninstallation

### Keep User Data
1. Open Control Panel
2. Go to Programs and Features
3. Select "Keithley Control"
4. Click Uninstall
5. Choose "Keep user settings and data"

### Complete Removal
1. Follow steps 1-3 above
2. Click Uninstall
3. Choose "Remove all"
4. Select additional components to remove:
   - User settings and data
   - USB drivers
   - NI-VISA Runtime

## Support
- View logs: Start menu → Keithley Control → View Logs
- Repair tool: Start menu → Keithley Control → Repair
- Documentation: `C:\Program Files\Keithley Control\docs`
- Technical support: [Contact Information]
