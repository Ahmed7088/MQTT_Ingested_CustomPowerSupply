"""Driver for Etommens power supplies using Modbus RTU."""

import time
import logging
from typing import Optional, Dict
from pymodbus.client import ModbusSerialClient
from pymodbus import FramerType
from .base import PowerSupplyDriver

logger = logging.getLogger(__name__)

class EtommensDriver(PowerSupplyDriver):
    """
    Driver for Etommens power supplies using Modbus RTU.
    Supports single and potentially multi-channel units.
    """
    
    # Register addresses from specification
    REG_ON_OFF = 0x0001          # ON/OFF (1=ON, 0=OFF)
    REG_PROTECT_STATUS = 0x0002  # Protection status
    REG_SPEC_TYPE = 0x0003       # Specification and type
    REG_TAIL_CLASS = 0x0004      # Tail classification
    REG_DECIMAL_CAPACITY = 0x0005 # Decimal point digit capacity
    REG_VOLTAGE_DISPLAY = 0x0010  # Voltage display value (2 decimal places)
    REG_CURRENT_DISPLAY = 0x0011  # Current display value (3 decimal places)
    REG_POWER_DISPLAY_H = 0x0012  # Power display high 16 bit (3 decimal places)
    REG_POWER_DISPLAY_L = 0x0013  # Power display low 16 bit
    REG_SET_VOLTAGE = 0x0030     # Set voltage (2 decimal places)
    REG_SET_CURRENT = 0x0031     # Set current (3 decimal places)
    
    def __init__(self, baudrate=9600, slave_id=1):
        super().__init__()
        self.baudrate = baudrate
        self.slave_id = slave_id
        self._client: Optional[ModbusSerialClient] = None
        self._model = "Etommens Modbus"
        self._num_channels = 1
        
    def connect(self, resource_name: str) -> bool:
        """
        Connect to the power supply via serial port.
        Args:
            resource_name: Serial port name (e.g., 'COM3' or '/dev/ttyUSB0')
        """
        if not resource_name:
            logger.error("No serial port specified for Etommens connection.")
            return False
            
        try:
            logger.info(f"Connecting to Etommens on {resource_name}...")
            self._client = ModbusSerialClient(
                port=resource_name,
                framer=FramerType.RTU,
                baudrate=self.baudrate,
                bytesize=8,
                parity="N",
                stopbits=1,
                timeout=2, # Increased timeout for robustness
            )
            
            if not self._client.connect():
                logger.error(f"Failed to open COM port {resource_name}")
                return False
                
            self._connected = True
            self._resource_name = resource_name
            
            # Identify model and channel count
            # Use small delay to ensure device is ready
            time.sleep(0.1)
            self._identify_unit()
            
            return True
        except Exception as e:
            logger.error(f"Modbus connection error: {e}")
            return False

    def _identify_unit(self):
        """Attempt to read model info and determine channel count."""
        try:
            # We try both 'slave' and 'device_id' for compatibility if needed, 
            # though pymodbus 3+ uses 'slave'
            result = self._client.read_holding_registers(
                address=self.REG_SPEC_TYPE,
                count=2,
                slave=self.slave_id
            )
            if not result.isError():
                spec = result.registers[0]
                tail = result.registers[1]
                self._model = f"Etommens (Spec:{spec} Tail:{tail})"
                logger.info(f"Identified device: {self._model}")
                self._num_channels = 1 
            else:
                logger.warning(f"Identification failed with error: {result}")
        except Exception as e:
            logger.warning(f"Identification check skipped: {e}")

    def disconnect(self) -> None:
        if self._client:
            self.stop_measurements()
            self._client.close()
            self._connected = False
            self._client = None
            logger.info("Etommens disconnected.")

    def set_voltage(self, voltage: float, channel: int = 1) -> None:
        """Set output voltage (2 decimal places)."""
        if not self._connected: return
        value = int(voltage * 100)
        result = self._client.write_register(self.REG_SET_VOLTAGE, value, slave=self.slave_id)
        if result.isError():
            logger.error(f"Failed to set voltage: {result}")

    def set_current(self, current: float, channel: int = 1) -> None:
        """Set output current (3 decimal places)."""
        if not self._connected: return
        value = int(current * 1000)
        result = self._client.write_register(self.REG_SET_CURRENT, value, slave=self.slave_id)
        if result.isError():
            logger.error(f"Failed to set current: {result}")

    def measure_voltage(self, channel: int = 1) -> float:
        """Read actual output voltage."""
        if not self._connected: return 0.0
        try:
            result = self._client.read_holding_registers(self.REG_VOLTAGE_DISPLAY, 1, slave=self.slave_id)
            if result.isError(): 
                # logger.debug(f"Voltage read error: {result}")
                return 0.0
            return result.registers[0] / 100.0
        except Exception:
            return 0.0

    def measure_current(self, channel: int = 1) -> float:
        """Read actual output current."""
        if not self._connected: return 0.0
        try:
            result = self._client.read_holding_registers(self.REG_CURRENT_DISPLAY, 1, slave=self.slave_id)
            if result.isError(): 
                # logger.debug(f"Current read error: {result}")
                return 0.0
            return result.registers[0] / 1000.0
        except Exception:
            return 0.0

    def output_on(self, channel: int = 1) -> None:
        if not self._connected: return
        self._client.write_register(self.REG_ON_OFF, 1, slave=self.slave_id)

    def output_off(self, channel: int = 1) -> None:
        if not self._connected: return
        self._client.write_register(self.REG_ON_OFF, 0, slave=self.slave_id)

    def is_output_on(self, channel: int = 1) -> bool:
        if not self._connected: return False
        try:
            result = self._client.read_holding_registers(self.REG_ON_OFF, 1, slave=self.slave_id)
            if result.isError(): return False
            return result.registers[0] == 1
        except Exception:
            return False
