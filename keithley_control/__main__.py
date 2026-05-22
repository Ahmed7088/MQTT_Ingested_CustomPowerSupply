"""Main entry point for the Keithley Power Supply Control application."""

import sys
from PyQt6.QtWidgets import QApplication
from .gui.main_window import MainWindow

def main():
    """Start the application."""
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == '__main__':
    main()
