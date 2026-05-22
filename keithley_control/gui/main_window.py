"""Main window for the Keithley Power Supply Control application."""
# with channel as tabbed

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QComboBox, QTextEdit,
    QTreeWidget, QTreeWidgetItem, QSplitter, QFrame, QTabWidget, QFileDialog,
    QGroupBox, QCheckBox, QLineEdit, QMessageBox, QApplication, QMenu
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QBrush, QColor
import pyqtgraph as pg
import serial
import serial.tools.list_ports
import pyvisa
import base64
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
import time
import tempfile
from urllib.parse import urlparse

try:
    import paho.mqtt.client as mqtt
except Exception:  # pragma: no cover - optional runtime dependency
    mqtt = None

from ..drivers.base import PowerSupplyDriver
from ..drivers.etommens import EtommensDriver
from ..drivers.keithley_2280s import Keithley2280S
from .power_supply_panel import PowerSupplyPanel
from .user_management_panel import UserManagementPanel
from .sleep_inhibitor import SleepInhibitor
from PyQt6.QtCore import Qt, QTimer, QObject, QThread, pyqtSignal, pyqtSlot



# =============== SWITCH BETWEEN MODES HERE =================
USE_PER_CHANNEL_TIMERS = True   # True -> Mode A; False -> Mode B
MASTER_TICK_MS = 150            # heartbeat for Mode B
# ===========================================================


def load_local_env() -> None:
    for parent in Path(__file__).resolve().parents:
        env_path = parent / ".env"
        if not env_path.exists():
            continue
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        return


def load_dashboard_config() -> Dict[str, Any]:
    for parent in Path(__file__).resolve().parents:
        cfg_path = parent / "dashboard_config.json"
        if not cfg_path.exists():
            continue
        try:
            return json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name, "").strip().lower()
    if not value:
        return default
    return value in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def channel_number(channel_key: Any) -> int:
    text = str(channel_key or "ch1").lower()
    digits = "".join(ch for ch in text if ch.isdigit())
    return max(1, int(digits or "1"))


def to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def sanitized_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in dict(settings or {}).items() if key != "csvDirectory"}


class MqttGuiBridge(QObject):
    command_received = pyqtSignal(dict)
    connection_changed = pyqtSignal(bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        load_local_env()
        dashboard_config = load_dashboard_config()
        tls_enabled = env_bool("SORAFUEL_MQTT_TLS", False)
        default_port = 8883 if tls_enabled else int(dashboard_config.get("MQTT_PORT") or 1883)
        default_topic = os.environ.get("SORAFUEL_MQTT_TOPIC", "AIM_Helix").strip()
        self.host = os.environ.get("SORAFUEL_MQTT_HOST", str(dashboard_config.get("MQTT_BROKER") or "")).strip()
        self.port = env_int("SORAFUEL_MQTT_PORT", default_port)
        self.username = os.environ.get("SORAFUEL_MQTT_USERNAME", str(dashboard_config.get("TEST_USERNAME") or "")).strip()
        self.password = os.environ.get("SORAFUEL_MQTT_PASSWORD", str(dashboard_config.get("TEST_PASSWORD") or ""))
        self.tls_enabled = tls_enabled
        self.command_topic = os.environ.get("SORAFUEL_MQTT_COMMAND_TOPIC", default_topic).strip()
        self.status_topic = os.environ.get("SORAFUEL_MQTT_STATUS_TOPIC", f"{default_topic}/status").strip()
        self.reading_topic = os.environ.get("SORAFUEL_MQTT_READING_TOPIC", f"{default_topic}/readings").strip()
        self.lsv_live_topic = os.environ.get("SORAFUEL_MQTT_LSV_LIVE_TOPIC", f"{default_topic}/lsv").strip()
        self.platform_endpoint = os.environ.get(
            "SORAFUEL_PLATFORM_ENDPOINT",
            os.environ.get(
                "SORAFUEL_API_ENDPOINT",
                "https://jx3zpic3k5.execute-api.ap-southeast-2.amazonaws.com",
            ),
        ).strip().rstrip("/")
        self.rack_code = os.environ.get("SORAFUEL_MQTT_RACK_CODE", str(dashboard_config.get("RACK_CODE") or "rack-02")).strip()
        self.device_key = os.environ.get("SORAFUEL_MQTT_DEVICE_KEY", "ps").strip()
        self.client = None
        self.connected = False

    def start(self) -> None:
        if mqtt is None:
            self.connection_changed.emit(False, "paho-mqtt is not installed")
            return
        if not self.host:
            self.connection_changed.emit(False, "SORAFUEL_MQTT_HOST is not configured")
            return

        client_id = f"sorafuel-gui-ps-{os.getpid()}-{int(time.time())}"
        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        except Exception:
            client = mqtt.Client(client_id=client_id)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        if self.username or self.password:
            client.username_pw_set(self.username, self.password)
        if self.tls_enabled:
            client.tls_set()
        self.client = client
        try:
            client.connect(self.host, self.port, 30)
            client.loop_start()
        except Exception as exc:
            self.connection_changed.emit(False, f"MQTT connection failed: {exc}")

    def stop(self) -> None:
        if not self.client:
            return
        try:
            self.connected = False
            self.client.loop_stop()
            self.client.disconnect()
        except Exception:
            pass

    def publish_json(self, topic: str, payload: Dict[str, Any], retain: bool = False) -> None:
        if not self.client or not self.connected or not topic:
            return
        self.client.publish(topic, json.dumps(payload, separators=(",", ":")), qos=1, retain=retain)

    def _on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        self.connected = True
        client.subscribe(self.command_topic, qos=1)
        self.connection_changed.emit(True, f"MQTT connected on {self.command_topic}")

    def _on_disconnect(self, client, userdata, disconnect_flags=None, reason_code=None, properties=None) -> None:
        self.connected = False
        self.connection_changed.emit(False, f"MQTT disconnected: {reason_code}")

    def _on_message(self, client, userdata, message) -> None:
        try:
            payload = json.loads(message.payload.decode("utf-8"))
            if isinstance(payload, dict):
                self.command_received.emit(payload)
        except Exception as exc:
            self.connection_changed.emit(False, f"Invalid MQTT command: {exc}")

class MeasureWorker(QObject):
    # name, channel_index, now_wall, voltage, current
    measurement_ready = pyqtSignal(str, int, float, float, float)
    # name, channel_index, error message
    measurement_error = pyqtSignal(str, int, str)

    def __init__(self, drivers: Dict[str, PowerSupplyDriver]):
        super().__init__()
        self._drivers = drivers

    @pyqtSlot(str, int, float)
    def measure_channel(self, name: str, chan_index: int, now_wall: float):
        """Runs in worker thread: blocking VISA reads."""
        driver = self._drivers.get(name)
        if not driver:
            return

        chn = chan_index + 1
        try:
            # These are the slow calls
            voltage = driver.measure_voltage(chn)
            current = driver.measure_current(chn)
            self.measurement_ready.emit(name, chan_index, now_wall, voltage, current)
        except Exception as e:
            self.measurement_error.emit(name, chan_index, str(e))


class MainWindow(QMainWindow):
    """Main application window."""
    request_measure = pyqtSignal(str, int, float)  # name, chan_index, now_wall


    def __init__(self, is_admin=False, db_auth=None):
        super().__init__()
        self.is_admin = is_admin
        self.db_auth = db_auth
        self.sleep_inhibitor = SleepInhibitor()
        self.setWindowTitle("Power Supply Control (Etommens Edition)")
        self.setMinimumSize(1100, 700)
        self.resize(1360, 860)

        self.log_interval = 1
        self.power_supplies: Dict[str, PowerSupplyPanel] = {}
        self.resources: Dict[str, str] = {}
        self.tabs = None
        self.drivers: Dict[str, PowerSupplyDriver] = {}
        self.mqtt_bridge: Optional[MqttGuiBridge] = None
        self.mqtt_heartbeat_timer: Optional[QTimer] = None
        self._last_mqtt_state = "offline"
        self._last_mqtt_command = ""
        self._last_mqtt_command_id = None
        self._last_mqtt_mode = ""
        self._last_mqtt_settings: Dict[str, Any] = {}
        self._last_mqtt_error = ""
        self._pending_finish_command_id = None
        self._pending_finish_command = ""

        # previous values (if you really need per-channel, make dicts keyed by channel)
        self._prev_voltage = {}
        self._prev_current = {}
        self._setVC = True
        self.count_tick = 0

        # Master timer only used in Mode B
        self.acquisition_timer = QTimer(self)
        self.acquisition_timer.setTimerType(Qt.TimerType.PreciseTimer)

        self.init_ui()

        # Timer wiring depending on mode
        if USE_PER_CHANNEL_TIMERS:
            # Mode A: per-channel timers, no master loop required
            # (We still connect acquire_all_data, but it's a no-op in this mode.)
            pass
        else:
            # Mode B: one fast timer + per-channel schedules
            self.acquisition_timer.setInterval(MASTER_TICK_MS)
            self.acquisition_timer.timeout.connect(self.acquire_all_data)
            self.acquisition_timer.start()

        

        # --- Worker thread for async measurements ---
        self.worker_thread = QThread(self)
        self.measure_worker = MeasureWorker(self.drivers)  # passes same drivers dict
        self.measure_worker.moveToThread(self.worker_thread)

        # Main thread -> worker
        self.request_measure.connect(self.measure_worker.measure_channel)
        # Worker -> main thread
        self.measure_worker.measurement_ready.connect(self._on_measurement_ready)
        self.measure_worker.measurement_error.connect(self._on_measurement_error)

        self.worker_thread.start()
        self._start_mqtt_bridge()


    # -------------------------- UI --------------------------

    def init_ui(self):
        """Initialize the user interface."""
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QHBoxLayout(main_widget)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter)

        # Left panel
        left_panel = QWidget()
        left_panel.setMinimumWidth(220)
        left_panel.setMaximumWidth(320)
        left_layout = QVBoxLayout(left_panel)

        instruments_group = QGroupBox("Instruments")
        instruments_layout = QVBoxLayout(instruments_group)
        self.instruments_tree = QTreeWidget()
        self.instruments_tree.setHeaderLabels(["Available Instruments"])
        self.instruments_tree.itemClicked.connect(self.on_instrument_selected)
        self.instruments_tree.itemDoubleClicked.connect(self.on_instrument_double_clicked)
        self.instruments_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.instruments_tree.customContextMenuRequested.connect(self._show_instruments_context_menu)
        instruments_layout.addWidget(self.instruments_tree)

        just_refresh_btn = QPushButton("Add New")
        just_refresh_btn.setToolTip("Scan for newly connected instruments and add them to the list.")
        just_refresh_btn.clicked.connect(self.just_refresh)
        instruments_layout.addWidget(just_refresh_btn)

        refresh_button = QPushButton("Refresh and Connect ALL")
        refresh_button.setToolTip("Refresh the instrument list and (re)connect all detected devices.")
        refresh_button.clicked.connect(self.refresh_instruments)
        instruments_layout.addWidget(refresh_button)

        connect_button = QPushButton("Connect Device")
        connect_button.setToolTip("Connect the selected instrument and open its control tab.")
        connect_button.clicked.connect(self.connect_selected_instrument)
        instruments_layout.addWidget(connect_button)

        disconnect_button = QPushButton("Disconnect")
        disconnect_button.setToolTip("Disconnect the currently selected instrument tab.")
        disconnect_button.clicked.connect(self.disconnect_selected_instrument)
        instruments_layout.addWidget(disconnect_button)

        clearall_button = QPushButton("Clear ALL Devices")
        clearall_button.setToolTip("Disconnect all devices and clear all instrument tabs.")
        clearall_button.clicked.connect(self.clear_all_instruments)
        instruments_layout.addWidget(clearall_button)

        logout_button = QPushButton("Logout")
        logout_button.setToolTip("Log out and return to the login screen.")
        logout_button.setObjectName("LogoutButton")
        logout_button.clicked.connect(self.logout)
        instruments_layout.addWidget(logout_button)

        left_layout.addWidget(instruments_group)
        splitter.addWidget(left_panel)

        # Right panel tabs
        self.tabs = QTabWidget()
        splitter.addWidget(self.tabs)
        splitter.setChildrenCollapsible(False)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([260, 1100])

        if self.is_admin and self.db_auth:
            self.user_mgmt_panel = UserManagementPanel(self.db_auth)
            self.tabs.addTab(self.user_mgmt_panel, "User Management")

        # Populate instruments list
        self.refresh_instruments()

        # Sleep inhibition timer (every 5 seconds)
        self.sleep_timer = QTimer(self)
        self.sleep_timer.timeout.connect(self._update_sleep_inhibition)
        self.sleep_timer.start(5000)

    def _show_instruments_context_menu(self, pos):
        item = self.instruments_tree.itemAt(pos)
        if not item:
            return

        name = item.text(0)
        resource = self.resources.get(name)

        menu = QMenu(self)
        act_connect = menu.addAction("Connect")
        act_disconnect = menu.addAction("Disconnect")
        menu.addSeparator()
        act_copy = menu.addAction("Copy Resource")

        chosen = menu.exec(self.instruments_tree.viewport().mapToGlobal(pos))
        if not chosen:
            return

        if chosen == act_connect:
            self.instruments_tree.setCurrentItem(item)
            self.connect_selected_instrument()
        elif chosen == act_disconnect:
            # Disconnect works from active tab; switch to that tab first if present
            for i in range(self.tabs.count()):
                if self.tabs.tabText(i) == name:
                    self.tabs.setCurrentIndex(i)
                    break
            self.disconnect_selected_instrument()
        elif chosen == act_copy and resource:
            QApplication.clipboard().setText(str(resource))

    def _update_sleep_inhibition(self):
        """Check if any channel is running and inhibit sleep if necessary."""
        is_any_running = False
        for panel in self.power_supplies.values():
            if any(getattr(ch, "channel_running", False) for ch in getattr(panel, "channel_panels", [])):
                is_any_running = True
                break
        
        if is_any_running:
            self.sleep_inhibitor.inhibit()
        else:
            self.sleep_inhibitor.permit()

    def on_instrument_selected(self, item: QTreeWidgetItem, column: int) -> None:
        name = item.data(0, Qt.ItemDataRole.UserRole)
        # Safely find the tab by its text name to avoid index mismatch with the User Management tab
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i) == name:
                self.tabs.setCurrentIndex(i)
                break

    def on_instrument_double_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        """Double-click connects the device if not connected; otherwise focuses its tab."""
        if not item:
            return
        name = item.text(0)

        if name in self.power_supplies:
            # Already connected: just focus its tab
            for i in range(self.tabs.count()):
                if self.tabs.tabText(i) == name:
                    self.tabs.setCurrentIndex(i)
                    return
            return

        # Not connected: select it and connect
        self.instruments_tree.setCurrentItem(item)
        self.connect_selected_instrument()


    # -------------------- Device management --------------------

    def clear_all_instruments(self) -> None:
        has_connected_devices = any(getattr(d, "_connected", False) for d in self.drivers.values())
        if has_connected_devices:
            reply = QMessageBox.question(
                self,
                "Confirm Clear",
                "Some devices are currently connected. Clearing will disconnect them. Do you want to continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.No:
                return

        # Stop and clear per-channel timers if Mode A
        if USE_PER_CHANNEL_TIMERS:
            for panel in self.power_supplies.values():
                for ch in getattr(panel, "channel_panels", []):
                    if hasattr(ch, "_timer") and ch._timer is not None:
                        ch._timer.stop()
                        ch._timer.deleteLater()
                        ch._timer = None
                        ch.embaled = False

        # Disconnect all
        for driver in self.drivers.values():
            try:
                if getattr(driver, "_connected", False):
                    driver.disconnect()
            except Exception:
                pass

        self.instruments_tree.clear()
        # Surgical clear: remove all tabs EXCEPT User Management
        for i in range(self.tabs.count() - 1, -1, -1):
            if self.tabs.tabText(i) != "User Management":
                self.tabs.removeTab(i)
        self.power_supplies.clear()
        self.resources.clear()
        self.drivers.clear()
    
    def just_refresh(self) -> None:
        try:
            ports = serial.tools.list_ports.comports()
            for port in ports:
                name = f"{port.device} - {port.description}"
                
                # Check if already in tree
                existing_items = self.instruments_tree.findItems(name, Qt.MatchFlag.MatchExactly, 0)
                
                if not existing_items:
                    item = QTreeWidgetItem(self.instruments_tree)
                    item.setText(0, name)
                    item.setData(0, Qt.ItemDataRole.UserRole, port.device)
                    self.resources[name] = port.device
                    
                    if name in self.power_supplies:
                        item.setForeground(0, QBrush(QColor("green")))
                    else:
                        item.setForeground(0, QBrush(QColor("red")))
                        
        except Exception as e:
            print(f"Error listing serial ports: {e}")

        for resource in self._discover_visa_resources():
            name = f"{resource} - VISA Resource"
            existing_items = self.instruments_tree.findItems(name, Qt.MatchFlag.MatchExactly, 0)
            if not existing_items:
                item = QTreeWidgetItem(self.instruments_tree)
                item.setText(0, name)
                item.setData(0, Qt.ItemDataRole.UserRole, resource)
                self.resources[name] = resource
                item.setForeground(0, QBrush(QColor("red")))
            
        QMessageBox.information(
            self,
            "New Device Info",
            "Available Serial/VISA devices are listed in Red.\nSelect a device and click 'Connect Device' to initialize it."
        )

    def refresh_instruments(self) -> None:
        has_connected_devices = any(getattr(d, "_connected", False) for d in self.drivers.values())
        if has_connected_devices:
            reply = QMessageBox.question(
                self,
                "Confirm Refresh",
                "Some devices are currently connected. Refreshing will disconnect them. Do you want to continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.No:
                return

        # Disconnect all
        for driver in self.drivers.values():
            try:
                if getattr(driver, "_connected", False):
                    driver.disconnect()
            except Exception:
                pass

        self.instruments_tree.clear()
        for i in range(self.tabs.count() - 1, -1, -1):
            if self.tabs.tabText(i) != "User Management":
                self.tabs.removeTab(i)
        self.power_supplies.clear()
        self.resources.clear()
        self.drivers.clear()

        try:
            ports = serial.tools.list_ports.comports()
            for port in ports:
                name = f"{port.device} - {port.description}"
                item = QTreeWidgetItem(self.instruments_tree)
                item.setText(0, name)
                item.setData(0, Qt.ItemDataRole.UserRole, port.device)
                self.resources[name] = port.device
                item.setForeground(0, QBrush(QColor("red")))
        except Exception as e:
            print(f"Error listing serial ports: {e}")

        for resource in self._discover_visa_resources():
            name = f"{resource} - VISA Resource"
            item = QTreeWidgetItem(self.instruments_tree)
            item.setText(0, name)
            item.setData(0, Qt.ItemDataRole.UserRole, resource)
            self.resources[name] = resource
            item.setForeground(0, QBrush(QColor("red")))

    def _discover_visa_resources(self):
        """Find VISA instruments likely to be SCPI-capable PSUs."""
        resources = []
        try:
            rm = pyvisa.ResourceManager()
            discovered = rm.list_resources()
            for resource in discovered:
                upper = resource.upper()
                # Skip pure serial-style VISA aliases to avoid duplicate COM entries.
                if upper.startswith("ASRL"):
                    continue
                if upper.startswith(("USB", "TCPIP", "GPIB")) and resource not in resources:
                    resources.append(resource)
        except Exception as e:
            print(f"Error listing VISA resources: {e}")
        return resources

    def _driver_for_resource(self, resource: str) -> PowerSupplyDriver:
        """Pick a driver based on resource address style."""
        resource_upper = (resource or "").upper()
        if resource_upper.startswith("COM") or resource_upper.startswith("/DEV/TTY"):
            return EtommensDriver()
        return Keithley2280S()

    def connect_selected_instrument(self) -> None:
        selected_items = self.instruments_tree.selectedItems()
        if not selected_items:
            QMessageBox.warning(self, "No Instrument Selected", "Please select an instrument from the list to connect.")
            return
        item = selected_items[0]
        name = item.text(0)
        resource = self.resources.get(name)
        
        if name in self.power_supplies:
            QMessageBox.information(self, "Already Connected", f"Instrument '{name}' is already connected.")
            return
        
        try:
            # For serial ports, 'resource' is the port name (e.g. COM3)
            # We default to 1 channel, but add_power_supply will adjust after identification
            self.add_power_supply(name, resource, num_channels=1)

            # DON'T remove the item - just update its color
            # The item stays in the tree but shows as connected (green)
            item.setForeground(0, QBrush(QColor("green")))
            
            QMessageBox.information(self, "Connected", f"Instrument '{name}' connected successfully.")

        except Exception as e:
            QMessageBox.warning(self, "Connection Error", f"Could not connect to instrument '{name}': {e}")
            
    def disconnect_selected_instrument(self):
        current_index = self.tabs.currentIndex()
        if current_index == -1:
            QMessageBox.warning(self, "No Instrument Selected", 
                            "Please select an instrument tab to disconnect.")
            return
        name = self.tabs.tabText(current_index)
        if name == "User Management":
            return # Don't disconnect the management panel
            
        existing_items = self.instruments_tree.findItems(name, Qt.MatchFlag.MatchExactly, 0)

        driver = self.drivers.get(name)
        panel = self.power_supplies.get(name)  # Get the panel before deleting
        
        if driver:
            try:
                # --- FIX: Stop timers before disconnecting ---
                if USE_PER_CHANNEL_TIMERS and panel:
                    # Stop and clean up per-channel timers
                    for ch in getattr(panel, "channel_panels", []):
                        if hasattr(ch, "_timer") and ch._timer is not None:
                            ch._timer.stop()
                            ch._timer.deleteLater()
                            ch._timer = None
                
                # Now disconnect the driver
                driver.disconnect()
                QMessageBox.information(self, "Disconnected", 
                                    f"Instrument {name} disconnected.")
                
                item = existing_items[0]
                item.setForeground(0, QBrush(QColor("red")))
                
                # Remove from UI and data structures
                self.tabs.removeTab(current_index)
                del self.power_supplies[name]
                print(self.power_supplies.values())
                del self.drivers[name]
                
            except Exception as e:
                QMessageBox.warning(self, "Disconnect Error", 
                                f"Error disconnecting {name}: {e}")
        else:
            QMessageBox.warning(self, "Not Connected", 
                            f"Instrument {name} is not connected.")
                
    def add_power_supply(self, name: str, resource: str, num_channels: int = 3) -> None:
        if name in self.power_supplies:
            return

        driver = self._driver_for_resource(resource)
        if not driver.connect(resource):
            raise RuntimeError(f"Could not connect to resource: {resource}")
        self.drivers[name] = driver

        detected_channels = int(
            getattr(driver, "_numOfChannels", getattr(driver, "_num_channels", num_channels))
        )
        panel = PowerSupplyPanel(num_channels=max(1, detected_channels))
        panel.instrument_model = getattr(driver, "_model", "Unknown")
        self.power_supplies[name] = panel
        self.resources[name] = resource
        self.tabs.addTab(panel, name)

        # Check if item with this name already exists in the tree
        existing_items = self.instruments_tree.findItems(name, Qt.MatchFlag.MatchExactly, 0)
        
        if not existing_items:
            # This shouldn't normally happen if connecting from the tree
            # But just in case, create the item
            item = QTreeWidgetItem(self.instruments_tree)
            item.setToolTip(0, name)
            item.setText(0, name)
            item.setData(0, Qt.ItemDataRole.UserRole, name)
            item.setForeground(0, QBrush(QColor("green")))
        else:
            # Item exists - just update its color to green
            item = existing_items[0]
            item.setForeground(0, QBrush(QColor("green")))
        
        # Attach timers/schedules depending on mode
        if USE_PER_CHANNEL_TIMERS:
            self._attach_channel_timers(name, panel)
        else:
            self._attach_channel_schedules(panel)

    # -------------------- MQTT web-control bridge --------------------

    def _start_mqtt_bridge(self) -> None:
        self.mqtt_bridge = MqttGuiBridge(self)
        self.mqtt_bridge.command_received.connect(self._on_mqtt_command_received)
        self.mqtt_bridge.connection_changed.connect(self._on_mqtt_connection_changed)
        self.mqtt_bridge.start()

        self.mqtt_heartbeat_timer = QTimer(self)
        self.mqtt_heartbeat_timer.setInterval(2000)
        self.mqtt_heartbeat_timer.timeout.connect(self._publish_mqtt_status)
        self.mqtt_heartbeat_timer.start()

    def _current_mqtt_target(self) -> Optional[Tuple[str, PowerSupplyPanel]]:
        if not self.power_supplies:
            return None
        current_index = self.tabs.currentIndex() if self.tabs else -1
        if current_index >= 0:
            current_name = self.tabs.tabText(current_index)
            panel = self.power_supplies.get(current_name)
            if panel:
                return current_name, panel
        name = next(iter(self.power_supplies))
        return name, self.power_supplies[name]

    def _set_device_tab_current(self, device_name: str) -> None:
        if not self.tabs:
            return
        for index in range(self.tabs.count()):
            if self.tabs.tabText(index) == device_name:
                if self.tabs.currentIndex() != index:
                    self.tabs.setCurrentIndex(index)
                return

    def _mqtt_target_channel(self, channel_key: Any) -> Optional[Tuple[str, PowerSupplyPanel, Any, int]]:
        target = self._current_mqtt_target()
        if not target:
            return None
        name, panel = target
        channels = getattr(panel, "channel_panels", [])
        if not channels:
            return None
        channel_key_provided = channel_key is not None and str(channel_key).strip() != ""
        if channel_key_provided:
            chn = min(channel_number(channel_key), len(channels))
        elif hasattr(panel, "channel_tabs"):
            chn = min(max(panel.channel_tabs.currentIndex() + 1, 1), len(channels))
        else:
            chn = 1
        self._set_device_tab_current(name)
        if hasattr(panel, "channel_tabs"):
            if panel.channel_tabs.currentIndex() != chn - 1:
                panel.channel_tabs.setCurrentIndex(chn - 1)
        return name, panel, channels[chn - 1], chn

    @pyqtSlot(bool, str)
    def _on_mqtt_connection_changed(self, connected: bool, message: str) -> None:
        self._last_mqtt_state = "ready" if connected else "offline"
        for panel in self.power_supplies.values():
            for channel_panel in getattr(panel, "channel_panels", []):
                if not getattr(channel_panel, "_status", False):
                    channel_panel.status_label.setText(message)
        self._publish_mqtt_status(self._last_mqtt_state)

    @pyqtSlot(dict)
    def _on_mqtt_command_received(self, payload: Dict[str, Any]) -> None:
        command_type = str(payload.get("type") or "").strip()
        self._last_mqtt_command = command_type
        self._last_mqtt_command_id = payload.get("commandId")
        target_channel_key = None if command_type in {"prepare_dc", "prepare_lsv"} else payload.get("channelKey")
        target = self._mqtt_target_channel(target_channel_key)
        if not target:
            self._publish_mqtt_status("no_device", {
                "connected": False,
                "error": "No connected power supply device is available in the GUI.",
            })
            return
        name, panel, channel_panel, channel = target
        driver = self.drivers.get(name)
        if not driver or not getattr(driver, "_connected", False):
            self._publish_mqtt_status("no_driver", {
                "connected": False,
                "error": f"No connected driver for {name}.",
            })
            return

        try:
            self._apply_mqtt_settings_to_channel(channel_panel, payload)
            self._execute_mqtt_command(command_type, driver, channel_panel, channel, payload)
        except Exception as exc:
            channel_panel.status_label.setText(f"MQTT command failed: {exc}")
            self._publish_mqtt_status("error", {"error": str(exc), "lastCommand": command_type})

    def _execute_mqtt_command(self, command_type: str, driver: PowerSupplyDriver,
                              channel_panel, channel: int, payload: Dict[str, Any]) -> None:
        mode = str(payload.get("mode") or "").strip().lower()
        settings = payload.get("settings") or {}

        if command_type == "prepare_dc":
            self._prepare_mqtt_dc(channel_panel, payload)
            return
        if command_type == "prepare_lsv":
            self._prepare_mqtt_lsv(channel_panel, payload)
            return
        if command_type == "load_sweep_file":
            self._mqtt_load_sweep_file(channel_panel, payload)
            return
        if command_type == "reset_lsv_run":
            self._mqtt_reset_lsv_run(channel_panel, payload)
            return
        if command_type == "update_settings":
            self._apply_live_mqtt_setpoints(driver, channel_panel, channel)
            channel_panel.status_label.setText("MQTT settings synced")
            self._publish_mqtt_status("settings_synced")
            return
        if command_type == "stop_output":
            self._mqtt_stop_channel(
                driver,
                channel_panel,
                channel,
                "stopped",
                send_end_status=bool(settings.get("sendEndStatus")),
                finish_dc=bool(settings.get("promptEndStatus")) or "sendEndStatus" in settings,
                prompt_end_status=bool(settings.get("promptEndStatus")),
            )
            return
        if command_type == "stop_bias":
            if settings.get("promptResponseOnly"):
                resolved = False
                if hasattr(channel_panel, "resolve_mqtt_end_experiment_prompt"):
                    resolved = channel_panel.resolve_mqtt_end_experiment_prompt(bool(settings.get("sendEndStatus")))
                if resolved:
                    self._pending_finish_command_id = self._last_mqtt_command_id
                    self._pending_finish_command = self._last_mqtt_command or "stop_bias"
                    self._last_mqtt_command_id = None
                else:
                    self._publish_mqtt_status("finish_response_missing", {
                        "sendEndStatus": bool(settings.get("sendEndStatus")),
                        "promptResolved": False,
                    })
                return
            self._mqtt_stop_channel(driver, channel_panel, channel, "stopped", bool(settings.get("sendEndStatus")), finish_dc=True)
            return
        if command_type in {"pause_dc"}:
            self._mqtt_pause_bias_output(driver, channel_panel, channel)
            return
        if command_type in {"resume_dc", "set_bias_output"}:
            self._mqtt_resume_bias_output(driver, channel_panel, channel)
            return
        if command_type in {"pause_voltage_sweep", "pause_current_sweep"}:
            self._mqtt_pause_sweep(driver, channel_panel, channel, command_type)
            return
        if command_type in {"stop_voltage_sweep", "stop_current_sweep"}:
            self._mqtt_stop_channel(driver, channel_panel, channel, "stopped", bool(settings.get("sendEndStatus")))
            return
        if command_type == "start_voltage_sweep" or (command_type == "start_dc" and mode == "voltage"):
            self._mqtt_start_voltage_sweep(driver, channel_panel, channel)
            return
        if command_type == "start_current_sweep" or (command_type == "start_dc" and mode == "current"):
            self._mqtt_start_current_sweep(driver, channel_panel, channel)
            return
        if command_type == "start_dc":
            self._mqtt_resume_bias_output(driver, channel_panel, channel, reset_run_state=True)
            return

        channel_panel.status_label.setText(f"MQTT command ignored: {command_type}")
        self._publish_mqtt_status("ignored", {"lastCommand": command_type})

    def _set_mqtt_superid(self, channel_panel, super_id: Any) -> None:
        super_id = str(super_id or "").strip()
        if not super_id:
            return
        try:
            channel_panel.fields.blockSignals(True)
            if channel_panel.fields.findText(super_id) == -1:
                channel_panel.fields.addItem(super_id)
            channel_panel.fields.setCurrentText(super_id)
        finally:
            channel_panel.fields.blockSignals(False)
        channel_panel.superid_edit.setText(super_id)
        channel_panel._superid = super_id
        channel_panel.current_experiment = super_id
        channel_panel._obj = super_id.split("-", 1)[0]
        try:
            channel_panel._on_superid_changed()
        except Exception as exc:
            channel_panel.status_label.setText(f"SuperID lookup skipped: {exc}")

    def _channel_has_active_csv_for_superid(self, channel_panel, super_id: Any) -> bool:
        expected_super_id = str(super_id or "").strip()
        current_super_id = str(getattr(channel_panel, "_superid", "") or channel_panel.superid_edit.text() or "").strip()
        if expected_super_id and current_super_id and expected_super_id != current_super_id:
            return False
        csv_path = getattr(channel_panel, "_csv_path", None)
        if not csv_path:
            return False
        try:
            path_exists = Path(csv_path).exists()
        except Exception:
            path_exists = False
        csv_file = getattr(channel_panel, "_csv_file", None)
        file_open = bool(csv_file and not getattr(csv_file, "closed", True))
        has_buffered_rows = bool(getattr(channel_panel, "data", None) or getattr(channel_panel, "_pending_send", None))
        is_running_or_paused = bool(
            getattr(channel_panel, "output_on", False)
            or getattr(channel_panel, "_status", False)
            or getattr(channel_panel, "channel_running", False)
            or getattr(channel_panel, "voltage_sweeping", False)
            or getattr(channel_panel, "current_sweeping", False)
        )
        return path_exists and (file_open or has_buffered_rows or is_running_or_paused)

    def _mqtt_error_state(self, message: Any) -> str:
        text = str(message or "").lower()
        if "token is missing" in text or "token missing" in text:
            return "token_required"
        if "invalid api token" in text or "invalid token" in text or "401" in text or "403" in text:
            return "token_invalid"
        if "sync" in text:
            return "sync_failed"
        return "error"

    def _publish_mqtt_error(self, message: Any, extra: Optional[Dict[str, Any]] = None) -> None:
        text = str(message or "Power supply command failed")
        payload = {"error": text}
        if extra:
            payload.update(extra)
        self._publish_mqtt_status(self._mqtt_error_state(text), payload)

    def _prepare_mqtt_dc(self, channel_panel, payload: Dict[str, Any]) -> None:
        settings = payload.get("settings") or {}
        super_id = payload.get("meaId") or settings.get("experiment")
        try:
            self._set_mqtt_superid(channel_panel, super_id)
            channel_panel.radio_dcps.setChecked(True)
            if hasattr(channel_panel, "_post_sync_status"):
                channel_panel._post_sync_status(raise_errors=True)
        except Exception as exc:
            channel_panel.status_label.setText(str(exc))
            self._publish_mqtt_error(exc, {
                "synced": False,
                "directorySelected": bool(getattr(channel_panel, "_file_directory", None)),
            })
            return

        preserved_existing_csv = False
        if getattr(channel_panel, "_file_directory", None):
            try:
                if self._channel_has_active_csv_for_superid(channel_panel, super_id):
                    preserved_existing_csv = True
                else:
                    channel_panel.handle_set_filename()
            except Exception as exc:
                message = f"Filename prepare failed: {exc}"
                channel_panel.status_label.setText(message)
                self._publish_mqtt_status("filename_failed", {
                    "error": message,
                    "synced": True,
                    "directorySelected": True,
                })
                return
        channel_panel.status_label.setText("MQTT DC prepared")
        channel_panel.sync_status.setText(f"🟢 Synced ID: {super_id}")
        channel_panel.sync_status.setStyleSheet("color: green; font-weight: bold;")
        self._publish_mqtt_status("prepared", {
            "synced": True,
            "tokenConfigured": bool(str(getattr(channel_panel, "_api_token", "") or "").strip()),
            "directorySelected": bool(getattr(channel_panel, "_file_directory", None)),
            "csvPreserved": preserved_existing_csv,
        })

    def _prepare_mqtt_lsv(self, channel_panel, payload: Dict[str, Any]) -> None:
        settings = payload.get("settings") or {}
        super_id = payload.get("meaId") or settings.get("experiment")
        try:
            self._set_mqtt_superid(channel_panel, super_id)
            channel_panel.radio_lsv.setChecked(True)
            if hasattr(channel_panel, "_post_sync_status"):
                channel_panel._post_sync_status(raise_errors=True)
        except Exception as exc:
            channel_panel.status_label.setText(str(exc))
            self._publish_mqtt_error(exc, {
                "synced": False,
                "directorySelected": bool(getattr(channel_panel, "_file_directory", None)),
            })
            return

        preserved_existing_csv = False
        if getattr(channel_panel, "_file_directory", None):
            try:
                if self._channel_has_active_csv_for_superid(channel_panel, super_id):
                    preserved_existing_csv = True
                else:
                    channel_panel.handle_set_filename()
            except Exception as exc:
                message = f"LSV filename prepare failed: {exc}"
                channel_panel.status_label.setText(message)
                self._publish_mqtt_status("filename_failed", {
                    "error": message,
                    "synced": True,
                    "directorySelected": True,
                })
                return
        channel_panel.status_label.setText("MQTT LSV prepared")
        channel_panel.sync_status.setText(f"🟢 Synced ID: {super_id}")
        channel_panel.sync_status.setStyleSheet("color: green; font-weight: bold;")
        self._publish_mqtt_status("prepared_lsv", {
            "synced": True,
            "tokenConfigured": bool(str(getattr(channel_panel, "_api_token", "") or "").strip()),
            "directorySelected": bool(getattr(channel_panel, "_file_directory", None)),
            "csvPreserved": preserved_existing_csv,
            "sweepFileLoaded": bool(getattr(channel_panel, "list_mode_loaded", False)),
            "loadedSweepFileName": str(getattr(channel_panel, "loaded_sweep_file_name", "") or ""),
            "sweepFileStepCount": len(getattr(channel_panel, "list_mode_steps", []) or []),
        })

    def _mqtt_load_sweep_file(self, channel_panel, payload: Dict[str, Any]) -> None:
        settings = payload.get("settings") or {}
        file_name = os.path.basename(str(settings.get("sweepFileName") or "sweep-file.csv").strip()) or "sweep-file.csv"
        content = str(settings.get("sweepFileContentBase64") or "").strip()
        if not content:
            self._publish_mqtt_status("sweep_file_required", {"error": "Sweep file content was not provided."})
            return
        if "," in content and content.lower().startswith("data:"):
            content = content.split(",", 1)[1]
        try:
            raw = base64.b64decode(content, validate=False)
            if not raw:
                raise ValueError("Decoded sweep file is empty.")
            sweep_dir = Path(tempfile.gettempdir()) / "sorafuel_sweep_files"
            sweep_dir.mkdir(parents=True, exist_ok=True)
            target = sweep_dir / file_name
            target.write_bytes(raw)
            try:
                channel_panel.parse_list_mode_file(str(target), show_message=False)
            except TypeError:
                channel_panel.parse_list_mode_file(str(target))
            if not getattr(channel_panel, "list_mode_loaded", False):
                raise RuntimeError("The sweep file could not be loaded.")
            channel_panel.loaded_sweep_file_name = file_name
            channel_panel.sweep_file_radio.setChecked(True)
            channel_panel.current_sweep_file_radio.setChecked(True)
            channel_panel.logging_interval.setValue(1)
            channel_panel.radio_lsv.setChecked(True)
            channel_panel.status_label.setText(f"Loaded sweep file: {file_name}")
            self._publish_mqtt_status("sweep_file_loaded", {
                "sweepFileLoaded": True,
                "loadedSweepFileName": file_name,
                "sweepFileStepCount": len(getattr(channel_panel, "list_mode_steps", []) or []),
            })
        except Exception as exc:
            message = f"Failed to load sweep file: {exc}"
            channel_panel.status_label.setText(message)
            self._publish_mqtt_status("sweep_file_required", {
                "error": message,
                "sweepFileLoaded": False,
            })

    def _mqtt_reset_lsv_run(self, channel_panel, payload: Dict[str, Any]) -> None:
        settings = payload.get("settings") or {}
        action = str(settings.get("resetAction") or "").strip().lower()
        if action not in {"keep", "new", "append"}:
            self._publish_mqtt_status("error", {"error": "Unsupported LSV reset action."})
            return
        try:
            if not channel_panel.reset_experiment(action=action):
                raise RuntimeError("LSV reset was cancelled or failed.")
        except Exception as exc:
            message = f"LSV reset failed: {exc}"
            channel_panel.status_label.setText(message)
            self._publish_mqtt_status("error", {"error": message})
            return
        channel_panel.status_label.setText("MQTT LSV reset ready")
        self._publish_mqtt_status("reset_ready", {
            "resetAction": action,
            "sweepComplete": False,
            "currentRun": getattr(channel_panel, "current_run", 1),
            "csvPath": getattr(channel_panel, "_csv_path", ""),
            "loadedSweepFileName": str(getattr(channel_panel, "loaded_sweep_file_name", "") or ""),
        })

    def _set_spin_value(self, widget, value: Any) -> None:
        if value is None or value == "":
            return
        try:
            number = float(value)
            if hasattr(widget, "minimum"):
                number = max(float(widget.minimum()), min(float(widget.maximum()), number))
            if hasattr(widget, "decimals"):
                widget.setValue(number)
            else:
                widget.setValue(int(round(number)))
        except Exception:
            pass

    def _set_line_value(self, widget, value: Any) -> None:
        if value is None:
            return
        text = str(value)
        if text:
            widget.setText(text)

    def _endpoint_base(self, value: Any) -> str:
        raw = str(value or "").strip().rstrip("/")
        if not raw:
            return ""
        parsed = urlparse(raw if "://" in raw else "https://" + raw)
        if not parsed.netloc:
            return ""
        scheme = parsed.scheme or "https"
        return f"{scheme}://{parsed.netloc}".rstrip("/")

    def _platform_endpoint_for_command(self, candidate: Any) -> str:
        configured = self._endpoint_base(getattr(self.mqtt_bridge, "platform_endpoint", ""))
        incoming = self._endpoint_base(candidate)
        if not configured:
            return incoming
        if incoming and urlparse(incoming).netloc == urlparse(configured).netloc:
            return incoming
        return configured

    def _configure_channel_for_web_mqtt(self, channel_panel, endpoint: str) -> None:
        bridge = getattr(self, "mqtt_bridge", None)
        if endpoint and hasattr(channel_panel, "api_edit"):
            channel_panel.api_edit.setText(endpoint)

        if hasattr(channel_panel, "transport_combo"):
            mqtt_index = channel_panel.transport_combo.findText("MQTT")
            if mqtt_index >= 0 and channel_panel.transport_combo.currentIndex() != mqtt_index:
                channel_panel.transport_combo.setCurrentIndex(mqtt_index)

        if bridge:
            channel_panel._web_mqtt_host = bridge.host
            channel_panel._web_mqtt_port = bridge.port
            channel_panel._web_mqtt_username = bridge.username
            channel_panel._web_mqtt_password = bridge.password
            channel_panel._web_mqtt_reading_topic = bridge.reading_topic
            channel_panel._web_mqtt_lsv_live_topic = bridge.lsv_live_topic
            channel_panel._web_mqtt_rack_code = bridge.rack_code
            channel_panel._web_mqtt_device_key = bridge.device_key

            if hasattr(channel_panel, "mqtt_host_edit"):
                channel_panel.mqtt_host_edit.setText(bridge.host)
            if hasattr(channel_panel, "mqtt_port_spin"):
                channel_panel.mqtt_port_spin.setValue(int(bridge.port))
            if hasattr(channel_panel, "mqtt_topic_edit"):
                channel_panel.mqtt_topic_edit.setText(bridge.reading_topic)
            if hasattr(channel_panel, "mqtt_user_edit"):
                channel_panel.mqtt_user_edit.setText(bridge.username)
            if hasattr(channel_panel, "mqtt_password_edit"):
                channel_panel.mqtt_password_edit.setText(bridge.password)

        if endpoint and hasattr(channel_panel, "_save_endpoint_secure"):
            try:
                channel_panel._save_endpoint_secure(endpoint)
            except Exception:
                pass
        if hasattr(channel_panel, "_persist_mqtt_config"):
            try:
                channel_panel._persist_mqtt_config()
            except Exception:
                pass

    def _apply_mqtt_settings_to_channel(self, channel_panel, payload: Dict[str, Any]) -> None:
        settings = payload.get("settings") or {}
        self._last_mqtt_command = str(payload.get("type") or "")
        self._last_mqtt_command_id = payload.get("commandId")
        self._last_mqtt_mode = str(payload.get("mode") or "")
        self._last_mqtt_settings = sanitized_settings(settings)

        endpoint = self._platform_endpoint_for_command(settings.get("apiEndpoint"))
        self._configure_channel_for_web_mqtt(channel_panel, endpoint)

        super_id = payload.get("meaId") or settings.get("experiment")
        if super_id:
            self._set_mqtt_superid(channel_panel, super_id)

        self._set_spin_value(channel_panel.flow_rate_spin_a, settings.get("flowRateA"))
        self._set_spin_value(channel_panel.flow_rate_spin_c, settings.get("flowRateC"))
        channel_panel.flow_rateA = channel_panel.flow_rate_spin_a.value()
        channel_panel.flow_rateC = channel_panel.flow_rate_spin_c.value()

        if "sendToServer" in settings:
            send_value = settings.get("sendToServer")
            send_enabled = str(send_value).strip().lower() not in {"0", "false", "no", "off", ""}
            if not isinstance(send_value, str):
                send_enabled = bool(send_value)
            if channel_panel.send_checkbox.isChecked() != send_enabled:
                channel_panel.send_checkbox.setChecked(send_enabled)

        run_kind = str(settings.get("runKind") or "DCPS").strip().upper()
        channel_panel.radio_lsv.setChecked(run_kind == "LSV")
        channel_panel.radio_dcps.setChecked(run_kind != "LSV")

        averaging = settings.get("averagingSamples")
        if averaging is not None:
            channel_panel.set_averaging.setChecked(True)
            self._set_spin_value(channel_panel.averaging_txt_box, averaging)

        self._set_spin_value(channel_panel.voltage_input, settings.get("voltage"))
        self._set_spin_value(channel_panel.current_input, settings.get("currentLimit"))
        self._set_spin_value(channel_panel.sweep_start, settings.get("startVoltage"))
        self._set_spin_value(channel_panel.sweep_stop, settings.get("stopVoltage"))
        self._set_spin_value(channel_panel.sweep_step, settings.get("voltageStepSize"))
        self._set_spin_value(channel_panel.sweep_dwell, settings.get("dwellTimeSeconds"))
        self._set_spin_value(channel_panel.sweep_current, settings.get("sweepCurrent"))
        self._set_spin_value(channel_panel.sweep_count, settings.get("sweepCount"))
        self._set_spin_value(channel_panel.curr_sweep_start, settings.get("startCurrent"))
        self._set_spin_value(channel_panel.curr_sweep_stop, settings.get("stopCurrent"))
        self._set_spin_value(channel_panel.curr_sweep_step, settings.get("currentStepSize"))
        self._set_spin_value(channel_panel.curr_sweep_dwell, settings.get("currentDwellTimeSeconds"))
        self._set_spin_value(channel_panel.curr_sweep_vlimit, settings.get("voltageLimit"))
        self._set_spin_value(channel_panel.curr_sweep_count, settings.get("sweepCount"))
        self._set_spin_value(channel_panel.logging_interval, settings.get("loggingIntervalSeconds"))

        voltage_source = str(settings.get("voltageSource") or "").strip().lower()
        current_source = str(settings.get("currentSource") or "").strip().lower()
        if voltage_source == "file":
            channel_panel.sweep_file_radio.setChecked(True)
        elif voltage_source == "ui":
            channel_panel.sweep_ui_radio.setChecked(True)
        if current_source == "file":
            channel_panel.current_sweep_file_radio.setChecked(True)
        elif current_source == "ui":
            channel_panel.current_sweep_ui_radio.setChecked(True)

    def _apply_live_mqtt_setpoints(self, driver: PowerSupplyDriver, channel_panel, channel: int) -> None:
        if getattr(channel_panel, "voltage_sweeping", False):
            channel_panel._vs_needs_apply = True
            return
        if getattr(channel_panel, "current_sweeping", False):
            channel_panel._cs_needs_apply = True
            return
        if not getattr(channel_panel, "output_on", False):
            return
        driver.set_voltage(channel_panel.voltage_input.value(), channel)
        driver.set_current(channel_panel.current_input.value(), channel)
        driver.output_on(channel)
        self._prev_voltage[channel] = channel_panel.voltage_input.value()
        self._prev_current[channel] = channel_panel.current_input.value()

    def _clear_channel_run_state(self, channel_panel) -> None:
        channel_panel.voltage_sweeping = False
        channel_panel.current_sweeping = False
        channel_panel.voltage_sweep_paused = False
        channel_panel.current_sweep_paused = False
        channel_panel._sweep_idx = 0
        channel_panel._sweep_n = 0
        channel_panel._sweep_points = []
        channel_panel._sweep_dwell_list = []
        channel_panel._sweep_current_list = []
        channel_panel._curr_sweep_idx = 0
        channel_panel._curr_sweep_n = 0
        channel_panel._curr_sweep_points = []
        channel_panel._curr_sweep_dwell_list = []
        channel_panel._curr_sweep_voltage_list = []
        channel_panel._status = False
        channel_panel.channel_running = False
        channel_panel.output_on = False
        channel_panel.output_button.setChecked(False)
        channel_panel.output_button.setText("Output is OFF")
        channel_panel.output_button.setEnabled(True)
        channel_panel.output_button.setStyleSheet("background-color: #2ECC71; color: white;")
        channel_panel.sweep_start_btn.setEnabled(True)
        channel_panel.sweep_stop_btn.setEnabled(False)
        channel_panel.sweep_pause_btn.setEnabled(False)
        channel_panel.sweep_pause_btn.setText("Pause")
        channel_panel.curr_sweep_start_btn.setEnabled(True)
        channel_panel.curr_sweep_stop_btn.setEnabled(False)
        channel_panel.curr_sweep_pause_btn.setEnabled(False)
        channel_panel.curr_sweep_pause_btn.setText("Pause")

    def _mqtt_resume_bias_output(self, driver: PowerSupplyDriver, channel_panel, channel: int,
                                 reset_run_state: bool = False) -> None:
        if not str(getattr(channel_panel, "_api_token", "") or "").strip():
            message = "API token is missing. Please update the token in the Custom Power Supply Software first."
            channel_panel.status_label.setText(message)
            self._publish_mqtt_status("token_required", {"error": message, "tokenConfigured": False})
            return
        if not getattr(channel_panel, "_file_directory", None):
            message = "Please set file directory from the Custom Power Supply Software first before running the experiment."
            channel_panel.status_label.setText(message)
            self._publish_mqtt_status("directory_required", {"error": message, "directorySelected": False})
            return
        try:
            channel_panel._post_sync_status(raise_errors=True)
        except Exception as exc:
            channel_panel.status_label.setText(str(exc))
            self._publish_mqtt_error(exc, {"synced": False, "directorySelected": True})
            return
        if reset_run_state:
            self._clear_channel_run_state(channel_panel)
        if getattr(channel_panel, "_file_directory", None) and not getattr(channel_panel, "_csv_file", None):
            try:
                channel_panel.handle_set_filename()
            except Exception as exc:
                message = f"Filename prepare failed: {exc}"
                channel_panel.status_label.setText(message)
                self._publish_mqtt_status("filename_failed", {"error": message, "directorySelected": True})
                return
        channel_panel.bias_mode_finished = False
        channel_panel.voltage_sweep_finished = False
        channel_panel.current_sweep_finished = False
        if not getattr(channel_panel, "output_on", False) or not getattr(channel_panel, "_status", False):
            channel_panel.output_button.setChecked(True)
            channel_panel.toggle_output()
        driver.set_voltage(channel_panel.voltage_input.value(), channel)
        driver.set_current(channel_panel.current_input.value(), channel)
        driver.output_on(channel)
        self._prev_voltage[channel] = channel_panel.voltage_input.value()
        self._prev_current[channel] = channel_panel.current_input.value()
        channel_panel.status_label.setText("MQTT bias output running")
        self._publish_mqtt_status("running")

    def _mqtt_pause_bias_output(self, driver: PowerSupplyDriver, channel_panel, channel: int) -> None:
        try:
            driver.output_off(channel)
        except Exception:
            pass
        if getattr(channel_panel, "output_on", False) or getattr(channel_panel, "_status", False):
            channel_panel.output_button.setChecked(False)
            channel_panel.toggle_output()
        else:
            channel_panel.output_on = False
            channel_panel.channel_running = False
            channel_panel._status = False
            channel_panel.output_button.setChecked(False)
            channel_panel.output_button.setText("Output is OFF")
            channel_panel.output_button.setStyleSheet("background-color: #2ECC71; color: white;")
        channel_panel.status_label.setText("MQTT bias output paused")
        self._publish_mqtt_status("paused", {"sendEndStatus": False})

    def _validate_mqtt_run_ready(self, channel_panel, run_kind: str = "DCPS") -> bool:
        if not str(getattr(channel_panel, "_api_token", "") or "").strip():
            message = "API token is missing. Please update the token in the Custom Power Supply Software first."
            channel_panel.status_label.setText(message)
            self._publish_mqtt_status("token_required", {"error": message, "tokenConfigured": False})
            return False
        if not getattr(channel_panel, "_file_directory", None):
            message = "Please set file directory from the Custom Power Supply Software first before running the experiment."
            channel_panel.status_label.setText(message)
            self._publish_mqtt_status("directory_required", {"error": message, "directorySelected": False})
            return False
        try:
            channel_panel._post_sync_status(raise_errors=True)
        except Exception as exc:
            channel_panel.status_label.setText(str(exc))
            self._publish_mqtt_error(exc, {"synced": False, "directorySelected": True})
            return False
        if run_kind.upper() == "LSV":
            channel_panel.radio_lsv.setChecked(True)
        else:
            channel_panel.radio_dcps.setChecked(True)
        if getattr(channel_panel, "_file_directory", None) and not getattr(channel_panel, "_csv_file", None):
            try:
                channel_panel.handle_set_filename()
            except Exception as exc:
                message = f"Filename prepare failed: {exc}"
                channel_panel.status_label.setText(message)
                self._publish_mqtt_status("filename_failed", {"error": message, "directorySelected": True})
                return False
        return True

    def _mqtt_start_voltage_sweep(self, driver: PowerSupplyDriver, channel_panel, channel: int) -> None:
        if getattr(channel_panel, "voltage_sweeping", False):
            channel_panel.status_label.setText("MQTT voltage sweep already running")
            self._publish_mqtt_status("sweeping")
            return
        if getattr(channel_panel, "current_sweeping", False):
            message = "A current sweep is already running on this channel."
            channel_panel.status_label.setText(message)
            self._publish_mqtt_status("error", {"error": message})
            return
        if channel_panel.sweep_file_radio.isChecked() and not getattr(channel_panel, "list_mode_loaded", False):
            message = "Load a sweep file before starting a file-driven voltage sweep."
            channel_panel.status_label.setText(message)
            self._publish_mqtt_status("sweep_file_required", {"error": message, "sweepFileLoaded": False})
            return
        if not self._validate_mqtt_run_ready(channel_panel, "LSV"):
            return
        self._clear_channel_run_state(channel_panel)
        channel_panel.radio_lsv.setChecked(True)
        if not (channel_panel.sweep_file_radio.isChecked() and getattr(channel_panel, "list_mode_loaded", False)):
            channel_panel.sweep_ui_radio.setChecked(True)
        channel_panel.start_sweep()
        if not getattr(channel_panel, "voltage_sweeping", False):
            self._publish_mqtt_status("error", {"error": "Voltage sweep did not start."})
            return
        voltage = float(channel_panel._sweep_points[0]) if getattr(channel_panel, "_sweep_points", None) else channel_panel.sweep_start.value()
        current = float(channel_panel._sweep_current_list[0]) if getattr(channel_panel, "_sweep_current_list", None) else channel_panel.sweep_current.value()
        driver.set_voltage(voltage, channel)
        driver.set_current(current, channel)
        driver.output_on(channel)
        channel_panel._vs_needs_apply = False
        channel_panel.status_label.setText("MQTT voltage sweep running")
        self._publish_mqtt_status("sweeping")

    def _mqtt_start_current_sweep(self, driver: PowerSupplyDriver, channel_panel, channel: int) -> None:
        if getattr(channel_panel, "current_sweeping", False):
            channel_panel.status_label.setText("MQTT current sweep already running")
            self._publish_mqtt_status("sweeping")
            return
        if getattr(channel_panel, "voltage_sweeping", False):
            message = "A voltage sweep is already running on this channel."
            channel_panel.status_label.setText(message)
            self._publish_mqtt_status("error", {"error": message})
            return
        if channel_panel.current_sweep_file_radio.isChecked() and not getattr(channel_panel, "list_mode_loaded", False):
            message = "Load a sweep file before starting a file-driven current sweep."
            channel_panel.status_label.setText(message)
            self._publish_mqtt_status("sweep_file_required", {"error": message, "sweepFileLoaded": False})
            return
        if not self._validate_mqtt_run_ready(channel_panel, "LSV"):
            return
        self._clear_channel_run_state(channel_panel)
        channel_panel.radio_lsv.setChecked(True)
        if not (channel_panel.current_sweep_file_radio.isChecked() and getattr(channel_panel, "list_mode_loaded", False)):
            channel_panel.current_sweep_ui_radio.setChecked(True)
        channel_panel.start_current_sweep()
        if not getattr(channel_panel, "current_sweeping", False):
            self._publish_mqtt_status("error", {"error": "Current sweep did not start."})
            return
        current = float(channel_panel._curr_sweep_points[0]) if getattr(channel_panel, "_curr_sweep_points", None) else channel_panel.curr_sweep_start.value()
        voltage_limit = float(channel_panel._curr_sweep_voltage_list[0]) if getattr(channel_panel, "_curr_sweep_voltage_list", None) else channel_panel.curr_sweep_vlimit.value()
        driver.set_voltage(voltage_limit, channel)
        driver.set_current(current, channel)
        driver.output_on(channel)
        channel_panel._cs_needs_apply = False
        channel_panel.status_label.setText("MQTT current sweep running")
        self._publish_mqtt_status("sweeping")

    def _mqtt_pause_sweep(self, driver: PowerSupplyDriver, channel_panel, channel: int, command_type: str) -> None:
        if command_type == "pause_voltage_sweep" and getattr(channel_panel, "voltage_sweeping", False):
            channel_panel.toggle_voltage_sweep_pause()
        elif command_type == "pause_current_sweep" and getattr(channel_panel, "current_sweeping", False):
            channel_panel.toggle_current_sweep_pause()
        try:
            if getattr(channel_panel, "voltage_sweep_paused", False) or getattr(channel_panel, "current_sweep_paused", False):
                driver.output_off(channel)
        except Exception:
            pass
        channel_panel.status_label.setText("MQTT sweep paused")
        self._publish_mqtt_status("paused")

    def _mqtt_finish_dc(self, channel_panel, send_end_status: bool, prompt_end_status: bool = False) -> Dict[str, Any]:
        try:
            result = channel_panel._on_end_experiment(
                mqtt_send_end_status=None if prompt_end_status else send_end_status,
                mqtt_prompt_only=prompt_end_status,
            )
            if isinstance(result, dict):
                return result
            return {"success": True, "sendEndStatus": send_end_status}
        except Exception as exc:
            message = f"End experiment failed: {exc}"
            channel_panel.status_label.setText(message)
            return {"success": False, "error": message, "sendEndStatus": send_end_status}

    def _mqtt_stop_channel(self, driver: PowerSupplyDriver, channel_panel, channel: int,
                           state: str, send_end_status: bool = False, finish_dc: bool = False,
                           prompt_end_status: bool = False) -> None:
        was_running = bool(getattr(channel_panel, "channel_running", False) or getattr(channel_panel, "_status", False))
        if was_running and (getattr(channel_panel, "output_on", False) or getattr(channel_panel, "_status", False)):
            try:
                channel_panel.output_button.setChecked(False)
                channel_panel.toggle_output()
            except Exception:
                pass
        self._clear_channel_run_state(channel_panel)
        try:
            driver.output_off(channel)
        except Exception:
            pass
        finish_result = {"success": True, "sendEndStatus": send_end_status}
        if finish_dc or was_running:
            self._publish_mqtt_status("finish_prompted" if prompt_end_status else "finishing", {
                "sendEndStatus": send_end_status,
                "promptEndStatus": prompt_end_status,
            })
            finish_result = self._mqtt_finish_dc(channel_panel, send_end_status, prompt_end_status=prompt_end_status)
            pending_finish_command_id = getattr(self, "_pending_finish_command_id", None)
            if pending_finish_command_id:
                self._last_mqtt_command_id = pending_finish_command_id
                self._last_mqtt_command = getattr(self, "_pending_finish_command", "") or "stop_bias"
                self._pending_finish_command_id = None
                self._pending_finish_command = ""
            if not finish_result.get("success", True):
                error = finish_result.get("error") or "End experiment upload/status failed."
                channel_panel.status_label.setText(error)
                self._publish_mqtt_status("error", {"error": error, "finishResult": finish_result})
                return
        channel_panel.status_label.setText("MQTT output stopped")
        self._publish_mqtt_status(state, {
            "sendEndStatus": send_end_status,
            "directorySelected": bool(getattr(channel_panel, "_file_directory", None)),
            "finishResult": finish_result,
        })

    def _collect_channel_settings(self, channel_panel) -> Dict[str, Any]:
        mode = "bias"
        if hasattr(channel_panel, "mode_tabs"):
            mode = {0: "bias", 1: "voltage", 2: "current"}.get(channel_panel.mode_tabs.currentIndex(), "bias")
        return {
            "experiment": channel_panel.superid_edit.text().strip(),
            "apiEndpoint": channel_panel.api_edit.text().strip(),
            "flowRateA": channel_panel.flow_rate_spin_a.value(),
            "flowRateC": channel_panel.flow_rate_spin_c.value(),
            "loggingIntervalSeconds": channel_panel.logging_interval.value(),
            "sendToServer": channel_panel.send_checkbox.isChecked(),
            "runKind": "LSV" if channel_panel.radio_lsv.isChecked() else "DCPS",
            "mode": mode,
            "csvDirectorySelected": bool(getattr(channel_panel, "_file_directory", None)),
            "dcRunning": bool(getattr(channel_panel, "channel_running", False) or getattr(channel_panel, "_status", False)),
            "tokenConfigured": bool(str(getattr(channel_panel, "_api_token", "") or "").strip()),
            "syncedSuperId": getattr(channel_panel, "previous_synced_superid", ""),
            "voltageSweepFinished": bool(getattr(channel_panel, "voltage_sweep_finished", False)),
            "currentSweepFinished": bool(getattr(channel_panel, "current_sweep_finished", False)),
            "sweepFileLoaded": bool(getattr(channel_panel, "list_mode_loaded", False)),
            "loadedSweepFileName": str(getattr(channel_panel, "loaded_sweep_file_name", "") or ""),
            "sweepFileStepCount": len(getattr(channel_panel, "list_mode_steps", []) or []),
            "voltageSource": "file" if getattr(channel_panel, "sweep_file_radio", None) and channel_panel.sweep_file_radio.isChecked() else "ui",
            "currentSource": "file" if getattr(channel_panel, "current_sweep_file_radio", None) and channel_panel.current_sweep_file_radio.isChecked() else "ui",
            "voltage": channel_panel.voltage_input.value(),
            "currentLimit": channel_panel.current_input.value(),
            "startVoltage": channel_panel.sweep_start.value(),
            "stopVoltage": channel_panel.sweep_stop.value(),
            "voltageStepSize": channel_panel.sweep_step.value(),
            "voltageDwellTimeSeconds": channel_panel.sweep_dwell.value(),
            "voltageSweepCurrent": channel_panel.sweep_current.value(),
            "voltageSweepCount": channel_panel.sweep_count.value(),
            "startCurrent": channel_panel.curr_sweep_start.value(),
            "stopCurrent": channel_panel.curr_sweep_stop.value(),
            "currentStepSize": channel_panel.curr_sweep_step.value(),
            "currentDwellTimeSeconds": channel_panel.curr_sweep_dwell.value(),
            "voltageLimit": channel_panel.curr_sweep_vlimit.value(),
            "currentSweepCount": channel_panel.curr_sweep_count.value(),
            "averagingSamples": channel_panel.averaging_txt_box.value() if channel_panel.set_averaging.isChecked() else None,
        }

    def _publish_mqtt_status(self, state: Optional[str] = None, extra: Optional[Dict[str, Any]] = None) -> None:
        if not self.mqtt_bridge:
            return
        target = self._current_mqtt_target()
        active_channels = []
        settings_snapshot: Dict[str, Any] = dict(self._last_mqtt_settings)
        mode = self._last_mqtt_mode
        run_kind = "DCPS"
        device_connected = False
        if target:
            name, panel = target
            driver = self.drivers.get(name)
            device_connected = bool(driver and getattr(driver, "_connected", False))
            channel_index = panel.channel_tabs.currentIndex() if hasattr(panel, "channel_tabs") else 0
            try:
                channel_panel = panel.channel_panels[max(0, channel_index)]
                settings_snapshot = self._collect_channel_settings(channel_panel)
                mode = settings_snapshot.get("mode", mode)
                run_kind = settings_snapshot.get("runKind", run_kind)
            except Exception:
                pass
            active_channels = [f"ch{index + 1}" for index, _ in enumerate(getattr(panel, "channel_panels", []))]
        else:
            name = ""

        current_state = state or self._last_mqtt_state or "ready"
        self._last_mqtt_state = current_state
        blocking_states = {"token_required", "token_invalid", "sync_failed", "directory_required", "filename_failed", "error", "no_device", "no_driver"}
        if extra and extra.get("error"):
            self._last_mqtt_error = str(extra.get("error") or "")
        elif current_state not in blocking_states:
            self._last_mqtt_error = ""
        payload = {
            "rackCode": self.mqtt_bridge.rack_code,
            "deviceKey": self.mqtt_bridge.device_key,
            "driver": "custom-software-gui",
            "connected": device_connected,
            "deviceName": name,
            "state": current_state,
            "timestamp": utc_now(),
            "commandTopic": self.mqtt_bridge.command_topic,
            "readingTopic": self.mqtt_bridge.reading_topic,
            "lsvLiveTopic": self.mqtt_bridge.lsv_live_topic,
            "heartbeat": True,
            "lastCommand": self._last_mqtt_command,
            "lastCommandId": self._last_mqtt_command_id,
            "mode": mode,
            "runKind": run_kind,
            "activeChannels": active_channels if device_connected else [],
            "channelCount": len(active_channels) if device_connected else 0,
            "directorySelected": bool(settings_snapshot.get("csvDirectorySelected", False)),
            "tokenConfigured": bool(settings_snapshot.get("tokenConfigured", False)),
            "syncedSuperId": settings_snapshot.get("syncedSuperId", ""),
            "settingsSnapshot": settings_snapshot,
        }
        if self._last_mqtt_error and current_state in blocking_states:
            payload["error"] = self._last_mqtt_error
        if extra:
            payload.update(extra)
        self.mqtt_bridge.publish_json(self.mqtt_bridge.status_topic, payload, retain=True)

    def _publish_mqtt_reading(self, name: str, channel_panel, channel: int,
                              now_wall: float, voltage: float, current: float) -> None:
        if not self.mqtt_bridge:
            return
        reading_id = channel_panel.superid_edit.text().strip() or "P0000-E0000-M0000"
        is_lsv = channel_panel.radio_lsv.isChecked()
        elapsed_seconds = getattr(channel_panel, "_accumulated_time", None)
        try:
            elapsed_seconds = float(elapsed_seconds)
        except Exception:
            elapsed_seconds = 0.0
        payload = {
            "rackCode": self.mqtt_bridge.rack_code,
            "deviceKey": self.mqtt_bridge.device_key,
            "timestamp": datetime.fromtimestamp(now_wall, timezone.utc).isoformat().replace("+00:00", "Z"),
            "readingid": reading_id,
            "runKind": "LSV" if is_lsv else "DCPS",
            "run": getattr(channel_panel, "current_run", 1),
            "deviceName": name,
            "settingsSnapshot": self._collect_channel_settings(channel_panel),
            "readings": [
                {"channelKey": f"ch{channel}-time", "value": elapsed_seconds, "unit": "s", "quality": "good"},
                {"channelKey": f"ch{channel}-voltage", "value": voltage, "unit": "V", "quality": "good"},
                {"channelKey": f"ch{channel}-current", "value": current, "unit": "A", "quality": "good"},
            ],
        }
        topic = self.mqtt_bridge.lsv_live_topic if is_lsv and self.mqtt_bridge.lsv_live_topic else self.mqtt_bridge.reading_topic
        self.mqtt_bridge.publish_json(topic, payload, retain=False)

    # -------------------- Mode A helpers: one timer per channel --------------------

    def _attach_channel_timers(self, name: str, panel: PowerSupplyPanel):
        driver = self.drivers.get(name)
        if not driver:
            return

        for i, ch in enumerate(panel.channel_panels):
            ch._timer = QTimer(self)
            ch._timer.setTimerType(Qt.TimerType.PreciseTimer)
            ch._timer.setInterval(int(ch.logging_interval.value() * 1000))

            # GUI -> timer interval (live)
            ch.logging_interval.valueChanged.connect(
                lambda secs, t=ch._timer: t.setInterval(int(float(secs) * 1000))
            )

            def on_tick(i=i, ch=ch, name=name, panel=panel):
                now_wall = time.time()
                now_mono = time.monotonic()
                drv = self.drivers.get(name)              

                if not drv:
                    return

                chn = i + 1

                if not ch.enabled or not ch.channel_running:
                    driver.output_off(chn)   # ensure hardware OFF when channel is not running
                    return

                
                try:
                    self._tick_one_channel(name, panel, ch, drv, i, now_wall, now_mono)
                except Exception as e:
                    print(f"[Per-chan timer] {name} ch{i+1}: {e}")

            ch._timer.timeout.connect(on_tick)
            ch._timer.start()

    # -------------------- Mode B helpers: single fast timer --------------------

    def _attach_channel_schedules(self, panel: PowerSupplyPanel):
        now = time.monotonic()
        for ch in panel.channel_panels:
            ch.period_sec = float(ch.logging_interval.value())
            ch.next_due = now + ch.period_sec

            def on_interval_changed(secs, ch=ch):               
                ch.next_due = time.monotonic() + ch.period_sec
            ch.logging_interval.valueChanged.connect(on_interval_changed)

    def _complete_lsv_sweep(self, channel_panel, driver: PowerSupplyDriver,
                            channel: int, sweep_mode: str) -> None:
        try:
            driver.output_off(channel)
        except Exception:
            pass
        channel_panel.radio_lsv.setChecked(True)
        channel_panel.status_label.setText("MQTT LSV sweep complete")
        self._publish_mqtt_status("finish_prompted", {
            "promptEndStatus": True,
            "sweepComplete": True,
            "sweepMode": sweep_mode,
            "directorySelected": bool(getattr(channel_panel, "_file_directory", None)),
            "loadedSweepFileName": str(getattr(channel_panel, "loaded_sweep_file_name", "") or ""),
        })
        if sweep_mode == "current":
            finish_result = channel_panel.stop_current_sweep(mqtt_prompt_only=True)
        else:
            finish_result = channel_panel.stop_sweep(mqtt_prompt_only=True)
        if not isinstance(finish_result, dict):
            finish_result = {"success": True, "sendEndStatus": False}

        pending_finish_command_id = getattr(self, "_pending_finish_command_id", None)
        if pending_finish_command_id:
            self._last_mqtt_command_id = pending_finish_command_id
            self._last_mqtt_command = getattr(self, "_pending_finish_command", "") or "stop_bias"
            self._pending_finish_command_id = None
            self._pending_finish_command = ""

        if not finish_result.get("success", True):
            error = finish_result.get("error") or "LSV finish upload/status failed."
            channel_panel.status_label.setText(error)
            self._publish_mqtt_status("error", {
                "error": error,
                "sweepComplete": True,
                "finishResult": finish_result,
            })
            return

        channel_panel.status_label.setText("MQTT LSV sweep complete")
        self._publish_mqtt_status("stopped", {
            "sweepComplete": True,
            "sweepMode": sweep_mode,
            "sendEndStatus": finish_result.get("sendEndStatus", False),
            "finishResult": finish_result,
            "directorySelected": bool(getattr(channel_panel, "_file_directory", None)),
            "loadedSweepFileName": str(getattr(channel_panel, "loaded_sweep_file_name", "") or ""),
        })

    # -------------------- Shared per-channel tick logic --------------------

    def _tick_one_channel(self, name: str, panel: PowerSupplyPanel, channel_panel, driver: PowerSupplyDriver,
                          chan_index: int, now_wall: float, now_mono: float) -> None:
        """Runs one acquisition/control tick for a single channel."""
        # keep superid synced with UI
        channel_panel._superid = channel_panel.superid_edit.text().strip()

        # lazy init of per-channel state
        if not hasattr(channel_panel, "_vs_needs_apply"):
            channel_panel._vs_needs_apply = True
        if not hasattr(channel_panel, "_cs_needs_apply"):
            channel_panel._cs_needs_apply = True
        if not hasattr(channel_panel, "_last_curr_sweep_time"):
            channel_panel._last_curr_sweep_time = now_mono
        if not hasattr(channel_panel, "_sweep_pause_accumulated") or channel_panel._sweep_pause_accumulated is None:
            channel_panel._sweep_pause_accumulated = 0.0
        if not hasattr(channel_panel, "_curr_sweep_pause_accumulated") or channel_panel._curr_sweep_pause_accumulated is None:
            channel_panel._curr_sweep_pause_accumulated = 0.0

        chn = chan_index + 1
        # -------------------- FIXED BIAS MODE --------------------
        if channel_panel.output_on and not channel_panel.voltage_sweeping and not channel_panel.current_sweeping:
            if self._prev_voltage.get(chn) != channel_panel.voltage_input.value():
               
                driver.set_voltage(channel_panel.voltage_input.value(), chn)
               
               
                self._prev_voltage[chn] = channel_panel.voltage_input.value()
            if self._prev_current.get(chn) != channel_panel.current_input.value():
                
                driver.set_current(channel_panel.current_input.value(), chn)
                
                
                self._prev_current[chn] = channel_panel.current_input.value()
            driver.output_on(chn)

        # -------------------- VOLTAGE SWEEP MODE --------------------
        elif (not channel_panel.output_on and channel_panel.voltage_sweeping and not channel_panel.current_sweeping):
            if channel_panel.voltage_sweep_paused:
                driver.output_off(chn)
                return

            idx = channel_panel._sweep_idx if channel_panel._sweep_idx < len(channel_panel._sweep_points) else len(channel_panel._sweep_points) - 1

            if channel_panel.sweep_file_radio.isChecked():
                dwell_time  = float(channel_panel._sweep_dwell_list[idx])
                current_set = float(channel_panel._sweep_current_list[idx])
                voltage_set = float(channel_panel._sweep_points[idx])
            else:
                dwell_time  = float(channel_panel.sweep_dwell.value())
                current_set = float(channel_panel.sweep_current.value())
                voltage_set = float(channel_panel._sweep_points[idx])

            if channel_panel._vs_needs_apply:
                driver.set_voltage(voltage_set, chn)
                driver.set_current(current_set, chn)
                driver.output_on(chn)
                channel_panel._last_curr_sweep_time = now_mono
                channel_panel._sweep_pause_accumulated = 0.0
                channel_panel._vs_needs_apply = False
            else:
                driver.output_on(chn)

            elapsed = now_mono - channel_panel._last_curr_sweep_time - float(channel_panel._sweep_pause_accumulated)
            if elapsed >= dwell_time:
                channel_panel._vs_needs_apply = True
                if channel_panel._sweep_idx + 1 < len(channel_panel._sweep_points):
                    channel_panel._sweep_idx += 1
                else:
                    channel_panel._sweep_n += 1
                    if channel_panel._sweep_n >= channel_panel.sweep_count.value():
                        self._complete_lsv_sweep(channel_panel, driver, chn, "voltage")
                        return
                    else:
                        channel_panel._sweep_idx = 0
                channel_panel._last_curr_sweep_time = now_mono
                channel_panel._sweep_pause_accumulated = 0.0

        # -------------------- CURRENT SWEEP MODE --------------------
        elif (not channel_panel.output_on and not channel_panel.voltage_sweeping and channel_panel.current_sweeping):
            if channel_panel.current_sweep_paused:
                driver.output_off(chn)
                return

            idx = channel_panel._curr_sweep_idx if channel_panel._curr_sweep_idx < len(channel_panel._curr_sweep_points) else len(channel_panel._curr_sweep_points) - 1

            if channel_panel.current_sweep_file_radio.isChecked():
                dwell_time    = float(channel_panel._curr_sweep_dwell_list[idx])
                current_set   = float(channel_panel._curr_sweep_points[idx])
                voltage_limit = float(channel_panel._curr_sweep_voltage_list[idx])
            else:
                dwell_time    = float(channel_panel.curr_sweep_dwell.value())
                current_set   = float(channel_panel._curr_sweep_points[idx])
                voltage_limit = float(channel_panel.curr_sweep_vlimit.value())

            if channel_panel._cs_needs_apply:
                driver.set_current(current_set, chn)
                driver.set_voltage(voltage_limit, chn)
                driver.output_on(chn)
                channel_panel._last_curr_sweep_time = now_mono
                channel_panel._curr_sweep_pause_accumulated = 0.0
                channel_panel._cs_needs_apply = False
            else:
                driver.output_on(chn)

            elapsed = now_mono - channel_panel._last_curr_sweep_time - float(channel_panel._curr_sweep_pause_accumulated)
            if elapsed >= dwell_time:
                channel_panel._cs_needs_apply = True
                if channel_panel._curr_sweep_idx + 1 < len(channel_panel._curr_sweep_points):
                    channel_panel._curr_sweep_idx += 1
                else:
                    channel_panel._curr_sweep_n += 1
                    if channel_panel._curr_sweep_n >= channel_panel.curr_sweep_count.value():
                        self._complete_lsv_sweep(channel_panel, driver, chn, "current")
                        return
                    else:
                        channel_panel._curr_sweep_idx = 0
                channel_panel._last_curr_sweep_time = now_mono
                channel_panel._curr_sweep_pause_accumulated = 0.0

        # -------------------- OUTPUT OFF --------------------
        elif not channel_panel.output_on:
            driver.output_off(chn)
           
            channel_panel._vs_needs_apply = True
            channel_panel._cs_needs_apply = True

        # -------------------- LOGGING / MEASUREMENT --------------------
        if channel_panel._status:
            if channel_panel._superid is None:
                channel_panel._superid = channel_panel.superid_edit.text().strip()
            else:
                channel_panel.superid_edit.setText(channel_panel._superid)

            if channel_panel._csv_file is None:
                if channel_panel._file_directory:
                    directory, filename = channel_panel.start_new_csv_file(
                        superid=channel_panel._superid,
                        directory=channel_panel._file_directory
                    )
                    channel_panel._csv_directory = channel_panel._file_directory
                else:
                    QMessageBox.warning(
                        self,
                        "Directory Not Selected",
                        "No directory selected for CSV files. Logging will be disabled until a directory is chosen."
                    )
                    channel_panel.output_button.setChecked(False)
                    channel_panel.toggle_output()
                    channel_panel.stop_sweep()
                    channel_panel.stop_current_sweep()
                    return
            # schedule work in worker thread instead of blocking here
            self.request_measure.emit(name, chan_index, now_wall)

            # t0 = time.monotonic()
            # voltage = driver.measure_voltage(chn)
            # t1 = time.monotonic()
            # print(f"chan {chn} measure voltage time {t1 - t0} ")

            # t0 = time.monotonic()
            # current = driver.measure_current(chn)
            # t1 = time.monotonic()
            # print(f"chan {chn} measure current time {t1 - t0} ")
            # channel_panel.append_data(now_wall, voltage, current)
            
            # channel_panel.plot_data()
            
    # -------------------- Mode B master loop --------------------

    def acquire_all_data(self):
        """Master loop (Mode B only). Runs quickly and triggers channels when due."""
        if USE_PER_CHANNEL_TIMERS:
            return  # no-op in Mode A

        now_wall = time.time()
        now_mono = time.monotonic()

        for name, panel in self.power_supplies.items():
            driver = self.drivers.get(name)
            if not driver:
                continue

            for i, ch in enumerate(panel.channel_panels):
                if not getattr(ch, "enabled", False) or not getattr(ch, "channel_running", False):
                    driver.output_off()
                    continue

                # Ensure schedule exists
                if not hasattr(ch, "period_sec") or not hasattr(ch, "next_due"):
                    ch.period_sec = float(ch.logging_interval.value())
                    ch.next_due = now_mono + ch.period_sec

                # Due?
                if now_mono >= ch.next_due:
                    try:
                        self._tick_one_channel(name, panel, ch, driver, i, now_wall, now_mono)
                    except Exception as e:
                        print(f"[Master timer] {name} ch{i+1}: {e}")

                    # Advance schedule; catch up if late
                    ch.next_due += ch.period_sec
                    while ch.next_due < now_mono:
                        ch.next_due += ch.period_sec

    def _on_measurement_ready(self, name: str, chan_index: int,
                              now_wall: float, voltage: float, current: float):
        """Called in GUI thread when worker has a measurement."""
        panel = self.power_supplies.get(name)
        if not panel:
            return

        try:
            ch_panel = panel.channel_panels[chan_index]
        except IndexError:
            return

        # If user stopped the channel before result arrived, ignore it
        if not getattr(ch_panel, "_status", False):
            return

        ch_panel.append_data(now_wall, voltage, current)
        ch_panel.plot_data()
        self._publish_mqtt_reading(name, ch_panel, chan_index + 1, now_wall, voltage, current)

    def _on_measurement_error(self, name: str, chan_index: int, message: str):
        print(f"[MeasureWorker] Error for {name} ch{chan_index+1}: {message}")
        # Optionally, update status_label of that channel
        panel = self.power_supplies.get(name)
        if not panel:
            return
        try:
            ch_panel = panel.channel_panels[chan_index]
        except IndexError:
            return
        ch_panel.status_label.setText(f"Measure error: {message}")


    def logout(self):
        reply = QMessageBox.question(
            self, "Confirm Logout",
            "Are you sure you want to logout?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            # We use an exit code to signal logout vs. close in main.py if needed,
            # or just rely on the main loop. 
            # Standard application exit code for "restart/logout" could be 93 or something custom.
            QApplication.exit(93)

    def closeEvent(self, event):
        if self.mqtt_heartbeat_timer:
            self.mqtt_heartbeat_timer.stop()
        if self.mqtt_bridge:
            self._publish_mqtt_status("offline", {"connected": False})
            self.mqtt_bridge.stop()
        # Stop worker thread cleanly
        if hasattr(self, "worker_thread") and self.worker_thread.isRunning():
            self.worker_thread.quit()
            self.worker_thread.wait(2000)
        super().closeEvent(event)

