from setuptools import setup, find_packages

setup(
    name="keithley_control",
    version="1.0.0",
    packages=find_packages(),
    install_requires=[
        'pyvisa>=1.13.0',
        'pyvisa-py>=0.7.0',
        'PyQt6>=6.5.0',
        'numpy>=1.24.0',
        'pandas>=2.0.0',
        'pyqtgraph>=0.13.0',
        'python-dotenv>=1.0.0',
        'pyusb>=1.2.1'
    ],
    entry_points={
        'console_scripts': [
            'keithley_control=keithley_control.__main__:main',
        ],
    },
)
