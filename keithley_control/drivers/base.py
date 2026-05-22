"""Power supply driver base classes."""

from abc import ABC, abstractmethod
from typing import Optional, List, Tuple, Dict
import pyvisa
import threading
import queue
import time

class PowerSupplyDriver(ABC):
    """Abstract base class for power supply drivers."""
    
    def __init__(self):
        self._resource = None
        self._connected = False
        self._measurement_thread = None
        self._stop_thread = threading.Event()
        self._data_queue = queue.Queue()
        
    @abstractmethod
    def connect(self, resource_name: str) -> bool:
        """Connect to the instrument."""
        pass
    
    @abstractmethod
    def disconnect(self) -> None:
        """Disconnect from the instrument."""
        pass
    
    @abstractmethod
    def set_voltage(self, voltage: float, channel: int = 1) -> None:
        """Set the output voltage."""
        pass
    
    @abstractmethod
    def set_current(self, current: float, channel: int = 1) -> None:
        """Set the current limit."""
        pass
    
    @abstractmethod
    def measure_voltage(self, channel: int = 1) -> float:
        """Measure the output voltage."""
        pass
    
    @abstractmethod
    def measure_current(self, channel: int = 1) -> float:
        """Measure the output current."""
        pass
    
    @abstractmethod
    def output_on(self, channel: int = 1) -> None:
        """Turn on the output."""
        pass
    
    @abstractmethod
    def output_off(self, channel: int = 1) -> None:
        """Turn off the output."""
        pass
    
    def start_measurements(self, interval: float = 0.2) -> None:
        """Start continuous measurements in background thread."""
        if not self._measurement_thread:
            self._stop_thread.clear()
            self._measurement_thread = threading.Thread(
                target=self._measurement_loop,
                args=(interval,),
                daemon=True
            )
            self._measurement_thread.start()
    
    def stop_measurements(self) -> None:
        """Stop continuous measurements."""
        if self._measurement_thread:
            self._stop_thread.set()
            self._measurement_thread.join()
            self._measurement_thread = None
    
    def get_latest_measurement(self) -> Optional[Dict]:
        """Get the latest measurement from the queue."""
        try:
            return self._data_queue.get_nowait()
        except queue.Empty:
            return None
    
    def _measurement_loop(self, interval: float) -> None:
        """Background measurement loop."""
        while not self._stop_thread.is_set():
            try:
                if hasattr(self, 'is_output_on') and not self.is_output_on():
                    # Output is off, skip measurement
                    time.sleep(interval)
                    continue
                voltage = self.measure_voltage()
                current = self.measure_current()
                self._data_queue.put({
                    'timestamp': time.time(),
                    'voltage': voltage,
                    'current': current
                })
            except Exception as e:
                print(f"Measurement error: {e}")
            time.sleep(interval)
