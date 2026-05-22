"""Driver for Keithley 2280S power supply."""

from typing import Optional, Dict, Tuple
import pyvisa
from .base import PowerSupplyDriver
import threading
import re
import logging

logger = logging.getLogger(__name__)

class Keithley2280S(PowerSupplyDriver):
    """Driver for Keithley 2280S DC Power Supply."""
    def __init__(self):
        super().__init__()
        self._resource = None
        self._lock = threading.Lock()   # <-- NEW


    def connect(self, resource_name: str) -> bool:
        """Connect to the 2280S power supply."""
        try:
            rm = pyvisa.ResourceManager()
            self._resource = rm.open_resource(resource_name)
            idn = self._resource.query("*IDN?").strip()
            # Split the string by commas
            parts = idn.split(',')

            # Extract the model from the 2nd part and remove "Model " prefix
            self._model = parts[1].replace("Model ", "").strip() if len(parts) > 1 else idn
            self._numOfChannels = 1
            if "2231" in idn:
                return self.connect1(resource_name)
            else:
                self._resource.write("*RST")  # Reset to default state
                self._resource.write("*CLS")  # Clear status registers
                #self._resource.write("SYST:REM")  # Set to remote mode


                if "2280" in idn:
                    # Configure status registers
                    self._resource.write("STAT:QUES:ENAB 255")  # Enable all questionable status bits
                    self._resource.write("STAT:OPER:ENAB 255")  # Enable all operation status bits
                    self._resource.write("*SRE 255")  # Enable all status byte bits
                    
                self._connected = True
                logger.debug("VISA resource opened: %s", self._resource)
                return True
            
        except Exception as e:
            print(f"Connection error: {e}")
            self._connected = False
            return False
    def connect1(self, resource_name: str) -> bool:
        """Connect to the 2231A power supply."""
        try:
            rm = pyvisa.ResourceManager()
            self._resource = rm.open_resource(resource_name)
            # RS-232 settings
            self._resource.baud_rate = 9600
            self._resource.data_bits = 8
            self._resource.parity = pyvisa.constants.Parity.none
            self._resource.stop_bits = pyvisa.constants.StopBits.one
            self._resource.timeout = 8000
            self._resource.write_termination = '\n'
            self._resource.read_termination = '\n'            
            self._resource.write("*CLS")  # Clear error queue
            self._resource.write("SYST:REM")  # Set to remote mode
            idn = self._resource.query("*IDN?").strip()
            if "2231" not in idn:
                raise ValueError(f"Unexpected device: {idn}")
            self._connected = True
            self._numOfChannels = 3
            return True
        except Exception as e:
            print(f"Connection error: {e}")
            self._connected = False
            return False
    
    def disconnect(self) -> None:
        """Disconnect from the power supply."""
        if self._resource:
            try:
                try:
                    self.output_off()
                except Exception:
                    pass
                self._resource.write("SYST:LOC")  # Return to local mode
                self._resource.close()
            except Exception as e:
                print(f"Disconnect error: {e}")
            finally:
                self._resource = None
                self._connected = False

    def _parse_scpi_numeric(self, response: str) -> float:
        """
        Parse SCPI numeric responses robustly.
        Supports plain numbers and values with units/extra text.
        """
        text = str(response).strip()
        if not text:
            raise ValueError("Empty numeric response")
        try:
            return float(text)
        except ValueError:
            match = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", text)
            if not match:
                raise ValueError(f"Unsupported numeric response: {response!r}")
            return float(match.group(0))

    def _parse_scpi_int(self, response: str) -> int:
        return int(round(self._parse_scpi_numeric(response)))
    
    def set_voltage(self, voltage: float, channel: int = 1) -> None:
        """Set the output voltage."""
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        if self._numOfChannels == 3:
            self.select_channel(channel)
        if self._resource is None:
                raise RuntimeError("Instrument resource is not open")
        with self._lock:
            if "2260" in self._model:
                self._resource.write(f"VOLT {voltage:.6f}")
            else:
                self._resource.write(f"SOUR:VOLT:LEV {voltage:.6f}")
        self._check_error()
    
    def set_current(self, current: float, channel: int = 1) -> None:
        """Set the current limit."""
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        if self._numOfChannels == 3:
            self.select_channel(channel)  
        if "2260" in self._model:
            self._resource.write(f"CURR {current:.6f}") 
        else:    
            self._resource.write(f"SOUR:CURR:LEV {current:.6f}")
        self._check_error()
        logger.debug("Set current ch%s = %s", channel, current)
    def measure_voltage(self, channel: int = 1) -> float:
        """Measure the output voltage."""
        #print("In measure ", self._model)
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        if not self.is_output_on():
            raise RuntimeError("Output is OFF. Cannot measure voltage.")
        if self._numOfChannels == 3:
            self.select_channel(channel)
        if self._resource is None:
            raise RuntimeError("Instrument resource is not open")
        with self._lock:
            response = self._resource.query("MEAS:VOLT:DC?").strip()
        # Handle CSV with units, e.g. '+5.000000E-01A,+1.999445E+00V,+7.003061E+05s'
        if ',' in response and any(u in response for u in ['A', 'V', 's']):
            parts = response.split(',')
            voltage = self._parse_scpi_numeric(parts[1])
            return voltage
        return self._parse_scpi_numeric(response)
    
    def measure_current(self, channel: int = 1) -> float:
        """Measure the output current."""
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        if not self.is_output_on():
            raise RuntimeError("Output is OFF. Cannot measure current.")
        if self._numOfChannels == 3:
            self.select_channel(channel)
        if self._resource is None:
            raise RuntimeError("Instrument resource is not open")
        with self._lock:
            response = self._resource.query(":MEAS:CURR:DC?").strip()
        # Handle CSV with units, e.g. '+5.000000E-01A,+1.999445E+00V,+7.003061E+05s'
        if ',' in response and any(u in response for u in ['A', 'V', 's']):
            parts = response.split(',')
            current = self._parse_scpi_numeric(parts[0])
            return current
        return self._parse_scpi_numeric(response)
    
    def set_ovp(self, voltage: float) -> None:
        """Set over-voltage protection level."""
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        self._resource.write(f"SOUR:VOLT:PROT:LEV {voltage:.6f}")
        self._check_error()
    
    def set_ocp(self, current: float) -> None:
        """Set over-current protection level."""
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        self._resource.write(f"SOUR:CURR:PROT:LEV {current:.6f}")
        self._check_error()
    
    def enable_protection(self, ovp: bool = True, ocp: bool = True) -> None:
        """Enable voltage and/or current protection."""
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        if ovp:
            self._resource.write("SOUR:VOLT:PROT:STAT ON")
        if ocp:
            self._resource.write("SOUR:CURR:PROT:STAT ON")
        self._check_error()
    
    def get_status(self) -> Dict[str, bool]:
        """Get the device status including operation and questionable conditions."""
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        
        oper = self._parse_scpi_int(self._resource.query("STAT:OPER:COND?"))
        ques = self._parse_scpi_int(self._resource.query("STAT:QUES:COND?"))
        
        return {
            'voltage_settled': bool(oper & 0x1000),
            'current_settled': bool(oper & 0x2000),
            'ovp_tripped': bool(ques & 0x0001),
            'ocp_tripped': bool(ques & 0x0002),
            'output_enabled': self._parse_scpi_bool(self._resource.query("OUTP:STAT?"))
        }
    
    def _check_error(self) -> None:
        """
        Check for device errors and raise only on real instrument errors.
        Tolerant to different SYST:ERR? formats, never crashes on parse.
        """
        if not getattr(self, "_connected", False):
            return

        try:
            if self._resource is None:
                raise RuntimeError("Instrument resource is not open")
            with self._lock:
                err = self._resource.query("SYST:ERR?").strip()
        except Exception as e:
            print(f"[WARN] SYST:ERR? failed: {e}")
            return

        if not err:
            return

        # Typical SCPI: 0,"No error" or +0,"No error"
        if "," in err:
            code_str, msg = err.split(",", 1)
            code_str = code_str.strip().lstrip("+")

            try:
                # Some firmwares send "0" or "+0"
                code = int(code_str)
            except ValueError:
                # e.g. '0, "No error"' already handled above but if weird: just warn
                print(f"[WARN] Unexpected SYST:ERR? format (code part): {err}")
                return

            if code != 0:
                # Only here we treat it as a real device error
                raise RuntimeError(f"Device error: {code} {msg.strip()}")
            return

        # Bare numeric code like "0" or "-113"
        try:
            code = int(err.strip().lstrip("+"))
        except ValueError:
            # e.g. "2.99991" (garbage / misrouted response) → log and ignore
            print(f"[WARN] Unexpected SYST:ERR? response: {err}")
            return

        if code != 0:
            raise RuntimeError(f"Device error: {code}")

    
    def configure_measurement(self, nplc: float = 1.0, range: str = 'AUTO') -> None:
        """Configure measurement settings.
        
        Args:
            nplc: Number of power line cycles (0.01 to 10)
            range: Measurement range ('AUTO' or specific value)
        """
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        
        self._resource.write(f"SENS:VOLT:NPLC {nplc}")
        self._resource.write(f"SENS:CURR:NPLC {nplc}")
        
        if range.upper() == 'AUTO':
            self._resource.write("SENS:VOLT:RANG:AUTO ON")
            self._resource.write("SENS:CURR:RANG:AUTO ON")
        else:
            self._resource.write(f"SENS:VOLT:RANG {range}")
            self._resource.write(f"SENS:CURR:RANG {range}")
        
        self._check_error()
    
    def select_channel(self, channel: int) -> None:
        if channel not in (1, 2, 3):
            raise ValueError("Channel must be 1, 2, or 3.")
        with self._lock:
            self._resource.write(f"INST:NSEL {channel}")

    def _parse_scpi_bool(self, value: str) -> bool:
        """Accept common SCPI bool formats: 1/0, ON/OFF, TRUE/FALSE."""
        text = str(value).strip().upper()
        if text in {"1", "ON", "TRUE"}:
            return True
        if text in {"0", "OFF", "FALSE"}:
            return False
        try:
            return bool(int(text))
        except Exception:
            raise ValueError(f"Unsupported boolean response: {value!r}")

    def is_output_on(self):
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        with self._lock:
            response = self._resource.query("OUTP:STAT?")
        return self._parse_scpi_bool(response)

    def output_on(self, channel: int = 1) -> None:
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        with self._lock:
            if self._numOfChannels == 3:
                self._resource.write(f"INST:NSEL {channel}")
                self._resource.write("CHAN:OUTP ON")
            elif "2260" in self._model:
                self._resource.write("OUTP ON")
            else:
                self._resource.write("OUTP:STAT ON")
        # consider skipping _check_error() on serial devices (see below)

    def output_off(self, channel: int = 1) -> None:
        if not self._connected:
            raise RuntimeError("Not connected to instrument")
        with self._lock:
            if self._numOfChannels == 3:
                self._resource.write(f"INST:NSEL {channel}")
                self._resource.write("CHAN:OUTP OFF")
            elif "2260" in self._model:
                self._resource.write("OUTP OFF")
            else:
                self._resource.write("OUTP:STAT OFF")

