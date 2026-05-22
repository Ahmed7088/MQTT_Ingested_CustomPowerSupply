Repair and Logging Tools
=======================

This directory contains resources for the repair and logging tools:

1. repair.ico
   - Icon for the repair tool
   - Used in Windows Explorer and taskbar
   - Sizes: 16x16, 32x32, 48x48, 256x256

2. log.ico
   - Icon for the log viewer
   - Used in Windows Explorer and taskbar
   - Sizes: 16x16, 32x32, 48x48, 256x256

Building the Tools
-----------------
1. Place icons in this directory
2. Run build_tools.bat from the parent directory
3. Executables will be created in the tools directory

Usage
-----
repair.exe:
  --check DIR        Check installation directory for corrupted files
  --repair DIR       Repair corrupted files in installation directory
  --generate DIR     Generate checksums for installation directory
  --checksums FILE   Path to checksums file
  --backup-dir DIR   Path to backup directory
  --save FILE        Path to save generated checksums

logviewer.exe:
  - Double-click to launch
  - Auto-refreshes every 5 seconds
  - Supports text filtering
  - Export logs to file
  - Clear logs
