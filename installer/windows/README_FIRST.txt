Keithley Control Software - Installation Instructions
===============================================

Before building the installer:

1. Download required dependencies:

   a) NI-VISA Runtime (version 2023 or later)
      - Go to: https://www.ni.com/en/support/downloads/drivers/download.ni-visa.html
      - Download the NI-VISA Runtime
      - Place the downloaded .exe in: dependencies/NIVISA/setup.exe

   b) Keithley USB Driver
      - Go to: https://www.tek.com/en/support/software/driver/2280s-instrument-driver
      - Download the USB driver package
      - Extract contents to: dependencies/Keithley_USB_Driver/

2. Build the application:
   - Run build_windows.bat to create the executable
   - The executable will be in the dist folder

3. Build the installer:
   - Install Inno Setup from: https://jrsoftware.org/isdl.php
   - Open installer.iss in Inno Setup
   - Click Build > Compile
   - The installer will be created in the Output folder

The final installer will:
1. Install the Keithley Control application
2. Check if NI-VISA is needed and install it if not present
3. Install Keithley USB drivers
4. Create start menu and desktop shortcuts

Note: Users don't need to manually install any dependencies. The installer handles everything.
