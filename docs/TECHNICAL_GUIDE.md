# Keithley Power Supply Control - Technical Documentation

## Table of Contents
1. [Architecture Overview](#architecture-overview)
2. [Technical Stack](#technical-stack)
3. [Code Organization](#code-organization)
4. [Key Features](#key-features)
5. [Design Patterns](#design-patterns)
6. [Error Handling](#error-handling)
7. [Performance Optimizations](#performance-optimizations)
8. [Installation & Deployment](#installation--deployment)
9. [Future Extensibility](#future-extensibility)

## Architecture Overview

### Core Components

1. **GUI Layer** (`keithley_control/gui/`)
   - Built with PyQt6
   - Main window with multiple tabs for different operation modes
   - Real-time data visualization using pyqtgraph
   - Event-driven architecture for responsive UI

2. **Driver Layer** (`keithley_control/drivers/`)
   - Abstract base class for power supply interfaces
   - Model-specific implementations (2280S, 2260B, 2231A)
   - Threading support for non-blocking operations
   - VISA communication protocol

3. **Backend Communication**
   - PyVISA for instrument control
   - USB backend using libusb
   - Thread-safe data acquisition
   - Error handling and recovery

## Technical Stack

### 1. Frontend Technologies
- **PyQt6**: Modern GUI framework
  - Widget-based interface
  - Signal/slot mechanism
  - Event handling system
- **pyqtgraph**: High-performance scientific plotting
  - Real-time data visualization
  - Custom plot widgets
- **Qt Designer**: UI layout design

### 2. Backend Technologies
- **PyVISA**: Instrument communication
  - VISA protocol implementation
  - Resource management
- **libusb**: USB device access
  - Device enumeration
  - Low-level communication
- **Threading**: Asynchronous operations
  - Measurement threads
  - UI responsiveness
- **NumPy**: Numerical computations
  - Data processing
  - Array operations

### 3. Build & Deployment
- **PyInstaller**: Application bundling
  - Single executable creation
  - Dependency management
- **Inno Setup**: Windows installer creation
  - Component installation
  - System integration
- **pip**: Package management

## Code Organization

```
keithley_control/
├── gui/
│   ├── main_window.py    # Main application window
│   └── resources/        # Icons, styles, etc.
├── drivers/
│   ├── base.py          # Abstract driver interface
│   └── keithley_2280s.py # Model-specific implementation
├── __main__.py          # Entry point
└── config/             # Configuration files
```

## Key Features

### 1. Device Communication
- VISA protocol implementation
  - Resource identification
  - Command formatting
  - Response parsing
- USB device detection and management
  - Automatic device discovery
  - Connection management
- Error handling and recovery
  - Timeout handling
  - Reconnection attempts
- Thread-safe communication

### 2. Measurement Modes
- **Bias Mode**
  - Constant voltage/current operation
  - Real-time monitoring
- **Sweep Mode**
  - Automated voltage sweeps
  - Configurable parameters:
    - Start/stop voltage
    - Step size
    - Dwell time
    - Current limits
- Multi-channel support (2231A)
- Real-time measurements

### 3. Data Handling
- Live data visualization
  - Real-time plotting
  - Multiple display modes
- CSV export capability
- Data buffering
- Error logging

## Design Patterns

### 1. Abstract Factory Pattern
- Base driver class defines interface
- Model-specific implementations
- Factory method for driver creation
- Extensible design for new models

### 2. Observer Pattern
- Event-driven UI updates
- Signal/slot mechanism
- Data queue management
- Real-time display updates

### 3. Thread Pool Pattern
- Asynchronous measurements
- Non-blocking UI
- Resource management
- Thread synchronization

## Error Handling

### 1. Hardware Layer
- USB connection errors
  - Device not found
  - Permission issues
  - Communication failures
- VISA communication errors
  - Command errors
  - Query errors
  - Timeout handling
- Device timeout handling

### 2. Application Layer
- Input validation
  - Parameter bounds checking
  - Type checking
- State management
  - Connection state
  - Operation mode tracking
- Exception handling
  - Graceful degradation
  - User feedback

## Performance Optimizations

### 1. Data Acquisition
- Buffered measurements
  - Configurable buffer sizes
  - Efficient memory usage
- Optimized polling rates
- Memory management
  - Data pruning
  - Resource cleanup

### 2. UI Responsiveness
- Threaded operations
  - Background measurements
  - Asynchronous updates
- Event queuing
- Efficient plotting
  - Data decimation
  - Display optimization

## Installation & Deployment

### 1. Dependencies
- NI-VISA Runtime
  - Version compatibility
  - Automatic installation
- USB drivers
  - libusb backend
  - Device-specific drivers
- Python packages
  - Version management
  - Dependency resolution

### 2. Installer Features
- Automatic dependency detection
  - VISA runtime check
  - Driver presence verification
- System DLL management
  - libusb installation
  - Path configuration
- Desktop integration
  - Start menu entries
  - File associations

## Future Extensibility

### 1. New Device Support
- Modular driver architecture
  - Base class inheritance
  - Common functionality
- Easy model addition
  - Implementation templates
  - Documentation
- Shared functionality
  - Reusable components
  - Utility functions

### 2. Feature Expansion
- Plugin system
  - Custom measurement modes
  - Analysis modules
- Advanced analysis tools
  - Data processing
  - Export options
- UI customization
  - Theme support
  - Layout configuration

## Version History

### Current Version: 1.0
- Initial release with core functionality
- Support for Keithley 2280S model
- Basic measurement modes
- Windows installer

## Contributing

### Development Guidelines
1. Follow the existing architecture
2. Maintain code style consistency
3. Add comprehensive documentation
4. Include unit tests
5. Update technical documentation

### Testing Requirements
1. Unit tests for new features
2. Integration tests with hardware
3. UI/UX testing
4. Installer verification
