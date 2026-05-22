# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_dynamic_libs

block_cipher = None

# Get the libusb DLL path
libusb_dll = collect_dynamic_libs('libusb_package')

a = Analysis(
    ['main.py'],  # Use the root main.py file
    pathex=['.'],
    binaries=libusb_dll,  # Include libusb DLL
    datas=[('app_style.qss', '.')
        # ('keithley_control/config/*', 'keithley_control/config'),  # Removed because folder does not exist
    ],
    hiddenimports=[
        'pyvisa',
        'pyvisa_py',
        'usb',
        'usb.core',
        'usb.util',
        'usb.backend',
        'usb.backend.libusb1',
        'libusb_package',
        'keithley_control',
        'keithley_control.auth',
        'pymysql',
        'psycopg2',
        'keithley_control.gui',
        'keithley_control.drivers',
        'PyQt6',
        'PyQt6.QtWidgets',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        'pyqtgraph',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='Keithley Control',
    debug=True,  # Enable debug output
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,  # Show console window for debugging
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='installer/windows/resources/app.ico'
)
