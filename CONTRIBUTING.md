# Contributing to Keithley Power Supply Control

Thank you for considering contributing to the Keithley Power Supply Control software! This document provides guidelines and information for contributors.

## Development Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/keithley-control.git
   cd keithley-control
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # macOS/Linux
   source .venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the application**
   ```bash
   python main.py
   ```

## Project Structure

```
keithley_control/
├── database/             # Database managers and utilities
│   ├── __init__.py
│   ├── db_manager.py     # Local and remote database management
│   └── remote_config.json
├── drivers/              # Instrument drivers
│   ├── __init__.py
│   ├── base.py           # Abstract base class for power supplies
│   └── keithley_2280s.py # Driver for 2280S model
├── gui/                  # User interface components
│   ├── __init__.py
│   ├── main_window.py    # Main application window
│   └── power_supply_panel.py # Power supply control panel
└── resources/            # Assets and resources
    └── backends/         # VISA backend configurations
```

## Coding Guidelines

1. Follow [PEP 8](https://peps.python.org/pep-0008/) style guidelines
2. Use docstrings to document classes and functions
3. Maintain backward compatibility when adding new features
4. Add appropriate error handling for hardware communication

## Pull Request Process

1. Fork the repository and create a new branch for your feature
2. Ensure all tests pass and the application runs correctly
3. Update documentation as needed
4. Submit a pull request with a clear description of your changes

## Adding Support for New Instruments

1. Create a new driver file in the `drivers` directory
2. Inherit from the `PowerSupplyDriver` base class
3. Implement all required methods with appropriate SCPI commands
4. Add instrument detection in `MainWindow.refresh_instruments()`

## License

By contributing to this project, you agree that your contributions will be licensed under the project's license.
