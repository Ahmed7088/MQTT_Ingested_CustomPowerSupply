# Keithley Power Supply Control Software

Custom software solution for controlling Keithley power supplies with live data acquisition capabilities.

## Supported Instruments
- Keithley 2280S-32-6 DC Power Supply
- Keithley 2260B-30-36 Programmable DC Power Supply
- Keithley 2231A-30-3 Triple Channel Power Supply

## Features
- Real-time data acquisition and visualization
- Bias Mode: Constant voltage/current output
- List Sweep Mode: Automated voltage/current sequences
- Multi-instrument support with tabbed interface
- Multi-channel support with enable/disable options
- Live data plotting for voltage and current
- Local database storage for all measurements
- Remote database integration for Grafana visualization
- Data export to CSV/TXT formats

## Installation

### Windows Installation
1. Make sure you have Python 3.8 or later installed
2. Download and extract this repository
3. Double-click `install_windows.bat`
4. Wait for the installation to complete
5. The executable will be created in the `dist` folder
6. Copy the entire `dist` folder to your desired location
7. Run `Keithley Control.exe` from the dist folder

### Manual Installation
1. Install Python 3.8 or later
2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   # On Windows:
   .venv\Scripts\activate
   # On macOS/Linux:
   source .venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Run the application:
   ```bash
   python -m keithley_control
   ```

## Requirements
- Python 3.8+
- NI-VISA or compatible VISA implementation
- USB connection to instruments
- For Grafana integration: InfluxDB server (optional)

## Building from Source
To build the executable manually:
```bash
# Install PyInstaller
pip install pyinstaller

# Build the executable
pyinstaller build_windows.spec
```

## Usage
1. Connect your Keithley power supply via USB
2. Launch the application
3. Select your device from the VISA Resources dropdown
4. Click Connect
5. Use the Bias Mode tab for constant output or Sweep Mode for sequences
6. Monitor real-time measurements in the plot

## Troubleshooting
- If no devices are shown, ensure NI-VISA is installed
- For USB permission issues on macOS/Linux, try running with sudo
- Check USB cable connections
- Verify the power supply is turned on
- Make sure the correct VISA backend is selected
