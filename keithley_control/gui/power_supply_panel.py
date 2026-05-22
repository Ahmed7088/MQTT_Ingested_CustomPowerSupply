"""Power supply control panel implementation."""
### code with tabs for each channel unsettled

from dataclasses import dataclass



@dataclass
class ListModeStep:
    index: int
    voltage: float
    current_limit: float
    dwell_time: float

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QDoubleSpinBox, QCheckBox, QFrame, QTabWidget,
    QPushButton, QTableWidget, QTableWidgetItem, QGroupBox,
    QGridLayout, QSpinBox, QStackedWidget, QSizePolicy, QFileDialog,QMessageBox, QRadioButton, QButtonGroup,QLineEdit,QInputDialog,QSplitter,QDialog,QDialogButtonBox,QHeaderView,QScrollArea
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import QCompleter
from PyQt6.QtCore import QStringListModel, Qt
from PyQt6.QtGui import QFont, QIcon, QIntValidator
import pyqtgraph as pg
import csv
import datetime
import os
import time
from urllib.parse import urlparse
import http.client, json
import requests
import xml.etree.ElementTree as ET
from pathlib import Path
import base64
from collections import deque
from cryptography.fernet import Fernet
from pathlib import Path
import os
import logging
try:
    import paho.mqtt.publish as mqtt_publish
except Exception:
    mqtt_publish = None


APP_DIR = Path.home() / ".ims_pspanel"
KEY_FILE = APP_DIR / "key.bin"
TOKEN_FILE = APP_DIR / "token.enc"
ENDPOINT_FILE = APP_DIR / "endpoint.enc"
MQTT_CONFIG_FILE = APP_DIR / "mqtt_config.enc"


# Create logs directory if it doesn't exist
log_dir = Path.home() / ".ims_pspanel" / "logs"
log_dir.mkdir(parents=True, exist_ok=True)

# Set up logging
log_filename = log_dir / f"application_log_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.log"


# Configure logging
logging.basicConfig(
    filename=log_filename,
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# This is used for logging specific events
def log_event(message: str):
    logging.info(message)

# This is used for logging any errors
def log_error(message: str):
    logging.error(message)

# This is used for debugging and detailed logs
def log_debug(message: str):
    logging.debug(message)



class ChannelPanel(QFrame):
    """Individual channel control panel with Bias and Sweep modes."""
    #directoryChanged = pyqtSignal(int, str)  # channel_num, directory
    #sweepStopped = pyqtSignal(int)  # channel_num  # <-- Add this new signal

    def __init__(self, channel_num: int, parent=None):
        super().__init__(parent)
        self.channel_num = channel_num
        self.setFrameStyle(QFrame.Shape.Box | QFrame.Shadow.Raised)
        self.enabled = True
        self.channel_running = False
        self.data = []  # (timestamp, channel, voltage, current)

        self.sweep_timer = QTimer(self)
        #self.sweep_timer.timeout.connect(self._sweep_step)
        self.curr_sweep_timer = QTimer(self)
        #self.curr_sweep_timer.timeout.connect(self._current_sweep_step)
        self._last_curr_sweep_time = 0.0
        self._status = False
        self._file_directory = None
        self.voltage_sweep_paused = False
        self._sweep_pause_time = 0.0
        self._sweep_pause_accumulated = 0

        # placeholders for the lookup
        self.project_id = None
        self.test_id    = None
        self._api_token = ""    # session-only; never logged or persisted
        self.api_key = None
        self.send_superid = None
        self.current_experiment = None
        self.bias_mode_finished = False
        self.voltage_sweep_finished = False
        self.current_sweep_finished = False
        self._obj = 'o000'
        self.avg_data = []
        self.value_count = 0

                # __init__
        self.avg_data = [0.0] * 8  # [Time, Voltage, Current, flow A, flow C, dV/dt, d2V/dt2, dV/di]
        self.value_count = 0
        self._first_index_in_window = None

        

        # Load encrypted token + endpoint before UI so we can populate fields
        saved_token = self._load_token_secure()
        if saved_token:
            self._api_token = saved_token
            

        self._saved_endpoint = self._load_endpoint_secure()
        self._saved_mqtt_config = self._load_mqtt_config_secure() or {}

        self._start = True
        
        self._loaded = False
        self.loaded_sweep_file_path = None
        self.loaded_sweep_file_name = ""
        
        self._keep_timer_for_next_run = False  # default: reset timer on next start

        self.current_run = 1  # run counter for this channel

        STATUS_MSG = {
                400: "❌ Invalid file type. Please upload a valid CSV file.",
                401: "❌ Invalid token. Please update the token.",
                404: "❌ Invalid SuperID or no experiment found.",
                407: "⚠️ File already exists against this SuperID.",
                408: "❌ LSV status is TRUE, can't accept more data.",
            }
        
        self._init_ui()

        self._set_graphs()

    def _init_ui(self):

        # 1) Root horizontal split
        root_layout = QVBoxLayout()
        self.setLayout(root_layout)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        root_layout.addWidget(splitter)

        # 2) LEFT side: all the controls in a vertical box (inside scroll area)
        left_layout = QVBoxLayout()

        
        # Experiment Selection and Sync
        hb = QHBoxLayout()
        
        # Load Values button
        self.load_btn = QPushButton("Load SuperIDs")
        self.load_btn.setToolTip("Fetch and load SuperIDs/experiments from the server.")
        self.load_btn.clicked.connect(self._load_values)
        
        #self.load_btn.setProperty("loadExpButton", True)
        
        # Experiment dropdown
        self.fields = QComboBox()
        self.fields.setEditable(True)  # allow typing
        self.fields.currentIndexChanged.connect(self._sync_experiment)
        
        
        # Completer that matches anywhere in the text
        self._experiments_model = QStringListModel([], self)
        self._experiments_completer = QCompleter(self._experiments_model, self.fields)
        self._experiments_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._experiments_completer.setFilterMode(Qt.MatchFlag.MatchContains)

        # Get the popup and set item height
        popup = self._experiments_completer.popup()
        popup.setStyleSheet("QListView::item { height: 32px; }")  # Adjust height as needed

        self.fields.setCompleter(self._experiments_completer)

        self.fields.lineEdit().setPlaceholderText("Type to search SuperID…")
        self.fields.lineEdit().returnPressed.connect(self._on_fields_return_pressed)

        # Status label
        self.sync_status = QLabel("Not synced with any ID")
        
        hb.addWidget(self.load_btn)
        hb.addWidget(QLabel("Experiment:"))
        hb.addWidget(self.fields, 1)  # Allow combobox to expand
        #hb.addWidget(self.sync_btn)
        hb.addWidget(self.sync_status)
        left_layout.addLayout(hb)

        # — Super ID row —
        superid_layout = QHBoxLayout()
        superid_layout.addWidget(QLabel("Super ID (base file name):"))
        self.superid_edit = QLineEdit("O000-P0000-E0000-M0000")
        self.superid_edit.setPlaceholderText("e.g. O003-P0020-E0049-M0002")
        self.superid_edit.setMinimumWidth(200)
        superid_layout.addWidget(self.superid_edit, 1)   
        self.set_filename_btn = QPushButton("Set FileName")
        self.set_filename_btn.clicked.connect(self.handle_set_filename)
        superid_layout.addWidget(self.set_filename_btn)     
        left_layout.addLayout(superid_layout)
        

        # whenever the user finishes editing the Super-ID QLineEdit:
        self.superid_edit.editingFinished.connect(self._on_superid_changed)

        # — Directory selection —
        directory_layout = QHBoxLayout()
        directory_layout.addWidget(QLabel("CSV Directory:"))
        self.directory_display = QLabel("<Not selected>")
        self.directory_display.setObjectName("LOutput")
        self.directory_display.setStyleSheet("font-style: italic; color: #999;")
        directory_layout.addWidget(self.directory_display, 1)
        self.set_directory_btn = QPushButton("Set Directory")
        self.set_directory_btn.clicked.connect(self.handle_set_directory)
        directory_layout.addWidget(self.set_directory_btn)
        left_layout.addLayout(directory_layout)

        # — Experiment time —
        time_layout = QHBoxLayout()
        time_layout.addWidget(QLabel("Experiment Time:"))

        self.time_display = QLabel("00:00:00")
        self.time_display.setObjectName("LOutput")
        self.time_display.setStyleSheet("font-family: monospace; font-weight: bold;")
        time_layout.addWidget(self.time_display, alignment=Qt.AlignmentFlag.AlignLeft)

        # Flow rate label + spinbox
        time_layout.addWidget(QLabel("Flow Rate (A): "))

        self.flow_rate_spin_a = QDoubleSpinBox()
        self.flow_rate_spin_a.setRange(10, 500)
        self.flow_rate_spin_a.setSingleStep(1)
        self.flow_rate_spin_a.setDecimals(0)
        time_layout.addWidget(self.flow_rate_spin_a)

        time_layout.addWidget(QLabel("Flow Rate (C): "))
        self.flow_rate_spin_c = QDoubleSpinBox()
        self.flow_rate_spin_c.setRange(10, 500)
        self.flow_rate_spin_c.setSingleStep(1)
        self.flow_rate_spin_c.setDecimals(0)

        
        time_layout.addWidget(self.flow_rate_spin_c)

        left_layout.addLayout(time_layout)

        # variable that holds the current flow rate value
        self.flow_rateA = self.flow_rate_spin_a.value()
        self.flow_rateC = self.flow_rate_spin_c.value()

        # connect signal so the variable updates when user changes the spinbox
        self.flow_rate_spin_a.valueChanged.connect(self.on_flow_rate_changedA)
        self.flow_rate_spin_c.valueChanged.connect(self.on_flow_rate_changedC)
        
                
                # — API & Status ---
        api_layout = QHBoxLayout()
        api_layout.addWidget(QLabel("API Endpoint:"))

        default_endpoint = self._saved_endpoint or "https://sorafuel.inovat8.com"
        self.api_edit = QLineEdit(default_endpoint)
        self.api_edit.setPlaceholderText("https://example.com")
        # Auto-save on focus-out / Enter
        self.api_edit.editingFinished.connect(self._persist_endpoint)

        self.token_btn = QPushButton("🔑 Update Token")
        self.token_btn.setToolTip("Update the API token (hidden).")
        self.token_btn.clicked.connect(self._open_token_dialog)

        api_layout.addWidget(self.api_edit, 1)
        api_layout.addWidget(self.token_btn)
        left_layout.addLayout(api_layout)

        # --- Status Layout ---
        status_layout = QHBoxLayout()
        status_layout.addWidget(QLabel("Status:"))
        self.status_label = QLabel("Idle")
        self.status_label.setObjectName("LOutput")
        status_layout.addWidget(self.status_label)
        left_layout.addLayout(status_layout)


        # --- Server Group (Send + Experiment Type) ---
        server_grp = QVBoxLayout()

        transport_layout = QHBoxLayout()
        transport_layout.addWidget(QLabel("Transport:"))
        self.transport_combo = QComboBox()
        self.transport_combo.addItems(["API (HTTP)", "MQTT"])
        self.transport_combo.currentIndexChanged.connect(self._on_transport_changed)
        self.transport_combo.setToolTip("Choose where to send data: HTTP API or MQTT broker.")
        transport_layout.addWidget(self.transport_combo)
        transport_layout.addStretch(1)
        server_grp.addLayout(transport_layout)

        send_layout = QHBoxLayout()
        self.send_checkbox = QCheckBox("Send to Server")
        self.send_checkbox.setToolTip("Enable/disable sending data to the selected transport (API/MQTT).")
        self.send_checkbox.setChecked(True)
        self.set_averaging = QCheckBox("Set Averaging")
        self.averaging_label = QLabel("Averaging Interval:")
        self.averaging_txt_box = QDoubleSpinBox()
        self.averaging_txt_box.setRange(1, 60)
        self.averaging_txt_box.setValue(3)

        # Initially disable averaging controls
        self.set_averaging.setHidden(True)
        self.averaging_label.setHidden(True)
        self.averaging_txt_box.setHidden(True)

        # Connect the send checkbox to enable/disable averaging controls
        self.send_checkbox.toggled.connect(self._on_send_toggled)
        # Connect the averaging checkbox to enable/disable text box
        self.set_averaging.toggled.connect(self._on_averaging_toggled)

        send_layout.addWidget(self.send_checkbox)
        send_layout.addWidget(self.set_averaging)
        send_layout.addWidget(self.averaging_label)  # Add the label to layout
        send_layout.addWidget(self.averaging_txt_box)

        # --- Endpoint radios (DCPS / LSV) ---
        radio_layout = QHBoxLayout()

        self.radio_dcps = QRadioButton("DCPS")
        self.radio_lsv  = QRadioButton("LSV")
        self.radio_dcps.setToolTip("Send DCPS payload format.")
        self.radio_lsv.setToolTip("Send LSV payload format.")

        # start disabled; will enable when checkbox is checked
        self.radio_dcps.setEnabled(True)
        self.radio_lsv.setEnabled(True)

        # default selection
        self.radio_dcps.setChecked(True)
        server_grp.addLayout(send_layout)

        radio_layout.addWidget(self.radio_dcps)
        radio_layout.addWidget(self.radio_lsv)
        server_grp.addLayout(radio_layout)
        mqtt_layout = QHBoxLayout()
        mqtt_layout.addWidget(QLabel("MQTT Host:"))
        self.mqtt_host_edit = QLineEdit("localhost")
        self.mqtt_host_edit.setPlaceholderText("broker host or IP")
        self.mqtt_host_edit.setToolTip("MQTT broker hostname or IP address.")
        mqtt_layout.addWidget(self.mqtt_host_edit)

        mqtt_layout.addWidget(QLabel("Port:"))
        self.mqtt_port_spin = QSpinBox()
        self.mqtt_port_spin.setRange(1, 65535)
        self.mqtt_port_spin.setValue(1883)
        self.mqtt_port_spin.setToolTip("MQTT broker port (default 1883).")
        mqtt_layout.addWidget(self.mqtt_port_spin)

        mqtt_layout.addWidget(QLabel("Topic:"))
        self.mqtt_topic_edit = QLineEdit("helix/rack-02")
        self.mqtt_topic_edit.setPlaceholderText("base topic, e.g. helix/rack-02")
        self.mqtt_topic_edit.setToolTip(
            "Base MQTT topic.\n"
            "This app publishes to:\n"
            "  <base>/ch<channel>-voltage\n"
            "  <base>/ch<channel>-current"
        )
        mqtt_layout.addWidget(self.mqtt_topic_edit, 1)
        server_grp.addLayout(mqtt_layout)

        mqtt_auth_layout = QHBoxLayout()
        mqtt_auth_layout.addWidget(QLabel("MQTT User:"))
        self.mqtt_user_edit = QLineEdit()
        self.mqtt_user_edit.setPlaceholderText("optional")
        self.mqtt_user_edit.setToolTip("MQTT username (optional). Leave blank for anonymous.")
        mqtt_auth_layout.addWidget(self.mqtt_user_edit)

        mqtt_auth_layout.addWidget(QLabel("MQTT Password:"))
        self.mqtt_password_edit = QLineEdit()
        self.mqtt_password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.mqtt_password_edit.setPlaceholderText("optional")
        self.mqtt_password_edit.setToolTip("MQTT password (optional). Used only if username is set.")
        mqtt_auth_layout.addWidget(self.mqtt_password_edit)
        server_grp.addLayout(mqtt_auth_layout)

        # Restore persisted MQTT settings (encrypted on disk)
        try:
            cfg = getattr(self, "_saved_mqtt_config", {}) or {}
            if cfg.get("host"):
                self.mqtt_host_edit.setText(str(cfg.get("host")))
            if cfg.get("port"):
                self.mqtt_port_spin.setValue(int(cfg.get("port")))
            if cfg.get("base_topic"):
                self.mqtt_topic_edit.setText(str(cfg.get("base_topic")))
            if cfg.get("username") is not None:
                self.mqtt_user_edit.setText(str(cfg.get("username") or ""))
            if cfg.get("password") is not None:
                self.mqtt_password_edit.setText(str(cfg.get("password") or ""))
        except Exception:
            pass

        # Auto-save MQTT settings
        # Debounce so we don't write encrypted file on every keystroke
        self._mqtt_save_timer = QTimer(self)
        self._mqtt_save_timer.setSingleShot(True)
        self._mqtt_save_timer.timeout.connect(self._persist_mqtt_config)

        def _schedule_mqtt_save(*_args):
            self._mqtt_save_timer.start(400)

        # Save on focus-out AND while typing/changing
        self.mqtt_host_edit.editingFinished.connect(self._persist_mqtt_config)
        self.mqtt_topic_edit.editingFinished.connect(self._persist_mqtt_config)
        self.mqtt_user_edit.editingFinished.connect(self._persist_mqtt_config)
        self.mqtt_password_edit.editingFinished.connect(self._persist_mqtt_config)
        self.mqtt_port_spin.valueChanged.connect(_schedule_mqtt_save)
        self.mqtt_host_edit.textChanged.connect(_schedule_mqtt_save)
        self.mqtt_topic_edit.textChanged.connect(_schedule_mqtt_save)
        self.mqtt_user_edit.textChanged.connect(_schedule_mqtt_save)
        self.mqtt_password_edit.textChanged.connect(_schedule_mqtt_save)

        self._on_transport_changed()

        left_layout.addLayout(server_grp) 

        # --- Channel header ---
        header = QLabel(f"Channel {self.channel_num}")
        header.setStyleSheet(
            "font-weight: bold; background-color: navy; color: white; padding: 5px;"
        )
        left_layout.addWidget(header)

        # --- Signal for sending data ---
        #self.send_checkbox.stateChanged.connect(self.send_data)


        # Tabs for Bias and Sweep mode
        self.mode_tabs = QTabWidget()
        
        # --- Bias Mode Tab ---
        bias_widget = QWidget()
        bias_layout = QGridLayout(bias_widget)
        bias_layout.addWidget(QLabel("Voltage (V):"), 0, 0)
        self.voltage_input = QDoubleSpinBox()
        self.voltage_input.setRange(0, 100)
        self.voltage_input.setSingleStep(0.1)
        self.voltage_input.setDecimals(1)
        bias_layout.addWidget(self.voltage_input, 0, 1)
        bias_layout.addWidget(QLabel("Current Limit (A):"), 1, 0)
        self.current_input = QDoubleSpinBox()
        self.current_input.setRange(0, 110)
        self.current_input.setSingleStep(0.1)
        self.current_input.setDecimals(3)
        bias_layout.addWidget(self.current_input, 1, 1)
        self.output_button = QPushButton("Output is OFF")
        self.output_button.setCheckable(True)
        self.output_button.setToolTip("Toggle channel output ON/OFF.")
         # green when on
        self.output_button.setStyleSheet("background-color: #2ECC71; color: white;")
        self.output_button.clicked.connect(self.toggle_output)
        bias_layout.addWidget(self.output_button, 2, 0)

        self.end_experiment_button = QPushButton("Stop / End Bias Mode")
        self.end_experiment_button.setToolTip("Stop the current run and finalize the bias mode.")
        self.end_experiment_button.clicked.connect(self._on_end_experiment)
        bias_layout.addWidget(self.end_experiment_button, 2, 1)

        self.output_on = False
        bias_widget.setLayout(bias_layout)
        self.mode_tabs.addTab(bias_widget, "Bias Mode")
        
        # --- Sweep Mode Tab ---
        sweep_widget = QWidget()
        sweep_layout = QGridLayout(sweep_widget)
        # Sweep source radio buttons
        self.sweep_source_group = QButtonGroup(sweep_widget)
        self.sweep_ui_radio = QRadioButton("Use UI Parameters")
        self.sweep_file_radio = QRadioButton("Use Loaded File")
        self.sweep_ui_radio.setChecked(True)
        self.sweep_source_group.addButton(self.sweep_ui_radio, 0)
        self.sweep_source_group.addButton(self.sweep_file_radio, 1)
        sweep_layout.addWidget(self.sweep_ui_radio, 0, 0, 1, 2)
        sweep_layout.addWidget(self.sweep_file_radio, 0, 2, 1, 2)
        # Sweep parameters
        sweep_layout.addWidget(QLabel("Start Voltage (V):"), 1, 0)
        self.sweep_start = QDoubleSpinBox()
        self.sweep_start.setRange(0, 60)
        self.sweep_start.setSingleStep(0.1)
        self.sweep_start.setDecimals(3)
        sweep_layout.addWidget(self.sweep_start, 1, 1)
        sweep_layout.addWidget(QLabel("Stop Voltage (V):"), 1, 2)
        self.sweep_stop = QDoubleSpinBox()
        self.sweep_stop.setRange(0, 60)
        self.sweep_stop.setSingleStep(0.1)
        self.sweep_stop.setDecimals(3)
        sweep_layout.addWidget(self.sweep_stop, 1, 3)
        sweep_layout.addWidget(QLabel("Step Size (V):"), 2, 0)
        self.sweep_step = QDoubleSpinBox()
        self.sweep_step.setRange(0, 60)
        self.sweep_step.setSingleStep(0.1)
        self.sweep_step.setDecimals(3)
        sweep_layout.addWidget(self.sweep_step, 2, 1)
        sweep_layout.addWidget(QLabel("Dwell Time (s):"), 2, 2)
        self.sweep_dwell = QSpinBox()
        self.sweep_dwell.setRange(1, 1000)
        self.sweep_dwell.setValue(1)
        sweep_layout.addWidget(self.sweep_dwell, 2, 3)
        sweep_layout.addWidget(QLabel("Current (A):"), 3, 0)
        self.sweep_current = QDoubleSpinBox()
        self.sweep_current.setRange(0, 10)
        self.sweep_current.setSingleStep(0.1)
        self.sweep_current.setDecimals(3)
        sweep_layout.addWidget(self.sweep_current, 3, 1)
        sweep_layout.addWidget(QLabel("Number of Sweeps:"), 3, 2)
        self.sweep_count = QSpinBox()
        self.sweep_count.setRange(1, 1000)
        self.sweep_count.setValue(1)
        sweep_layout.addWidget(self.sweep_count, 3, 3)
        # Start Sweep Button
        self.sweep_start_btn = QPushButton("Start Sweep")
        self.sweep_start_btn.clicked.connect(self.start_sweep)
        sweep_layout.addWidget(self.sweep_start_btn, 4, 0, 1, 1)

        # Pause Sweep Button
        self.sweep_pause_btn = QPushButton("Pause Sweep")
        self.sweep_pause_btn.clicked.connect(self.toggle_voltage_sweep_pause)
        self.sweep_pause_btn.setEnabled(False)  # Initially disabled
        sweep_layout.addWidget(self.sweep_pause_btn, 4, 1, 1, 1)
        self.voltage_sweep_paused = False
        # Stop Sweep Button
        self.sweep_stop_btn = QPushButton("Stop Sweep")
        self.sweep_stop_btn.clicked.connect(self.stop_sweep)
        self.sweep_stop_btn.setEnabled(False)
        sweep_layout.addWidget(self.sweep_stop_btn, 4, 2, 1, 2)

        #sweep_layout.addWidget(self.sweep_stop_btn, 4, 2, 1, 2)
        sweep_widget.setLayout(sweep_layout)
        self.mode_tabs.addTab(sweep_widget, "Voltage Sweep")
        self.voltage_sweeping = False
        
        # --- Current Sweep Mode Tab ---
        current_widget = QWidget()
        current_layout = QGridLayout(current_widget)
        # Current sweep source radio buttons
        self.current_sweep_source_group = QButtonGroup(current_widget)
        self.current_sweep_ui_radio = QRadioButton("Use UI Parameters")
        self.current_sweep_file_radio = QRadioButton("Use Loaded File")
        self.current_sweep_ui_radio.setChecked(True)
        self.current_sweep_source_group.addButton(self.current_sweep_ui_radio, 0)
        self.current_sweep_source_group.addButton(self.current_sweep_file_radio, 1)
        current_layout.addWidget(self.current_sweep_ui_radio, 0, 0, 1, 2)
        current_layout.addWidget(self.current_sweep_file_radio, 0, 2, 1, 2)

        # After creating all 6 inputs and the two radios...
        self.sweep_ui_radio.toggled.connect(self._update_voltage_sweep_inputs)
        self.sweep_file_radio.toggled.connect(self._update_voltage_sweep_inputs)

        # After creating all 6 inputs and the two radios...
        self.current_sweep_ui_radio.toggled.connect(self._update_current_sweep_inputs)
        self.current_sweep_file_radio.toggled.connect(self._update_current_sweep_inputs)

        # Start Current
        current_layout.addWidget(QLabel("Start Current (A):"), 1, 0)
        self.curr_sweep_start = QDoubleSpinBox()
        self.curr_sweep_start.setRange(0, 10)
        self.curr_sweep_start.setSingleStep(0.1)
        self.curr_sweep_start.setDecimals(3)
        current_layout.addWidget(self.curr_sweep_start, 1, 1)
        # Stop Current
        current_layout.addWidget(QLabel("Stop Current (A):"), 1, 2)
        self.curr_sweep_stop = QDoubleSpinBox()
        self.curr_sweep_stop.setRange(0, 10)
        self.curr_sweep_stop.setSingleStep(0.1)
        self.curr_sweep_stop.setDecimals(3)        
        current_layout.addWidget(self.curr_sweep_stop, 1, 3)
        # Step Size
        current_layout.addWidget(QLabel("Step Size (A):"), 2, 0)
        self.curr_sweep_step = QDoubleSpinBox()
        self.curr_sweep_step.setRange(0.000, 10)
        self.curr_sweep_step.setSingleStep(0.1)
        self.curr_sweep_step.setDecimals(3)
        current_layout.addWidget(self.curr_sweep_step, 2, 1)
        # Dwell Time
        current_layout.addWidget(QLabel("Dwell Time (s):"), 2, 2)
        self.curr_sweep_dwell = QSpinBox()
        self.curr_sweep_dwell.setRange(1, 1000)
        self.curr_sweep_dwell.setValue(1)
        current_layout.addWidget(self.curr_sweep_dwell, 2, 3)
        # Voltage Limit
        current_layout.addWidget(QLabel("Voltage Limit (V):"), 3, 0)
        self.curr_sweep_vlimit = QDoubleSpinBox()
        self.curr_sweep_vlimit.setRange(0, 60)
        self.curr_sweep_vlimit.setDecimals(3)
        self.curr_sweep_vlimit.setSingleStep(0.1)
        self.curr_sweep_vlimit.setValue(3.0)
        current_layout.addWidget(self.curr_sweep_vlimit, 3, 1)
        # Number of Sweeps
        current_layout.addWidget(QLabel("Number of Sweeps:"), 3, 2)
        self.curr_sweep_count = QSpinBox()
        self.curr_sweep_count.setRange(1, 1000)
        self.curr_sweep_count.setValue(1)
        current_layout.addWidget(self.curr_sweep_count, 3, 3)
        self.curr_sweep_start_btn = QPushButton("Start Current Sweep")
        self.curr_sweep_start_btn.clicked.connect(self.start_current_sweep)
        current_layout.addWidget(self.curr_sweep_start_btn, 4, 0, 1, 1)
        
        # Pause Sweep Button
        self.curr_sweep_pause_btn = QPushButton("Pause Current Sweep")
        self.curr_sweep_pause_btn.clicked.connect(self.toggle_current_sweep_pause)
        self.curr_sweep_pause_btn.setEnabled(False)  # Initially disabled
        current_layout.addWidget(self.curr_sweep_pause_btn, 4, 1, 1, 1)

        self.curr_sweep_stop_btn = QPushButton("Stop Current Sweep")
        self.curr_sweep_stop_btn.clicked.connect(self.stop_current_sweep)
        self.curr_sweep_stop_btn.setEnabled(False)
        current_layout.addWidget(self.curr_sweep_stop_btn, 4, 2, 1, 2)
        current_widget.setLayout(current_layout)
        self.mode_tabs.addTab(current_widget, "Current Sweep")
        self.current_sweeping = False
        
        left_layout.addWidget(self.mode_tabs)

        # Set initial state based on the default-checked radio
        self._update_current_sweep_inputs()
        self._update_voltage_sweep_inputs()



        # — Buttons row —
        btn_layout = QHBoxLayout()
        self.clear_btn      = QPushButton("Create New CSV/Clear Existing Data")
        self.clear_btn.setToolTip("Create a new CSV file for this run and clear current in-memory/table data.")
        self.clear_btn.clicked.connect(self.reset_experiment)
        self.resume_btn     = QPushButton("Resume Experiment/LSV Runs")
        self.resume_btn.setToolTip("Resume from an existing CSV and start a new run counter.")
        self.resume_btn.clicked.connect(self.resume_experiment)
        self.load_sweep_btn = QPushButton("Load Sweep File")
        self.load_sweep_btn.setToolTip("Load a CSV sweep file for voltage/current sweep modes.")
        self.load_sweep_btn.clicked.connect(self.load_list_mode_file)
        for btn in (self.clear_btn, self.resume_btn, self.load_sweep_btn):
            btn_layout.addWidget(btn)
        left_layout.addLayout(btn_layout)

        # — Logging interval —
        log_layout = QHBoxLayout()
        log_layout.addWidget(QLabel("Logging Interval (s):"))
        self.logging_interval = QDoubleSpinBox()
        self.logging_interval.setRange(1, 3600)
        self.logging_interval.setValue(2)
        self.logging_interval.setToolTip("Logging interval in seconds (controls sampling/recording frequency).")
        log_layout.addWidget(self.logging_interval)
        left_layout.addLayout(log_layout)

        # — Data table —
        self.table = QTableWidget(0, 9)
        self.table.setToolTip("Latest readings (keeps the most recent rows).")
        self.table.setHorizontalHeaderLabels([
            "Run", "Time (s)", "Voltage (V)", "Current (A)",
            "Flow Rate (A)", "Flow Rate (C)",
            "Decay Rate", "Decay Accel", "Ohmic R"
        ])
        self.table.setWordWrap(True)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(True)
        self.table.setHorizontalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
        self.table.setVerticalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)

        h_header = self.table.horizontalHeader()
        v_header = self.table.verticalHeader()

        # columns take just enough space for the text
        for col in range(self.table.columnCount()):
            h_header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(0, 60)   # Run
        self.table.setColumnWidth(1, 86)   # Time
        self.table.setColumnWidth(2, 92)   # Voltage
        self.table.setColumnWidth(3, 92)   # Current
        self.table.setColumnWidth(4, 110)  # Flow A
        self.table.setColumnWidth(5, 110)  # Flow C
        self.table.setColumnWidth(6, 110)  # Decay rate
        self.table.setColumnWidth(7, 120)  # Decay accel
        self.table.setColumnWidth(8, 90)   # Ohmic R
        # don’t force last column to stretch
        h_header.setStretchLastSection(False)

        # Keep rows readable (ResizeToContents can collapse oddly inside scroll areas)
        v_header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        v_header.setDefaultSectionSize(24)
        v_header.setMinimumWidth(40)
        h_header.setMinimumHeight(28)
        self.table.setMinimumHeight(220)

        left_layout.addWidget(self.table, 1)
        self._add_table_padding_rows(2)


        left_container = QWidget()
        left_container.setLayout(left_layout)
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        left_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        left_scroll.setWidget(left_container)
        splitter.addWidget(left_scroll)

        
        # RIGHT: Plots stacked vertically
        plots_group = QGroupBox("Plots")
        plots_layout = QVBoxLayout(plots_group)

        # Voltage Plot
        self.voltage_plot = pg.PlotWidget()
        self.voltage_plot.setLabel('left', 'Voltage', units='V')
        self.voltage_plot.setLabel('bottom', 'Time', units='min')
        self.voltage_plot.showGrid(x=True, y=True)
        self.voltage_plot.addLegend()

        # Current Plot
        self.current_plot = pg.PlotWidget()
        self.current_plot.setLabel('left', 'Current', units='A')
        self.current_plot.setLabel('bottom', 'Time', units='min')
        self.current_plot.showGrid(x=True, y=True)
        self.current_plot.addLegend()

        # Flow Rate Plot
        self.flowrate_plot = pg.PlotWidget()
        self.flowrate_plot.setLabel('left', 'Flow Rate', units='mL/min')
        self.flowrate_plot.setLabel('bottom', 'Time', units='min')
        self.flowrate_plot.showGrid(x=True, y=True)
        self.flowrate_plot.addLegend()

        # Decay Rate Plot
        self.decay_plot = pg.PlotWidget()
        self.decay_plot.setLabel('left', 'Decay Rate', units='V/s')
        self.decay_plot.setLabel('bottom', 'Time', units='min')
        self.decay_plot.showGrid(x=True, y=True)
        self.decay_plot.addLegend()

        # Ohmic Resistance Plot
        self.ohmic_res_plot = pg.PlotWidget()
        self.ohmic_res_plot.setLabel('left', 'Ohmic R', units='Ω')
        self.ohmic_res_plot.setLabel('bottom', 'Time', units='min')
        self.ohmic_res_plot.showGrid(x=True, y=True)
        self.ohmic_res_plot.addLegend()

        # Add plots
        plots_layout.addWidget(self.voltage_plot)
        plots_layout.addWidget(self.current_plot)
        plots_layout.addWidget(self.decay_plot)
        plots_layout.addWidget(self.ohmic_res_plot)
        plots_layout.addWidget(self.flowrate_plot)
        

        for plot in (
            self.voltage_plot,
            self.current_plot,
            self.decay_plot,
            self.ohmic_res_plot,
            self.flowrate_plot,
        ):
            plot.setMinimumHeight(95)
            plot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        splitter.addWidget(plots_group)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([900, 420])


            # 4) Internal sweep state
        self.voltage_sweeping            = False
        self.voltage_sweep_paused        = False
        self._volt_sweep_pause_time      = None
        self._volt_sweep_pause_accumulated = 0

        self.current_sweeping            = False
        self.current_sweep_paused        = False
        self._curr_sweep_pause_time      = None
        self._curr_sweep_pause_accumulated = 0

        self._sweep_points               = []
        self._sweep_dwell_list           = []
        self._sweep_current_list         = []
        self._sweep_idx                  = 0
        self._sweep_n                    = 0

        # CSV state (one file per panel)
        self._file_path   = None 
        self._csv_path    = None
        self._csv_file    = None
        self._csv_writer  = None
        self._csv_index   = 1

        # Experiment timing
        self._experiment_start_time = None
        self._accumulated_time      = 0.0
        self._absolute_start_time   = time.time()
        self._last_update_time      = self._absolute_start_time

        # Clock‐update timer
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._update_time_display)
        self._timer.start(1000)

        # Add timer
        self.send_timer = QTimer(self)
        self.send_timer.setInterval(30_000)
        self.send_timer.timeout.connect(self._send_data)
        self.send_timer.start()

        # Pending‐send queue
        self._pending_send = []

        # Last‐reading memory
        self.prev_voltage    = None
        self.prev_current    = None
        self.prev_time       = None
        self.prev_decay_rate = None

        # Super-ID
        self._superid = self.superid_edit.text()
        #self._obj = self.superid_edit.text().strip().split("-", 1)[0]

    def _sanitize_superid(self, text: str) -> str:
        """Remove characters that are illegal in filenames (Windows).
        Keeps alphanumerics plus dash and underscore.  """
        valid = "-_."  # allow these safe punctuation chars
        return "".join(c for c in text if c.isalnum() or c in valid)

    def _on_superid_changed(self):
        """Handler for the edit box losing focus: sanitise the value."""
        raw = self.superid_edit.text()
        clean = self._sanitize_superid(raw)
        if clean != raw:
            # update the UI so user can see removal of invalid chars
            self.superid_edit.setText(clean)
        self._superid = clean
    
    def _update_current_sweep_inputs(self):
        use_ui = self.current_sweep_ui_radio.isChecked()
        for w in [
            self.curr_sweep_start,
            self.curr_sweep_stop,
            self.curr_sweep_step,
            self.curr_sweep_dwell,
            self.curr_sweep_vlimit,
            self.curr_sweep_count,
        ]:
            w.setEnabled(use_ui)

    def _update_voltage_sweep_inputs(self):
        use_ui = self.sweep_ui_radio.isChecked()
        for w in [
            self.sweep_start,
            self.sweep_stop,
            self.sweep_step,
            self.sweep_dwell,
            self.sweep_current,
            self.sweep_count,
        ]:
            w.setEnabled(use_ui)

       
    def handle_set_filename(self):
        
        self._superid = self.superid_edit.text()
        self._obj = self.superid_edit.text().strip().split("-", 1)[0]
        
        # close old & create fresh CSV
        if getattr(self, '_csv_file', None):
            try: self._csv_file.close()
            except: pass
        # create_csv now creates a new file based on self._superid and self._file_directory
        self.create_csv()
        
        # 4) Clear in‐memory data, table & plots
        self.data.clear()
        self.table.setRowCount(0)
        self.voltage_plot.clear()
        self.flowrate_plot.clear()
        self.current_plot.clear()
        self.decay_plot.clear()
        self.ohmic_res_plot.clear()
        self._set_graphs()

    def _on_send_toggled(self, checked):
        """Enable/disable averaging controls based on send checkbox state."""
        
        self.averaging_label.setHidden(True)
        self.averaging_txt_box.setHidden(True)
        self.set_averaging.setHidden(not checked)
        self.set_averaging.setChecked(False)
        self.set_averaging.setEnabled(checked)
        # Only enable text box if both send is checked AND averaging is checked
        self.averaging_txt_box.setEnabled(checked and self.set_averaging.isChecked())

    def _on_transport_changed(self, *_args):
        use_mqtt = self.transport_combo.currentText() == "MQTT"
        self.api_edit.setVisible(not use_mqtt)
        self.token_btn.setVisible(not use_mqtt)
        self.mqtt_host_edit.setVisible(use_mqtt)
        self.mqtt_port_spin.setVisible(use_mqtt)
        self.mqtt_topic_edit.setVisible(use_mqtt)
        self.mqtt_user_edit.setVisible(use_mqtt)
        self.mqtt_password_edit.setVisible(use_mqtt)


    def _on_averaging_toggled(self, checked):
        """Enable/disable text box based on averaging checkbox state."""
        # Only enable text box if both send is checked AND averaging is checked
        self.averaging_label.setHidden(not checked)
        self.averaging_txt_box.setHidden(not checked)
        self.averaging_txt_box.setEnabled(self.send_checkbox.isChecked() and checked)
        if self.set_averaging.isChecked():
            self.logging_interval.setValue(3)
        else:
            self.logging_interval.setValue(2)    

        
    def handle_set_directory(self):
        
        # Prompt for directory selection
        directory = QFileDialog.getExistingDirectory(self, "Select Directory to Save CSV Files")
        if directory:
            self._file_directory = directory
            self.directory_display.setText(directory)
            self.directory_display.setStyleSheet("color: green; font-weight: bold;")
            # notify parent
            #self.directoryChanged.emit(self.channel_num, directory)
        else:
            QMessageBox.warning(self, "Directory Not Selected",
                                "No directory selected for CSV files. Logging will be disabled until a directory is chosen.")

    @pyqtSlot(int, str)
    def updateDirectory(self, channel_num: int, directory: str):
        """Slot: called by parent to override this panel’s directory."""
        if channel_num != self.channel_num:
            return
        self._file_directory = directory
        self.directory_display.setText(directory)
        self.directory_display.setStyleSheet("color: green; font-weight: bold;")


    @pyqtSlot(str)
    def setExperimentTime(self, time_str: str):
        """Called by parent to update this channel’s elapsed time."""
        self.time_display.setText(time_str)

    def toggle_output(self):
        
        self.output_on = self.output_button.isChecked()

        if self.output_on and not self._file_directory:
            QMessageBox.warning(
                self,
                "CSV Directory Required",
                "Please select a CSV Directory before starting output.",
            )
            self.output_button.setChecked(False)
            self.output_on = False
            self.output_button.setText("Output is OFF")
            return
        
        self.output_button.setText("Output is ON" if self.output_on else "Output is OFF")
        self.sweep_start_btn.setEnabled(False)
        self.curr_sweep_start_btn.setEnabled(False)
        self._set_data_entry_enabled(False)
        # update color
        if not self.output_on:
            # green when off
            self.output_button.setStyleSheet("background-color: #2ECC71; color: white;")
            self.bias_mode_finished = True
            self.channel_running = False
            self._send_data()
        else:
            # red when on
            self.output_button.setStyleSheet("background-color: #E74C3C; color: white;")
            self.bias_mode_finished = False
            self.channel_running = True
            self.end_experiment_button.setStyleSheet("background-color: #E74C3C; color: white;")
            self.end_experiment_button.setEnabled(True)
            
            
        if self._status:
            self._status = False
        else:
            self._status = True
    
    def start_sweep(self):        
        if self.voltage_sweeping or self.channel_running:
            return
        if not self._file_directory:
            QMessageBox.warning(self, "CSV Directory Required", "Please select a CSV Directory before starting a sweep.")
            return
        if self.voltage_sweep_finished or self.bias_mode_finished or self.current_sweep_finished:              
            if self.reset_experiment():
                self.voltage_sweep_finished = False
                self.bias_mode_finished = False
                self.current_sweep_finished = False
            else:
                return
        self.radio_lsv.setChecked(True)
        self._status = True
        self._pending_send = []
                # 🔑 Only reset timer if we are NOT in "keep timer" mode
        if not getattr(self, "_keep_timer_for_next_run", False):
            self._accumulated_time  = 0.0
            self._last_update_time  = time.time()
            self.time_display.setText("00:00:00")
            self._experiment_start_time = datetime.datetime.now()
        else:
            # continuing on existing timer → just update last_update_time
            self._last_update_time = time.time()
            # consume the flag so next run goes back to normal behaviour
            self._keep_timer_for_next_run = False
        dwell = self.sweep_dwell.value()
        count = self.sweep_count.value()
        current = self.sweep_current.value()
        self._sweep_pause_accumulated = 0        
        # Determine sweep points source
        if self.sweep_file_radio.isChecked() and hasattr(self, 'list_mode_steps') and getattr(self, 'list_mode_loaded', False):
            # Use loaded file
            self._sweep_points = [step.voltage for step in self.list_mode_steps]
            self._sweep_dwell_list = [step.dwell_time for step in self.list_mode_steps]
            self._sweep_current_list = [step.current_limit for step in self.list_mode_steps]
            print("voltage points " , self._sweep_points)
            print("dwell time list ",self._sweep_dwell_list)
            print("current list " , self._sweep_current_list)
            self._sweep_idx = 0
            self._sweep_n = 0
            self.voltage_sweeping = True
            self.sweep_start_btn.setEnabled(False)
            self.sweep_stop_btn.setEnabled(True)
            self.sweep_stop_btn.setStyleSheet("background-color: #E74C3C; color: white;")
            self._last_curr_sweep_time = time.time()
        else:
            # Use UI parameters
            v0 = self.sweep_start.value()
            v1 = self.sweep_stop.value()
            step = self.sweep_step.value()
            if v1 > v0:
                points = [v0 + i * step for i in range(int((v1 - v0) / step) + 1)]
            else:
                points = [v0 - i * step for i in range(int((v0 - v1) / step) + 1)]
            self._sweep_points = points
            self._sweep_dwell_list = [dwell] * len(points)           
            self._sweep_idx = 0
            self._sweep_n = 0
            self.voltage_sweeping = True
            self.sweep_start_btn.setEnabled(False)
            self.sweep_stop_btn.setEnabled(True) 
            self.sweep_stop_btn.setStyleSheet("background-color: #E74C3C; color: white;")
            self._last_curr_sweep_time = time.time()
        self.voltage_sweep_paused = False
        self.channel_running = True
        self.sweep_pause_btn.setEnabled(True)
        self.sweep_pause_btn.setText("Pause") 
        self.sweep_pause_btn.setStyleSheet("background-color: #2ECC71; color: white;")
        self._set_data_entry_enabled(not self.voltage_sweeping)
        self.output_button.setEnabled(False)
        # if not self._start :
        #     self._set_graphs()
        # else:
        #     self._start = False

    def stop_sweep(self, checked=False, mqtt_prompt_only=False, show_end_prompt=True):
        # Reset all sweep state variables
        self.voltage_sweeping = False
        self._sweep_idx = 0
        self._sweep_n = 0
        self._sweep_points = []
        self._sweep_dwell_list = []
        self._sweep_current_list = []
        self._sweep_pause_accumulated = 0
        self._sweep_pause_time = 0
        self.voltage_sweep_paused = False
        self.voltage_sweep_finished = True
        self.channel_running = False
        self._set_data_entry_enabled(not self.voltage_sweeping)
        self.output_button.setEnabled(True)
        
        # Reset UI elements
        self.sweep_start_btn.setEnabled(True)
        self.sweep_stop_btn.setEnabled(False)
        self.sweep_pause_btn.setEnabled(False)
        self.sweep_pause_btn.setText("Pause")
        self.sweep_pause_btn.setStyleSheet("background-color: #17a2b8; color: white;")
        self.sweep_stop_btn.setStyleSheet("background-color: #17a2b8; color: white;")
        
        # Update status
        self._status = False
        self._send_data()
        self._loaded = False
        if show_end_prompt:
            return self._on_end_experiment(mqtt_prompt_only=mqtt_prompt_only)
        return {"success": True, "sendEndStatus": False}

        
        
        
        
        # Emit signal to notify parent
        #self.sweepStopped.emit(self.channel_num)


    def _ensure_pause_fields(self):
        # Call this once in your panel __init__ or lazily before using.
        if not hasattr(self, "_vs_pause_started"):
            self._vs_pause_started = None
            self._vs_paused_accumulated = 0.0   # seconds within the CURRENT dwell step only
        if not hasattr(self, "_cs_pause_started"):
            self._cs_pause_started = None
            self._cs_paused_accumulated = 0.0

    def toggle_voltage_sweep_pause(self):
        if not self.voltage_sweeping:
            return
        self.sweep_pause_btn.setStyleSheet("background-color: #2ECC71; color: white;")
        now = time.monotonic()  # <<— monotonic
        if self.voltage_sweep_paused:
            # RESUME
            if self._sweep_pause_time is not None:
                pause_duration = now - self._sweep_pause_time
                self._sweep_pause_accumulated += pause_duration
            self._sweep_pause_time = None
            self.sweep_pause_btn.setText("Pause")
            self._status = True
            self.voltage_sweep_paused = False
        else:
            # PAUSE
            self._sweep_pause_time = now
            self.sweep_pause_btn.setText("Resume")
            self._status = False
            self.voltage_sweep_paused = True

    def _sweep_step(self):
        if not self.voltage_sweeping or not self._sweep_points:
            self.stop_sweep()
            return
        if self.voltage_sweep_paused:
            return
        
        v = self._sweep_points[self._sweep_idx]
        self._last_curr_sweep_time = time.time()        

        self.voltage_input.setValue(v)
        self.current_input.setValue(self.sweep_current.value())
        self._sweep_idx += 1
        if self._sweep_idx >= len(self._sweep_points):
            self._sweep_idx = 0
            self._sweep_n += 1
            if self._sweep_n >= self.sweep_count.value():
                self.stop_sweep()
        # ——— Current sweep (new) ———
    def start_current_sweep(self):        
        if self.current_sweeping or self.channel_running:
            return
        if not self._file_directory:
            QMessageBox.warning(self, "CSV Directory Required", "Please select a CSV Directory before starting a sweep.")
            return

        if self.voltage_sweep_finished or self.bias_mode_finished or self.current_sweep_finished:
            if self.reset_experiment():
                self.voltage_sweep_finished = False
                self.bias_mode_finished = False
                self.current_sweep_finished = False
            else:
                return
            
        self.radio_lsv.setChecked(True)    
        self._status = True
        self._accumulated_time = 0.0
        self._last_update_time = time.time()
        self.time_display.setText("00:00:00")
        self._experiment_start_time = datetime.datetime.now()

        dwell = self.curr_sweep_dwell.value()
        count = self.curr_sweep_count.value()
        vlim  = self.curr_sweep_vlimit.value()
        self._last_curr_sweep_time = time.time()
        self._status = True
        # Determine sweep points source
        if self.current_sweep_file_radio.isChecked() and hasattr(self, 'list_mode_steps') and getattr(self, 'list_mode_loaded', False):
            # Use loaded file
            self._curr_sweep_points = [step.current_limit for step in self.list_mode_steps]
            self._curr_sweep_dwell_list = [step.dwell_time for step in self.list_mode_steps]
            self._curr_sweep_voltage_list = [step.voltage for step in self.list_mode_steps]
            print("current points " , self._curr_sweep_points)
            print("dwell ",self._curr_sweep_dwell_list)
            print("voltage " , self._curr_sweep_voltage_list)
            self._curr_sweep_idx = 0
            self._curr_sweep_n = 0
            self.total_curr_sweeps = count
            self.current_sweeping = True
            #self.driver.set_voltage(vlim)
            #self.driver.output_on()
            self.curr_sweep_start_btn.setEnabled(False)
            self.curr_sweep_stop_btn.setEnabled(True)
            self.curr_sweep_stop_btn.setStyleSheet("background-color: #E74C3C; color: white;")
            
        else:
            # Use UI parameters
            i0 = self.curr_sweep_start.value()
            i1 = self.curr_sweep_stop.value()
            step = self.curr_sweep_step.value()
            if i1 > i0:
                pts = [i0 + k*step for k in range(int((i1-i0)/step)+1)]
            else:
                pts = [i0 - k*step for k in range(int((i0-i1)/step)+1)]
            self._curr_sweep_points = pts
            self._curr_sweep_dwell_list = [dwell] * len(pts)
            self._curr_sweep_idx = 0
            self._curr_sweep_n = 0
            self.total_curr_sweeps = count
            self.current_sweeping = True
            #self.driver.set_voltage(vlim)
            #self.driver.output_on()
            self.curr_sweep_start_btn.setEnabled(False)
            self.curr_sweep_stop_btn.setEnabled(True)
            self.curr_sweep_stop_btn.setStyleSheet("background-color: #E74C3C; color: white;")
        self._curr_sweep_pause_accumulated = 0
        self.channel_running = True
        self.curr_sweep_pause_btn.setEnabled(True)
        self.curr_sweep_pause_btn.setText("Pause")
        self.curr_sweep_pause_btn.setStyleSheet("background-color: #2ECC71; color: white;")
        self.current_sweep_paused = False
        self._set_data_entry_enabled(not self.current_sweeping)
        self.output_button.setEnabled(False)
        # if not self._start :
        #     self._set_graphs()
        # else:
        #     self._start = False


    def stop_current_sweep(self, checked=False, mqtt_prompt_only=False, show_end_prompt=True):
        self.current_sweeping = False
        self.curr_sweep_timer.stop()
        self.curr_sweep_start_btn.setEnabled(True)
        self.curr_sweep_stop_btn.setEnabled(False)
        self._status = False
        self.curr_sweep_pause_btn.setEnabled(False)
        self.curr_sweep_pause_btn.setText("Pause")
        self.curr_sweep_pause_btn.setStyleSheet("background-color: #17a2b8; color: white;")
        self.curr_sweep_stop_btn.setStyleSheet("background-color: #17a2b8; color: white;")
        self._curr_sweep_pause_time = None
        self.current_sweep_paused = False
        self._curr_sweep_pause_accumulated = 0
        self.current_sweep_finished = True
        self.channel_running = False
        self._set_data_entry_enabled(not self.current_sweeping)
        self.output_button.setEnabled(True)

        
        # Update status
        self._status = False
        self._send_data()
        self._loaded = False
        if show_end_prompt:
            result = self._on_end_experiment(mqtt_prompt_only=mqtt_prompt_only)
        else:
            result = {"success": True, "sendEndStatus": False}
        if self.radio_dcps.isChecked():
            self._send_step_status(True,False,False,False)
            #self._upload()
            QTimer.singleShot(60 * 1000, lambda: self._send_step_status(is_dc=False, is_gc=True,is_lsv = False, is_eis=False))
        return result
        

       
    def toggle_current_sweep_pause(self):
        if not self.current_sweeping:
            return

        self.curr_sweep_pause_btn.setStyleSheet("background-color: #2ECC71; color: white;")
        now = time.monotonic()  # <<— monotonic
        if self.current_sweep_paused:
            # RESUME
            if self._curr_sweep_pause_time is not None:
                pause_duration = now - self._curr_sweep_pause_time
                self._curr_sweep_pause_accumulated += pause_duration
            self._curr_sweep_pause_time = None
            self.curr_sweep_pause_btn.setText("Pause")
            self._status = True
            self.current_sweep_paused = False
        else:
            # PAUSE
            self._curr_sweep_pause_time = now
            self.curr_sweep_pause_btn.setText("Resume")
            self._status = False
            self.current_sweep_paused = True

    def _current_sweep_step(self):
        # bail out if stopped or no points
        if not self.current_sweeping or not self._curr_sweep_points or self._curr_sweep_n >= self.total_curr_sweeps:
            return self.stop_current_sweep()
        if self.current_sweep_paused:
            return

        # set next current
        i_set = self._curr_sweep_points[self._curr_sweep_idx]
        self.driver.set_current(i_set)
        self._last_curr_sweep_time = time.time()   

        # advance & wrap around forever
        self._curr_sweep_idx += 1
        if self._curr_sweep_idx >= len(self._curr_sweep_points):
            self._curr_sweep_idx = 0
            self._curr_sweep_n += 1
            if self.sweep_file_radio.isChecked():
                self.stop_current_sweep()


    def _prompt_for_csv_directory(self, channel_idx = 1):
        directory = QFileDialog.getExistingDirectory(self, "Select Directory to Save CSV Files")
        if directory:
            self._csv_directory = directory
            self._csv_file = None
        else:
            self._csv_directory = None
            QMessageBox.warning(self, "Directory Not Selected", 
                                "No directory selected for CSV files. Logging will be disabled until a directory is chosen (re-open panel or implement a button to set it).")
        return directory 
    
    def start_new_csv_file(self, superid: str = None, directory: str = None):
        """
        Create a brand-new CSV file for this channel.
        Optionally set a new Super-ID or directory; if omitted, existing values are used
        (and directory will be prompted if unset).
        Returns (path, superid) or (None, None) if cancelled.
        """
        # 1) Update directory
        if directory:
            self._file_directory = directory
        elif not self._file_directory:
            # prompt user to pick one
            self._prompt_for_csv_directory()
        if not self._file_directory:
            return None, None

        # 2) Update Super-ID
        if superid:
            self._superid = superid
            self.superid_edit.setText(self._superid)

        # 3) Close old CSV if open
        if getattr(self, '_csv_file', None):
            try:
                self._csv_file.close()
            except Exception:
                pass

        # 4) Reset index & start-time
        self._csv_index          = 1
        self._csv_file_start_time = None

        # 5) Delegate to create_csv to build the new file
        return self.create_csv()
    
    def create_csv(self, filename: str = None):
        """
        Create a new CSV file for this channel using self._superid and self._file_directory.
        Returns (path, superid) or (None, None) if directory isn’t set.
        """
        self._send_data()
        self._pending_send.clear()
        # 1) Update Super-ID if a new base name was provided
        if filename:
            # sanitize any incoming text (could come from programmatic caller)
            self._superid = self._sanitize_superid(filename)
            self.superid_edit.setText(self._superid)
        # always sanitize current value before using it in a path
        self._superid = self._sanitize_superid(self._superid)
        self.superid_edit.setText(self._superid)

        # 2) Ensure we have a directory
        if not self._file_directory:
            self._file_directory = self._prompt_for_csv_directory()
            self.directory_display.setText(self._file_directory)
            self.directory_display.setStyleSheet("color: green; font-weight: bold;")
        if not self._file_directory:
            return None, None

        # 3) Build timestamped filename, always starting at rollover index 01
        now = datetime.datetime.now()
        ts  = now.strftime('%Y%m%d-%H%M%S')
        idx = 1
        if self.radio_dcps.isChecked():
            fname = f"{self._superid}-CH{self.channel_num}-PS-{ts}-{idx:02d}.csv"
        else:
            fname = f"{self._superid}-CH{self.channel_num}-LSV-{ts}-{idx:02d}.csv"
        path  = os.path.join(self._file_directory, fname)

        # 4) Close any previous CSV file
        if getattr(self, '_csv_file', None):
            try:
                self._csv_file.close()
            except:
                pass

        # 5) Open new file, write header, and save handles
        f      = open(path, 'w', newline='')
        writer = csv.writer(f)
        writer.writerow(["Index", "Run", "Time", "Voltage", "Current", "Flow Rate (A)", "Flow Rate (C)"])

        self._file_path  = Path(self._file_directory) / fname
        self._csv_path      = path
        self._csv_file      = f
        self._csv_writer    = writer
        self._csv_index     = 1
        self._csv_file_start_time = now
        self.current_run    = 1  # first run in this new file

        # 2) Reset our internal timer
        self._accumulated_time  = 0.0
        self._last_update_time  = time.time()
        self.time_display.setText("00:00:00")
        self._experiment_start_time = datetime.datetime.now()

        return path, self._superid

    def reset_csv_directory(self):
        self._csv_directory = None


    def append_data(self, timestamp, voltage, current):
        # 1) Capture experiment start
        if self._experiment_start_time is None:
            self._experiment_start_time = datetime.datetime.fromtimestamp(timestamp)

        # 2) Elapsed time (your accumulator)
        elapsed_sec = int(self._accumulated_time)

        hours = elapsed_sec // 3600
        minutes = (elapsed_sec % 3600) // 60
        seconds = elapsed_sec % 60
        time_str = f"{hours:02}:{minutes:02}:{seconds:02}"

        # 3) Derived metrics
        decay_rate = 0.0
        decay_accel = 0.0
        ohmic_R = 0.0

        if (self.prev_voltage is not None
            and self.prev_current is not None
            and self.prev_time is not None):
            dt = elapsed_sec - self.prev_time
            if dt > 0:
                decay_rate = round((voltage - self.prev_voltage) / dt, 3)
                if self.prev_decay_rate is not None:
                    decay_accel = round((decay_rate - self.prev_decay_rate) / dt, 3)
            di = current - self.prev_current
            if di != 0:
                ohmic_R = round((voltage - self.prev_voltage) / di, 3)

        # 4) Store in memory
        self.data.append((
            elapsed_sec, voltage, current,
            self.flow_rateA, self.flow_rateC,
            decay_rate, decay_accel, ohmic_R,
            self.current_run
        ))

        # 5) Update "previous"
        self.prev_voltage    = voltage
        self.prev_current    = current
        self.prev_time       = elapsed_sec
        self.prev_decay_rate = decay_rate

        # Keep plots live regardless of whether server transfer is raw or averaged.
        if self.ref_time is None:
            self.ref_time = elapsed_sec
        elapsed_min = (elapsed_sec - self.ref_time) / 60.0
        self.time_data.append(elapsed_min)
        self.voltage_data.append(voltage)
        self.flowrate_dataA.append(self.flow_rateA)
        self.flowrate_dataC.append(self.flow_rateC)
        self.current_data.append(current)
        self.decay_data.append(decay_rate)
        self.decay_accel_data.append(decay_accel)
        self.ohmic_data.append(ohmic_R)

        # 6) Update table (newest at bottom – change to 0 if you want newest on top)
        self._strip_table_padding_rows()
        row = 0
        self.table.insertRow(row)
        values = [
            self.current_run,
            time_str,
            voltage,
            current,
            self.flow_rateA,
            self.flow_rateC,
            decay_rate,
            decay_accel,
            ohmic_R,
        ]
        for col, val in enumerate(values):
            self.table.setItem(row, col, QTableWidgetItem(f"{val}"))

        # 7) Keep only last 20 rows
        while self.table.rowCount() > 20:
            self.table.removeRow(self.table.rowCount() - 1)
        self._add_table_padding_rows(2)

        if not self._ensure_csv_writer():
            return  # can't write right now

        # 8) Append to CSV using a stable index
        idx_for_record = self._csv_index  # capture current index
        if self._csv_writer:
            # only apply the special protection for 2231 models
            parent = self.parent()
            is_2231 = False
            if parent and hasattr(parent, 'instrument_model'):
                is_2231 = '2231' in parent.instrument_model

            if is_2231:
                try:
                    self._csv_writer.writerow([
                        idx_for_record,
                        self.current_run,
                        elapsed_sec,
                        voltage,
                        current,
                        self.flow_rateA,
                        self.flow_rateC
                    ])
                    # flush may raise on a bad/closed handle (Errno 22)
                    self._csv_file.flush()
                except OSError as e:
                    # log the failure and invalidate the handle so we try to reopen
                    log_error(f"CSV write/flush failed ({e}) path={self._csv_path}"
                              f" closed={getattr(self._csv_file,'closed',None)}")
                    try:
                        self._csv_file.close()
                    except Exception:
                        pass
                    self._csv_file = None
                    self._csv_writer = None
                except Exception as e:
                    log_error(f"Unexpected CSV error: {e}")
                else:
                    self._csv_index += 1
            else:
                # normal behaviour for other instruments
                self._csv_writer.writerow([
                    idx_for_record,
                    self.current_run,
                    elapsed_sec,
                    voltage,
                    current,
                    self.flow_rateA,
                    self.flow_rateC
                ])
                self._csv_file.flush()
                self._csv_index += 1

        # ---- averaging & sending ----
        window_size = int(self.averaging_txt_box.value()) if (self.set_averaging.isChecked() and self.send_checkbox.isChecked()) else 1

        if window_size > 1:
            if not isinstance(self.avg_data, list) or len(self.avg_data) < 8:
                self.avg_data = [0.0] * 8
                self.value_count = 0
                self._first_index_in_window = None

            if self.value_count == 0:
                self._first_index_in_window = self._csv_index - 1

            # accumulate with numeric indices
            self.avg_data[0] += float(elapsed_sec)   # Time
            self.avg_data[1] += float(voltage)       # Voltage
            self.avg_data[2] += float(current)       # Current
            self.avg_data[3] += float(self.flow_rateA)   # flow Rate A
            self.avg_data[4] += float(self.flow_rateC)   # flow Rate C
            self.avg_data[5] += float(decay_rate)        # dV/dt
            self.avg_data[6] += float(decay_accel)       # d2V/dt2
            self.avg_data[7] += float(ohmic_R)           # dV/di
            self.value_count += 1

            if self.value_count == window_size:
                inv = 1.0 / self.value_count
                record = {
                    "Index":                    self._first_index_in_window,
                    "Time":                     self.avg_data[0] * inv,
                    "Voltage":                  self.avg_data[1] * inv,
                    "Current":                  self.avg_data[2] * inv,
                    "flowrateA":                self.avg_data[3] * inv,
                    "flowrateC":                self.avg_data[4] * inv,
                    "run":                      self.current_run,
                    "readingid":                self._superid.split("-", 1)[-1],
                    "voltagedecayrate":         self.avg_data[5] * inv,
                    "voltagedecayacceleration": self.avg_data[6] * inv,
                    "voltagecurrentderivative": self.avg_data[7] * inv,
                }
                self._pending_send.append(record)

                # reset
                self.avg_data = [0.0] * 8
                self.value_count = 0
                self._first_index_in_window = None

        else:
            # no averaging → append raw record
            record = {
                "Index":                    self._csv_index,
                "Time":                     elapsed_sec,
                "Voltage":                  voltage,
                "Current":                  current,
                "flowrateA":                self.flow_rateA,
                "flowrateC":                self.flow_rateC,
                "run":                      self.current_run,
                "readingid":                self._superid.split("-", 1)[-1],
                "voltagedecayrate":         decay_rate,
                "voltagedecayacceleration": decay_accel,
                "voltagecurrentderivative": ohmic_R
            }
            self._pending_send.append(record)

    def close_csv_file(self, channel_idx = 1):
        file = self._csv_files.get(channel_idx)
        if file:
            try:
                file.close()
            except Exception:
                pass
            self._csv_files = None
        elif channel_idx in self._csv_files:
            # Channel exists but file is None, just clean up
            self._csv_files = None 
    
    
    def _ensure_csv_writer(self) -> bool:
        """
        Ensure CSV file is available and writable.
        Re-open the SAME file path in append mode if needed.
        Returns True if ready to write, False otherwise.
        """
        path = getattr(self, "_csv_path", None)
        if not path:
            return False

        try:
            # 1) If handle exists and looks writable, keep it
            f = getattr(self, "_csv_file", None)
            if f and (not f.closed) and hasattr(f, "writable") and f.writable():
                return True
        except Exception as e:
            # only log for 2231 instruments
            parent = self.parent()
            if parent and '2231' in getattr(parent, 'instrument_model', ''):
                log_error(f"_ensure_csv_writer pre-check error: {e}")
            # fall through and try to reopen


        # 2) Re-open same file for append
        try:
            # ensure directory exists
            os.makedirs(os.path.dirname(path), exist_ok=True)

            # open in append mode so we don't lose data
            f = open(path, "a", newline="", encoding="utf-8")

            self._csv_file = f
            self._csv_writer = csv.writer(f)

            # 3) If file is empty -> write header
            try:
                if os.path.getsize(path) == 0:
                    self._csv_writer.writerow([
                        "Index", "Run", "Time", "Voltage", "Current",
                        "Flow Rate (A)", "Flow Rate (C)"
                    ])
                    f.flush()
            except Exception:
                # if getsize fails, ignore (still writable)
                pass

            return True
        except Exception as e:
            # only log/notify if this panel belongs to a 2231
            parent = self.parent()
            if parent and '2231' in getattr(parent, 'instrument_model', ''):
                log_error(f"_ensure_csv_writer failed to open {path}: {e}")
                # optional: show on status label
                try:
                    self.status_label.setText(f"CSV reopen failed: {str(e).splitlines()[0]}")
                except Exception:
                    pass
            # invalidate handles so future appends attempt reopen again
            self._csv_file = None
            self._csv_writer = None
            return False

        except Exception as e:
            # optional: show on status label
            try:
                self.status_label.setText(f"CSV reopen failed: {str(e).splitlines()[0]}")
            except Exception:
                pass
            return False

                
    def clear_csv_file(self):
        """
        Erase all data in this channel’s CSV but keep the file itself.
        Rewrites only the header, and resets the row index to 1.
        """
        # 1) Make sure we have a path
        path = self._csv_path
        if not path:
            return  # nothing to clear

        # 2) Close existing file handle if open
        if getattr(self, '_csv_file', None):
            try:
                self._csv_file.close()
            except Exception:
                pass

        # 3) Truncate & rewrite header
        try:
            f = open(path, "w", newline="")
        except Exception as e:
            QMessageBox.warning(
                self,
                "Cannot Clear CSV File",
                f"Failed to open {path} for clearing:\n{e}"
            )
            return

        writer = csv.writer(f)
        writer.writerow(["Index", "Run", "Time", "Voltage", "Current", "Flow Rate (A)", "Flow Rate (C)"])
        self.current_run = 1  # reset runs when clearing file


        # 4) Store back into our single‐file attributes
        self._csv_file   = f
        self._csv_writer = writer
        self._csv_index  = 1

        print(f"Cleared CSV contents for this channel, kept file at:\n  {path}")

    def get_all_data(self):
        return self.data


    def clear_data(self):
        """
        Clear all data, table, and plots for this channel.
        Defensive: only access widgets if they exist and are visible.
        """
        self.data.clear()
        # Defensive: clear table if it exists
        if hasattr(self, 'table') and self.table is not None and self.isVisible():
            self.table.setRowCount(0)
        # Defensive: clear plots if they exist
        for plot_attr in ['voltage_plot', 'current_plot', 'ohmic_res_plot', 'decay_plot', 'flowrate_plot']:
            plot = getattr(self, plot_attr, None)
            if plot is not None and self.isVisible():
                plot.clear()
        # Optionally reset other UI elements if needed


    def reset_experiment(self, action=None):
        """
        Clear this channel’s data & plots, and optionally either
        truncate the existing CSV, create a brand-new one,
        or keep appending to the same CSV without resetting timer.
        """
        normalized_action = str(action or "").strip().lower()
        if not normalized_action:
            msg = QMessageBox(self)
            msg.setWindowTitle("Reset Experiment")
            msg.setText("How would you like to start or reset experiment?")

            keep_btn   = msg.addButton("Keep CSV (clear content)", QMessageBox.ButtonRole.AcceptRole)
            new_btn    = msg.addButton("Create New CSV File",      QMessageBox.ButtonRole.AcceptRole)
            append_btn = msg.addButton("Append to Existing CSV", QMessageBox.ButtonRole.AcceptRole)
            cancel     = msg.addButton("Cancel",                   QMessageBox.ButtonRole.RejectRole)

            msg.exec()
            clicked = msg.clickedButton()

            if clicked is cancel:
                return False
            if clicked is keep_btn:
                normalized_action = "keep"
            elif clicked is new_btn:
                normalized_action = "new"
            elif clicked is append_btn:
                normalized_action = "append"
            else:
                return False

        # default: next run will reset timer
        self._keep_timer_for_next_run = False

        if normalized_action == "keep":
            # reset timer NOW (start from 0 on next run)
            self._accumulated_time  = 0.0
            self._last_update_time  = time.time()
            self.time_display.setText("00:00:00")
            self._experiment_start_time = datetime.datetime.now()
            self.clear_csv_file()

        elif normalized_action == "new":
            # reset timer + new file
            self._accumulated_time  = 0.0
            self._last_update_time  = time.time()
            self.time_display.setText("00:00:00")
            self._experiment_start_time = datetime.datetime.now()

            if action:
                new_id = self.superid_edit.text().strip()
            else:
                new_id, ok = QInputDialog.getText(
                    self,
                    "New File Base Name",
                    "Enter new Super ID (base file name):",
                    QLineEdit.EchoMode.Normal,
                    self.superid_edit.text()
                )
                if not ok or not new_id.strip():
                    return False

            self._superid = str(new_id).strip()
            self._obj = self._superid.split("-", 1)[0]
            self.superid_edit.setText(self._superid)

            if getattr(self, '_csv_file', None):
                try:
                    self._csv_file.close()
                except:
                    pass
            self.create_csv()

        elif normalized_action == "append":
            # 🔴 IMPORTANT: do NOT reset timer, keep current _accumulated_time
            # we just clear UI but keep appending to same CSV
            self._keep_timer_for_next_run = True
            if getattr(self, "_csv_path", None):
                try:
                    last_idx = 0
                    last_run = int(getattr(self, "current_run", 1) or 1)
                    with open(self._csv_path, "r", newline="") as existing:
                        reader = csv.reader(existing)
                        next(reader, None)
                        for row in reader:
                            if len(row) >= 2:
                                try:
                                    last_idx = max(last_idx, int(float(row[0])))
                                    last_run = max(last_run, int(float(row[1])))
                                except Exception:
                                    continue
                    self.current_run = last_run + 1
                    self._csv_index = last_idx + 1
                    self._file_directory = os.path.dirname(self._csv_path)
                    self.directory_display.setText(self._file_directory)
                    self.directory_display.setStyleSheet("color: green; font-weight: bold;")
                    self._ensure_csv_writer()
                except Exception as e:
                    QMessageBox.warning(self, "Append Error", f"Failed to reopen existing CSV:\n{e}")
                    return False
            else:
                QMessageBox.warning(self, "Append Error", "No existing CSV is selected for append.")
                return False
        else:
            return False

        self.voltage_sweep_finished = False
        self.current_sweep_finished = False
        self.bias_mode_finished = False

        # clear UI data & plots for all 3 modes
        self.data.clear()
        self.table.setRowCount(0)
        self.voltage_plot.clear()
        self.flowrate_plot.clear()
        self.current_plot.clear()
        self.decay_plot.clear()
        self.ohmic_res_plot.clear()

        self._set_graphs()
        return True


    def resume_experiment(self):
        """
        Resume logging from an existing CSV for this channel.
        Repopulates the table/plots and continues time & CSV append.
        Also restores SuperID, file name, and directory.
        """
        # 1) Pick CSV file
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select previous CSV file",
            filter="CSV Files (*.csv)"
        )
        if not path:
            return

        # --- set directory and filename in UI ---
        self._file_directory = os.path.dirname(path)
        self.directory_display.setText(self._file_directory)
        self.directory_display.setStyleSheet("color: green; font-weight: bold;")

        fname = Path(path).name

        try:
            # Strip extension
            core = fname.rsplit(".", 1)[0]
            parts = core.split("-")

            if len(parts) >= 5:
                self._obj = parts[0]                           # O003
                self._superid = "-".join(parts[1:4])           # P0001-E0001-M0010
                self.superid_edit.setText(self._obj + "-" + self._superid)
                self.current_experiment = self._superid
            else:
                self._obj = None
                self._superid = self.superid_edit.text().strip()

        except Exception as e:
            print("Filename parse failed:", e)
            self._obj = None
            self._superid = self.superid_edit.text().strip()

        # 2) Read all data rows
        try:
            with open(path, "r", newline="") as f:
                reader = csv.reader(f)
                header = next(reader, None)
                rows = list(reader)
            if not rows:
                QMessageBox.warning(self, "Resume Error", "CSV has no data rows to resume from.")
                return
        except Exception as e:
            QMessageBox.critical(self, "Resume Error", f"Failed to parse CSV:\n{e}")
            return

        # 3) Clear current in-memory & UI table, then repopulate
        self.data.clear()
        self.table.setRowCount(0)

        last_idx = 0
        last_seconds = 0
        last_volt = 0.0
        last_curr = 0.0
        last_frA = 0.0
        last_frC = 0.0
        last_run = 1

        for row in rows:
            try:
                if len(row) >= 7:
                    # New format: Index, Run, Time, Voltage, Current, FR_A, FR_C
                    idx  = int(row[0])
                    run  = int(row[1])
                    t_sec = int(row[2])
                    v    = float(row[3])
                    i    = float(row[4])
                    frA  = float(row[5])
                    frC  = float(row[6])
                else:
                    # Old format: Index, Time, Voltage, Current, FR_A, FR_C (no Run)
                    idx  = int(row[0])
                    run  = 1
                    t_sec = int(row[1])
                    v    = float(row[2])
                    i    = float(row[3])
                    frA  = float(row[4])
                    frC  = float(row[5])
            except Exception:
                continue

            self.data.append((t_sec, v, i, frA, frC, 0.0, 0.0, 0.0))
            last_idx, last_seconds, last_volt, last_curr, last_frA, last_frC, last_run = idx, t_sec, v, i, frA, frC, run

            hours, minutes = divmod(t_sec, 3600)
            minutes, seconds = divmod(minutes, 60)
            time_str = f"{hours:02}:{minutes:02}:{seconds:02}"

            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(str(run)))
            self.table.setItem(r, 1, QTableWidgetItem(time_str))
            self.table.setItem(r, 2, QTableWidgetItem(f"{v:.3f}"))
            self.table.setItem(r, 3, QTableWidgetItem(f"{i:.3f}"))
            self.table.setItem(r, 4, QTableWidgetItem(f"{frA}"))
            self.table.setItem(r, 5, QTableWidgetItem(f"{frC}"))

        # 4) Reopen CSV for append
        if getattr(self, "_csv_file", None):
            try:
                self._csv_file.close()
            except:
                pass
        try:
            f = open(path, "a", newline="")
            writer = csv.writer(f)
        except Exception as e:
            QMessageBox.warning(self, "Resume Error", f"Failed to re-open CSV for appending:\n{e}")
            return
        self._csv_path = path
        self._csv_file = f
        self._csv_writer = writer
        self._csv_index = last_idx + 1

        # 👉 5) Start a NEW run: increment run number and reset timer
        self.current_run = last_run + 1
        self._accumulated_time = 0.0
        self._last_update_time = time.time()
        self.time_display.setText("00:00:00")
        self._experiment_start_time = datetime.datetime.now()

        # clear derivative history so new run's metrics start clean
        self.prev_voltage = None
        self.prev_current = None
        self.prev_time = None
        self.prev_decay_rate = None

        # 6) Restore instrument control UI from last point
        self.voltage_input.setValue(last_volt)
        self.current_input.setValue(last_curr)

        # Info that resume worked + which run we are starting
        QMessageBox.information(
            self,
            "Loaded",
            f"Experiment {self._superid} loaded.\n"
            f"Last point: t={last_seconds}s, V={last_volt:.3f}, I={last_curr:.3f}, "
            f"FR_A={last_frA}, FR_C={last_frC}\n"
            f"Starting new run: {self.current_run}."
        )
        self.status_label.setText(f"Run {self.current_run} started (resumed {self._superid})")

        # 7) 🔥 Ask user for Bias vs Sweep mode
        mode_box = QMessageBox(self)
        mode_box.setWindowTitle("Resume Mode")
        mode_box.setText(
            "How would you like to continue?\n"
            "• Resume bias only\n"
            "• Resume with Sweep file"
        )

        bias_btn  = mode_box.addButton("Bias Only", QMessageBox.ButtonRole.AcceptRole)
        sweep_btn = mode_box.addButton("Sweep File", QMessageBox.ButtonRole.AcceptRole)
        cancel_btn = mode_box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        mode_box.exec()

        clicked = mode_box.clickedButton()

        if clicked is sweep_btn:
            self.load_list_mode_file()
        # bias_btn → just continue
        return


    def _upload(self, raise_errors: bool = False):
        def fail(message, **extra):
            self.status_label.setText(message)
            result = {"success": False, "error": message}
            result.update(extra)
            if raise_errors:
                raise RuntimeError(message)
            return result

        fp = getattr(self, "_csv_path", None)
        if not fp:
            return fail("No CSV path to upload")
        fp = Path(fp)

        if getattr(self, "_csv_file", None) and not self._csv_file.closed:
            try:
                self._csv_file.close()
            except Exception:
                pass

        raw = (self.api_edit.text() or "").strip()
        if not raw:
            return fail("No URL")
        parsed = urlparse(raw if "://" in raw else "https://" + raw)

        if not parsed.netloc:
            return fail("Bad URL")

        token = str(getattr(self, "_api_token", "") or "").strip()
        if not token:
            return fail("API token is missing. Please update the token in the Custom Power Supply Software first.")

        if not self.send_checkbox.isChecked():
            return fail("Send disabled")

        super_id = str(
            getattr(self, "current_experiment", "")
            or getattr(self, "_superid", "")
            or self.superid_edit.text()
            or ""
        ).strip()
        if not super_id:
            return fail("No SuperID is selected for file upload.")
        self.current_experiment = super_id
        self._superid = super_id

        base_url = f"{parsed.scheme}://{parsed.netloc}"
        if self.radio_dcps.isChecked():
            endpoint = base_url + "/rest/filemanagement/v1/Files"
        else:
            endpoint = base_url + "/rest/filemanagement/v1/ElectroChemicalDiagnosticFiles"

        try:
            with open(fp, "rb") as fh:
                file_content = base64.b64encode(fh.read()).decode("ascii")
        except Exception as e:
            return fail(f"Read fail: {str(e).splitlines()[0] if str(e).splitlines() else str(e)}")
    
        payload = {
            "SuperID": super_id,
            "fileName": fp.name,        # <- string filename, not file handle
            "fileContent": file_content # <- base64 string
        }
        
        headers = {
            'Accept': 'application/xml, application/json',
            'Accept-Charset': 'utf-8',
            'Token': token,
        }

        try:
            resp = requests.post(endpoint, json=payload, headers=headers, timeout=30)
            try:
                j = resp.json()
                msg = j.get("message", "")
                code = j.get("code", "")
            except Exception:
                msg, code = resp.text, ""

            if 200 <= resp.status_code < 300:
                message = f"Uploaded {fp.name}: {resp.status_code} {msg}".strip()
                self.status_label.setText(message)
                return {
                    "success": True,
                    "statusCode": resp.status_code,
                    "message": msg,
                    "fileName": fp.name,
                    "superId": super_id,
                }
            if resp.status_code == 407:
                message = f"File Already Exist. Message: {msg}".strip()
                self.status_label.setText(message)
                return {
                    "success": True,
                    "duplicate": True,
                    "statusCode": resp.status_code,
                    "message": msg,
                    "fileName": fp.name,
                    "superId": super_id,
                }

            return fail(
                f"Upload error {resp.status_code} {code} {msg}".strip(),
                statusCode=resp.status_code,
                message=msg,
                code=code,
                fileName=fp.name,
                superId=super_id,
            )
        except Exception as e:
            if raise_errors:
                raise
            return fail(f"Send Fail: {str(e).splitlines()[0] if str(e).splitlines() else str(e)}")
    def _send_data(self):
        ch = self.channel_num

        # 0) only send if checkbox is checked
        if not self.send_checkbox.isChecked():
            self.status_label.setText("Send disabled")
            return

        # 1) skip if the channel is off
        if not getattr(self, "_status", False):
            self.status_label.setText("Idle")
            return

        if hasattr(self, "transport_combo") and self.transport_combo.currentText() == "MQTT":
            self._send_data_mqtt()
            return

        # 2) base URL (typed by user)
        api_url = self.api_edit.text().strip()
        if not api_url:
            self.status_label.setText("No URL")
            return

        # 3) grab this channel’s queued records
        new_rows = self._pending_send
        if not new_rows:
            self.status_label.setText("Up to date")
            return
        # Decide endpoint type based on radio buttons
        # (fallback to previous behavior if radios not present)
        is_lsv = False
        if hasattr(self, "radio_lsv") and hasattr(self, "radio_dcps"):
            is_lsv = self.radio_lsv.isChecked()
    

        # Normalize/parse URL and open connection
        parsed = urlparse(api_url if "://" in api_url else "https://" + api_url)

        if not parsed.netloc:
            self.status_label.setText("Bad URL")
            return
        parsed = urlparse(self.api_edit.text().strip())
        base_url = f"{parsed.scheme}://{parsed.netloc}"
     
        if is_lsv:
            endpoint = base_url +  "/rest/receivedataservice/v1/LSVData"            
        else:
            # DCPS: keep any query string the user added
            endpoint = base_url +  "/rest/receivedataservice/v1/resource/ReceivedData"

        # Choose HTTP/HTTPS
        import http.client
        if parsed.scheme.lower() == "http":
            conn = http.client.HTTPConnection(parsed.netloc)
        else:
            conn = http.client.HTTPSConnection(parsed.netloc)

        # Build payload per selection
        if is_lsv:
            payload = [
            {
                "Ewe": r["Voltage"],
                "I": r["Current"],
                "ReadingID": r["readingid"],
                "FlowRateAnolyte": r["flowrateA"],
                "FlowRateCatholyte": r["flowrateC"],
                "Run": r.get("run", 1),
            }
            for r in new_rows
        ]

            success_label = "LSV"
        else:
            payload = [
            {
                "channel1time": r["Time"],
                "channel1voltage": r["Voltage"],
                "channel1current": r["Current"],
                "readingid": r["readingid"],
                "FlowRateAnolyte": r["flowrateA"],
                "FlowRateCatholyte": r["flowrateC"],
                "Run": r.get("run", 1),
                "voltagedecayrate": r.get("voltagedecayrate"),
                "voltagedecayacceleration": r.get("voltagedecayacceleration"),
                "voltagecurrentderivative": r.get("voltagecurrentderivative"),
                "ProjectID": getattr(self, "project_id", None),
                "TestID": getattr(self, "test_id", None),
            }
            for r in new_rows
        ]

            success_label = "DCPS"

        import json
        body = json.dumps(payload)
        
        headers = {'Accept': '*/*', 'Content-Type': 'application/json'}
        tok = self._api_token
        if tok:
            headers['Token'] = tok
           

        # POST
        try:
            res = requests.post(endpoint, data=body, headers=headers, timeout=10)

            if 200 <= res.status_code < 300:
                from datetime import datetime
                ts = datetime.now().strftime("%H:%M:%S")
                self.status_label.setText(f"Sent {len(new_rows)} @ {ts} to {success_label}")
                self._pending_send.clear()
            else:
                self.status_label.setText(f"Err {res.status_code}")
        except Exception as e:
            # Optionally log e
            self.status_label.setText(f"Send Fail: {str(e).splitlines()[0] if str(e).splitlines() else str(e)}")

    def _send_data_mqtt(self):
        if mqtt_publish is None:
            self.status_label.setText("MQTT unavailable (install paho-mqtt)")
            return

        new_rows = self._pending_send
        if not new_rows:
            self.status_label.setText("Up to date")
            return

        host = (getattr(self, "_web_mqtt_host", "") or self.mqtt_host_edit.text() or "").strip()
        is_lsv = bool(hasattr(self, "radio_lsv") and self.radio_lsv.isChecked())
        base_topic = (
            getattr(self, "_web_mqtt_lsv_live_topic", "") if is_lsv else ""
        ) or (getattr(self, "_web_mqtt_reading_topic", "") or self.mqtt_topic_edit.text() or "").strip()
        if not host:
            self.status_label.setText("MQTT host required")
            return
        if not base_topic:
            self.status_label.setText("MQTT topic required")
            return

        channel = int(getattr(self, "channel_num", 1))
        ch_prefix = f"ch{channel}"

        rack_code = str(getattr(self, "_web_mqtt_rack_code", "") or "rack-02")
        device_key = str(getattr(self, "_web_mqtt_device_key", "") or "ps")

        topic = base_topic
        if not getattr(self, "_web_mqtt_reading_topic", ""):
            base_parts = [p for p in base_topic.strip("/").split("/") if p]
            for part in reversed(base_parts):
                if part.lower().startswith("rack-"):
                    rack_code = part
                    break
            topic = f"helix/{rack_code}/ps"

        auth = None
        user = (getattr(self, "_web_mqtt_username", "") or self.mqtt_user_edit.text() or "").strip()
        pwd = getattr(self, "_web_mqtt_password", "") or self.mqtt_password_edit.text() or ""
        if user:
            auth = {"username": user, "password": pwd}

        try:
            msgs = []
            ts_iso = datetime.datetime.utcnow().isoformat(timespec="milliseconds") + "Z"
            for r in new_rows:
                readingid = r.get("readingid") or self.superid_edit.text().strip()
                if readingid and str(readingid).count("-") < 2:
                    readingid = self.superid_edit.text().strip() or readingid
                msgs.append({
                    "topic": topic,
                    "payload": json.dumps({
                        "rackCode": rack_code,
                        "deviceKey": device_key,
                        "timestamp": ts_iso,
                        "readingid": readingid,
                        "runKind": "LSV" if is_lsv else "DCPS",
                        "run": r.get("run", 1),
                        "readings": [
                            {
                                "channelKey": f"{ch_prefix}-time",
                                "value": r.get("Time"),
                                "unit": "s",
                                "quality": "good",
                            },
                            {
                                "channelKey": f"{ch_prefix}-voltage",
                                "value": r.get("Voltage"),
                                "unit": "V",
                                "quality": "good",
                            },
                            {
                                "channelKey": f"{ch_prefix}-current",
                                "value": r.get("Current"),
                                "unit": "A",
                                "quality": "good",
                            },
                        ],
                    }),
                    "qos": 0,
                    "retain": False,
                })

            mqtt_publish.multiple(
                msgs=msgs,
                hostname=host,
                port=int(getattr(self, "_web_mqtt_port", 0) or self.mqtt_port_spin.value()),
                auth=auth,
            )
            ts = datetime.datetime.now().strftime("%H:%M:%S")
            self.status_label.setText(f"Published {len(new_rows)} @ {ts} to MQTT")
            self._pending_send.clear()
        except Exception as e:
            self.status_label.setText(f"MQTT Fail: {str(e).splitlines()[0] if str(e).splitlines() else str(e)}")

    def _strip_table_padding_rows(self) -> None:
        if not hasattr(self, "table") or self.table is None:
            return
        cols = self.table.columnCount()
        while self.table.rowCount() > 0:
            last = self.table.rowCount() - 1
            if any(self.table.item(last, c) is not None for c in range(cols)):
                break
            self.table.removeRow(last)

    def _add_table_padding_rows(self, count: int = 2) -> None:
        if not hasattr(self, "table") or self.table is None:
            return
        for _ in range(max(0, int(count))):
            self.table.insertRow(self.table.rowCount())

    def load_list_mode_file(self):
        """Load a CSV file containing voltage, current and dwell time steps for list mode operation."""
        file_dialog = QFileDialog(self)
        file_dialog.setNameFilter("CSV Files (*.csv)")
        file_dialog.setWindowTitle("Select Sweep Mode CSV File")
        if file_dialog.exec():
            selected = file_dialog.selectedFiles()
            if selected:
                self.parse_list_mode_file(selected[0])
                # Update status label with filename
                filename = os.path.basename(selected[0])
                self.status_label.setText(f"Loaded: {filename}")
                self.status_label.setStyleSheet("font-weight: bold; color: green;")
                self.sweep_file_radio.setChecked(True)
                self.current_sweep_file_radio.setChecked(True)
                self.logging_interval.setValue(1)

    def parse_list_mode_file(self, filepath, show_message=True):
        self.list_mode_steps = []

        def normalize_key(key: str) -> str:
            return ' '.join(key.strip().split())

        try:
            with open(filepath, 'r', newline='') as f:
                reader = csv.DictReader(f)

                # Normalize headers
                reader.fieldnames = [normalize_key(name) for name in reader.fieldnames]

                for row in reader:
                    # Normalize each key and value
                    row = {normalize_key(k): v.strip() for k, v in row.items()}

                    idx = int(row.get('Index', 0))
                    voltage = float(row.get('Voltage (V)', 0))
                    current_limit = float(row.get('Current Limit (A)', 0))
                    dwell_time = float(row.get('Dwell Time (s)', 0))
                    self.list_mode_steps.append(ListModeStep(idx, voltage, current_limit, dwell_time))
            self.list_mode_loaded = True
            self.loaded_sweep_file_path = filepath
            self.loaded_sweep_file_name = os.path.basename(filepath)
            if show_message:
                QMessageBox.information(self, "Sweep File Loaded",
                                        f"Successfully loaded {len(self.list_mode_steps)} steps.\n\n"
                                        f"Press Start Sweep Button to start the sweep sequence.")

        except Exception as e:
            self.list_mode_loaded = False
            self.loaded_sweep_file_path = None
            self.loaded_sweep_file_name = ""
            self.status_label.setText(f"Error loading sweep file {e}")
            self.status_label.setStyleSheet("font-weight: bold; color: red;")
            if show_message:
                QMessageBox.warning(self, "Sweep Mode Error", f"Failed to load sweep file: {e}")

    def plot_data(self):
        if not self.data:
            return

        # Update buffers (called from append_data – see below)
        if self.ref_time is None:
            self.ref_time = self.data[-1][0]  # last point’s elapsed_sec

        # Only update curves – no clear() needed
        self.voltage_curve.setData(list(self.time_data), list(self.voltage_data))
        self.flowrate_curveA.setData(list(self.time_data), list(self.flowrate_dataA))
        self.flowrate_curveC.setData(list(self.time_data), list(self.flowrate_dataC))
        self.current_curve.setData(list(self.time_data), list(self.current_data))
        self.decay_curve.setData(list(self.time_data), list(self.decay_data))
        self.ohmic_curve.setData(list(self.time_data), list(self.ohmic_data))

    def _update_time_display(self):
        now = time.time()
        # how many seconds since last tick
        dt = now - self._last_update_time
        self._last_update_time = now

    
        # only accumulate when channel is “on” or sweeping
        if self._status and self._file_directory:
            self._accumulated_time += dt
            
        # format HH:MM:SS from accumulated seconds
        total = int(self._accumulated_time)
        h = total // 3600
        m = (total % 3600) // 60
        s = total % 60
        time_str = f"{h:02}:{m:02}:{s:02}"

        self.setExperimentTime(time_str)
    
    def _on_superid_changed(self):
        superid = self.superid_edit.text().strip().split("-", 1)[-1]
        self._obj = self.superid_edit.text().strip().split("-", 1)[0]
        if not superid:
            self.status_label.setText("No Super-ID")
            self.project_id = self.test_id = None
            return
        if superid != self.fields.currentText():
            self.sync_status.setText(f" Not Synced with any ID")
            self.sync_status.setStyleSheet("color: white; font-weight: bold; background-color: #ff6666;")
        parsed = urlparse(self.api_edit.text().strip())
        base_url = f"{parsed.scheme}://{parsed.netloc}"
        url = base_url + "/rest/myservice/v1/MEA/GetAllSuperID"
        #key = None
        headers = {
            'Accept': 'application/xml, application/json',
            'Accept-Charset': 'utf-8',
        }
        tok = getattr(self, '_api_token', None)
        if tok:
            headers['Token'] = tok

        # if you have a bearer token:
        if hasattr(self, "api_key") and self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        self.status_label.setText("Looking up…")
        try:
            r = requests.get(url, headers=headers, timeout=10)
            r.raise_for_status()
            ct = r.headers.get("Content-Type", "").lower()

            found = False
            # ─── XML path ───────────────────────────────────
            if "xml" in ct:
                root = ET.fromstring(r.content)
                # find every <DCPowerSupplyReading> under the root
                for rd in root.findall(".//DCPowerSupplyReading"):
                    rid = rd.findtext("ReadingId")
                    if rid == superid:
                        self.test_id    = rd.findtext("TestID")
                        self.project_id = rd.findtext("ProjectID")
                        found = True
                        break

            # ─── JSON path (optional) ───────────────────────
            elif "json" in ct:
                data = r.json()
                readings = data if isinstance(data, list) else data.get("DCPowerSupplyReadings", [])
                for rd in readings:
                    if rd.get("ReadingId") == superid:
                        self.test_id    = rd.get("TestID")
                        self.project_id = rd.get("ProjectID")
                        found = True
                        break

            else:
                raise ValueError(f"Unsupported content type: {ct}")

            if found:
                self.status_label.setText(f"Project ID: {self.project_id}  Test ID: {self.test_id}")
            else:
                self.status_label.setText("Super-ID not found")

        except Exception as e:
            self.project_id = self.test_id = None
            self.status_label.setText("Lookup failed {e}")
            

    def _on_end_experiment(self, checked=False, mqtt_send_end_status=None, mqtt_prompt_only=False):
        mqtt_context = mqtt_send_end_status is not None or mqtt_prompt_only
        upload_result = {"success": True, "skipped": True}
        step_status_result = {"success": True, "skipped": True}
        if self.output_on:        
                self.output_button.setChecked(False)
                self.toggle_output()   
        self.end_experiment_button.setStyleSheet("background-color: #17a2b8; color: white;")
        self.end_experiment_button.setEnabled(False)
        self.sweep_start_btn.setEnabled(True)
        self.curr_sweep_start_btn.setEnabled(True)
        self._loaded = False
        self._set_data_entry_enabled(True)
        self._send_data()

            # 1) Prepare the confirmation message dynamically
        #experiment_type = "DCPS" if self.radio_dcps.isChecked() else "LSV"
    
        experiment_type = "DCPS" if self.radio_dcps.isChecked() else "LSV"
        confirmation_message = (
            f"Do you want to Send 'End Experiment' Status and File on IMS?\n\n"
            f"SuperID: {self._superid}\n"
            f"Experiment Type: {experiment_type}"
        )

        if mqtt_send_end_status is None and not mqtt_prompt_only:
            reply = QMessageBox.question(
                self,
                "Send to IMS",
                confirmation_message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
        else:
            selected_button = QMessageBox.StandardButton.Yes if mqtt_send_end_status is not False else QMessageBox.StandardButton.No
            msg = QMessageBox(
                QMessageBox.Icon.Question,
                "Send to IMS",
                confirmation_message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                self,
            )
            msg.setDefaultButton(selected_button)
            self._mqtt_end_experiment_dialog = msg
            try:
                if not mqtt_prompt_only:
                    target_button = msg.button(selected_button)
                    if target_button:
                        QTimer.singleShot(2000, target_button.click)
                reply = msg.exec()
            finally:
                self._mqtt_end_experiment_dialog = None
        # If user selects "No", do nothing
        if reply == QMessageBox.StandardButton.Yes:
            # after new CSV & experiment start…
            upload_result = self._upload(raise_errors=mqtt_context)
            if mqtt_context and not upload_result.get("success", False):
                return {
                    "success": False,
                    "error": upload_result.get("error") or "File upload failed.",
                    "upload": upload_result,
                    "stepStatus": step_status_result,
                    "sendEndStatus": True,
                }
            if self.radio_dcps.isChecked():
                step_status_result = self._send_step_status(is_dc=True, is_gc=False,is_lsv = False, is_eis=False, raise_errors=mqtt_context)
                if mqtt_context and not step_status_result.get("success", False):
                    return {
                        "success": False,
                        "error": step_status_result.get("error") or "Step status update failed.",
                        "upload": upload_result,
                        "stepStatus": step_status_result,
                        "sendEndStatus": True,
                    }
                #QTimer.singleShot(10 * 1000, lambda: self._send_step_status(is_dc=False, is_gc=True,is_lsv = False, is_eis=False))
            self.send_superid = self._superid
            
            if self.radio_lsv.isChecked():
                step_status_result = self._send_step_status(False,False,True,False, raise_errors=mqtt_context)
                if mqtt_context and not step_status_result.get("success", False):
                    return {
                        "success": False,
                        "error": step_status_result.get("error") or "Step status update failed.",
                        "upload": upload_result,
                        "stepStatus": step_status_result,
                        "sendEndStatus": True,
                    }
            #self._upload()

            
       

        # schedule the GC step 10 minutes later:
        


        # 4) Clear in‐memory data, table & plots
        self.data.clear()
        self.table.setRowCount(0)
        self.voltage_plot.clear()
        self.flowrate_plot.clear()
        self.current_plot.clear()
        self.decay_plot.clear()
        self.ohmic_res_plot.clear()
        #self.superid_edit.setText("O000-P0000-E0000-M0000")
        #self._superid = None                 
        #self.close_csv_file()
        self._csv_file = None
        self._set_graphs()
        
        # 2) Reset our internal timer
        self._accumulated_time  = 0.0
        self._last_update_time  = time.time()
        self.time_display.setText("00:00:00")
        self._experiment_start_time = datetime.datetime.now()
        return {
            "success": True,
            "sendEndStatus": reply == QMessageBox.StandardButton.Yes,
            "upload": upload_result,
            "stepStatus": step_status_result,
        }
        
    def resolve_mqtt_end_experiment_prompt(self, send_end_status: bool) -> bool:
        msg = getattr(self, "_mqtt_end_experiment_dialog", None)
        if not msg:
            return False
        selected_button = QMessageBox.StandardButton.Yes if send_end_status else QMessageBox.StandardButton.No
        target_button = msg.button(selected_button)
        if not target_button:
            return False
        QTimer.singleShot(0, target_button.click)
        return True
        
    
    def _send_step_status(self, is_dc: bool, is_gc: bool, is_lsv: bool, is_eis: bool, raise_errors: bool = False):
        """
        Send a single JSON payload with the given DC/GC completion flags.
        """
        def fail(message, **extra):
            self.status_label.setText(message)
            result = {"success": False, "error": message}
            result.update(extra)
            if raise_errors:
                raise RuntimeError(message)
            return result

        raw = (self.api_edit.text() or "").strip()
        if not raw:
            return fail("No URL")
        parsed = urlparse(raw if "://" in raw else "https://" + raw)
        if not parsed.netloc:
            return fail("Bad URL")
        base_url = f"{parsed.scheme}://{parsed.netloc}"
        url = base_url + "/rest/filemanagement/v1/Test/StepsStatus"

        super_id = str(
            getattr(self, "_superid", "")
            or getattr(self, "current_experiment", "")
            or self.superid_edit.text()
            or ""
        ).strip()
        if not super_id:
            return fail("No SuperID is selected for Step status.")
        self._superid = super_id
        self.current_experiment = super_id

        payload = {
            "IsDCStepCompleted": is_dc,
            "IsGCStepCompleted": is_gc,
            "IsLSVStepCompleted": is_lsv,
            "IsEISStepCompleted": is_eis,
            "SuperID":            super_id,
            "IsSynced":           True
        }
        
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
        tok = str(getattr(self, "_api_token", "") or "").strip()

        if tok:
            headers['Token'] = tok
            headers['Authorization'] = f"Bearer {tok}"
        else:
            return fail("API token is missing. Please update the token in the Custom Power Supply Software first.")
            
        try:
            r = requests.post(url, data=json.dumps(payload), headers=headers, timeout=10)
            r.raise_for_status()
            message = f"Step status sent: DC={is_dc} GC={is_gc}  LSV={is_lsv} EIS={is_eis} SID={super_id}"
            self.status_label.setText(message)
            return {"success": True, "message": message, "superId": super_id, "statusCode": r.status_code}
        except Exception as e:
            message = f"Step status failed: {str(e).splitlines()[0] if str(e).splitlines() else str(e)}"
            self.status_label.setText(message)
            print("Error sending step status:", e)
            if raise_errors:
                raise RuntimeError(message) from e
            return {"success": False, "error": message, "superId": super_id}


    def _load_values(self):
        """Load experiment values from the API, supporting both XML and JSON responses"""
        self._loaded = True
        parsed = urlparse(self.api_edit.text().strip())
        self.base_url = f"{parsed.scheme}://{parsed.netloc}"
        url = self.base_url + "/rest/myservice/v1/MEA/GetSuperID"
        flag_ims = None
        # unsync previous SuperID so that it could be visible in next load
        #self._post_unsync_status()

        headers = {
            "Accept": "application/xml, application/json",
            "Accept-Charset": "utf-8",
        }
        tok = getattr(self, "_api_token", None)
        if tok:
            headers["Token"] = tok
            headers["Authorization"] = f"Bearer {tok}"

        try:
            self.load_btn.setEnabled(False)
            self.load_btn.setText("Loading...")

            r = requests.get(url, headers=headers, timeout=10)
            r.raise_for_status()
            content_type = r.headers.get("Content-Type", "").lower()

            # Collect items as [{'SuperID': '...', 'isMEASyncedCustom': bool}, ...]
            items = []

            if "xml" in content_type:
                xml_root = ET.fromstring(r.content)
                # Expect items like: <MEA><SuperID>...</SuperID><isMEASyncedCustom>false</isMEASyncedCustom>...</MEA>
                for mea in xml_root.findall(".//MEA"):
                    sid_el = mea.find("SuperID")
                    flag_el = mea.find("IsMEASyncedCustom")
                    if sid_el is None or sid_el.text is None:
                        continue
                    flag = False
                    if flag_el is not None and flag_el.text is not None:
                        flag = str(flag_el.text).strip().lower() == "true"
                    items.append({"SuperID": sid_el.text.strip(), "IsMEASyncedCustom": flag})

            elif "json" in content_type:
                data = r.json()
                # Flexible structures
                if isinstance(data, list):
                    for row in data:
                        sid = (row or {}).get("SuperID")
                        flag = bool((row or {}).get("IsMEASyncedCustom", False))
                        if sid:
                            items.append({"SuperID": sid, "IsMEASyncedCustom": flag})
                elif isinstance(data, dict):
                    rows = []
                    if "MEAs" in data and isinstance(data["MEAs"], list):
                        rows = data["MEAs"]
                    elif "Items" in data and isinstance(data["Items"], list):
                        rows = data["Items"]
                    else:
                        rows = [data]
                    for row in rows:
                        sid = (row or {}).get("SuperID")
                        flag = bool((row or {}).get("IsMEASyncedCustom", False))
                        if sid:
                            items.append({"SuperID": sid, "IsMEASyncedCustom": flag})
            else:
                raise ValueError(f"Unsupported content type: {content_type}")

            # Keep only those where isMEASyncedCustom == False
            unsynced = [x["SuperID"] for x in items if not x.get("IsMEASyncedCustom", False)]

            unsynced.sort(key=lambda s: (s or "").strip().lower())
            
            # Update UI with results
            self.fields.clear()
            self._update_experiments_model(unsynced)
            if unsynced:
                QMessageBox.information(
                    self, "Success",
                    f"Loaded {len(unsynced)} unsynced SuperIDs"
                )
                self.fields.setCurrentIndex(self.fields.count() - 1)
                self._sync_experiment()   # will call server sync (see patch below)
                
            else:
               
                QMessageBox.information(self, "No Data", "No unsynced SuperIDs found")

        except requests.exceptions.RequestException as e:
            QMessageBox.critical(self, "Connection Error", f"Failed to connect to server: {str(e)}")
            
        except ValueError as e:
            QMessageBox.critical(self, "Data Error", f"Failed to parse response: {str(e)}")
           
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Unexpected error: {str(e)}")
            
        finally:
            self.load_btn.setEnabled(True)
            self.load_btn.setText("Load Experiments")
    
    def _post_sync_status(self, raise_errors: bool = False):
        """Mark the currently selected SuperID as synced (IsMEASyncedCustom = true)."""
        current_superid = str(
            self.fields.currentText()
            or getattr(self, "_superid", "")
            or self.superid_edit.text()
            or ""
        ).strip()
        if not current_superid:
            if raise_errors:
                raise RuntimeError("No SuperID is selected to sync.")
            return False

        try:
            raw = (self.api_edit.text() or "").strip()
            parsed = urlparse(raw if "://" in raw else "https://" + raw)
            base_url = f"{parsed.scheme}://{parsed.netloc}"
            url = base_url + "/rest/myservice/v1/MEA/MEASync"

            headers = {"Content-Type": "application/json", "Accept": "application/json"}
            tok = str(getattr(self, "_api_token", "") or "").strip()
            if tok:
                headers["Token"] = tok
                headers["Authorization"] = f"Bearer {tok}"
            elif raise_errors:
                message = "API token is missing. Please update the token in the Custom Power Supply Software first."
                self.status_label.setText(message)
                raise RuntimeError(message)

            # Keep the same IsMEASyncedCustom value we loaded
            custom_flag = None
            if hasattr(self, "_mea_meta"):
                meta = self._mea_meta.get(current_superid, {})
                custom_flag = meta.get("IsMEASyncedIMS")

            self._post_unsync_status()  # unsync previous

            payload = {
                "IsDCStepCompleted": False,
                "IsGCStepCompleted": True,
                "IsLSVStepCompleted": True,
                "IsEISStepCompleted": True,
                "SuperID": current_superid,
                "IsMEASyncedIMS": custom_flag,
                "IsMEASyncedCustom": True
            }
            # If we truly didn't receive the flag during load, don't send it
            if custom_flag is None:
                payload.pop("IsMEASyncedIMS")

            resp = requests.post(url, json=payload, headers=headers, timeout=10)
            if resp.ok:                
                self.previous_synced_superid = current_superid
                return True
            if resp.status_code in {401, 403}:
                message = "Invalid API token. Please update the token in the Custom Power Supply Software."
            else:
                message = f"Failed to sync SuperID: HTTP {resp.status_code} - {resp.text}"
            self.status_label.setText(message)
            if raise_errors:
                raise RuntimeError(message)

        except Exception as e:
            message = str(e).splitlines()[0] if str(e).splitlines() else str(e)
            if "API token" not in message and "Invalid API token" not in message:
                message = f"Sync request failed: {message}"
            self.status_label.setText(message)
            if raise_errors:
                raise RuntimeError(message) from e
        return False

    def _post_unsync_status(self, raise_errors: bool = False):
        """Mark the previously selected SuperID as unsynced (isMEASyncedCustom = false)."""
        try:
            if hasattr(self, "previous_synced_superid") and self.previous_synced_superid:
                raw = (self.api_edit.text() or "").strip()
                parsed = urlparse(raw if "://" in raw else "https://" + raw)
                base_url = f"{parsed.scheme}://{parsed.netloc}"
                url = base_url + "/rest/myservice/v1/MEA/MEASync"

                headers = {"Content-Type": "application/json", "Accept": "application/json"}
                tok = str(getattr(self, "_api_token", "") or "").strip()
                if tok:
                    headers["Token"] = tok
                    headers["Authorization"] = f"Bearer {tok}"
                
                prev_sid = self.previous_synced_superid

                custom_flag = None
                if hasattr(self, "_mea_meta"):
                    meta = self._mea_meta.get(prev_sid, {})
                    custom_flag = meta.get("IsMEASyncedIMS")

                payload = {
                    "IsDCStepCompleted": False,
                    "IsGCStepCompleted": True,
                    "IsLSVStepCompleted": True,
                    "IsEISStepCompleted": True,
                    "SuperID": prev_sid,
                    "IsMEASyncedIMS": custom_flag,
                    "IsMEASyncedCustom": False
                }
                if custom_flag is None:
                    payload.pop("IsMEASyncedIMS")
                
                resp = requests.post(url, json=payload, headers=headers, timeout=10)
                if resp.ok:
                    self.status_label.setText(f"Unsynced {self.previous_synced_superid} ")                   
                else:
                    message = f"Failed to unsync: {resp.status_code} - {resp.text}"
                    self.status_label.setText(message)
                    if raise_errors:
                        raise RuntimeError(message)
        except Exception as e:
            message = f"Unsync request failed: {str(e).splitlines()[0] if str(e).splitlines() else str(e)}"
            self.status_label.setText(message)
            if raise_errors:
                raise RuntimeError(message) from e



            
    def _sync_experiment(self, *args, show_directory_prompt: bool = True, post_status: bool = True, raise_errors: bool = False):
        current_text = self.fields.currentText()
        if current_text:
            self.current_experiment = current_text
            obj = str(getattr(self, "_obj", "") or "").strip()
            if obj and not current_text.startswith(obj + "-"):
                self.superid_edit.setText(obj + "-" + current_text)
            else:
                self.superid_edit.setText(current_text)
            self._superid = current_text.strip()
            self._on_superid_changed()
            if show_directory_prompt and not self._file_directory:
                self.handle_set_directory()
            if post_status:
                self._post_sync_status(raise_errors=raise_errors)

            self.sync_status.setText(f"🟢 Synced ID: {current_text}")
            self.sync_status.setStyleSheet("color: green; font-weight: bold;")
            self.fields.setStyleSheet("background-color: #eaffea;")  # Light green    
            log_event(f"Application Synced with {self._superid} at {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    def _update_experiments_model(self, items):
        """Update combobox items and the completer’s source in one place."""
        self._all_superids = items[:]  # keep a copy for any future logic
        self.fields.blockSignals(True)
        self.fields.clear()
        self.fields.addItems(items)
        self.fields.blockSignals(False)
        # refresh completer model
        self._experiments_model.setStringList(items)


    def _on_fields_return_pressed(self):
        """When user types a number/text and presses Enter, pick the best match and sync."""
        text = self.fields.lineEdit().text().strip()
        if not text:
            return
        # 1) exact match
        idx = self.fields.findText(text, Qt.MatchFlag.MatchFixedString)
        if idx == -1:
            # 2) first 'contains' match (case-insensitive)
            lowered = text.lower()
            idx = next((i for i in range(self.fields.count())
                    if lowered in self.fields.itemText(i).lower()), -1)
        if idx != -1:
            self.fields.setCurrentIndex(idx)
            self._sync_experiment()

    def _open_token_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Update API Token")
        lay = QVBoxLayout(dlg)

        inp = QLineEdit(dlg)
        inp.setEchoMode(QLineEdit.EchoMode.Password)  # PyQt6 compatible
        inp.setPlaceholderText("Enter new API token")
        lay.addWidget(QLabel("Enter a new token (will be used across the app):", dlg))
        lay.addWidget(inp)

        # PyQt6 compatible button box
        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel, 
            parent=dlg
        )
        lay.addWidget(btns)
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            token = inp.text().strip()
            if not token:
                QMessageBox.warning(self, "Invalid Token", "Token cannot be empty.")
                return
            self._api_token = token
            self._save_token_secure(token)   # <-- persist encrypted
            self.status_label.setText("🔐 Token saved securely")


    def _set_data_entry_enabled(self, enabled: bool) -> None:
        """
        Enable/disable key UI controls while an experiment is running, etc.

        Controls affected:
        - fields (QComboBox)
        - superid_edit (QLineEdit)
        - set_filename_btn (QPushButton)
        - set_directory_btn (QPushButton)
        - api_edit (QLineEdit)
        - send_checkbox (QCheckBox)
        - radio_dcps (QRadioButton)
        - radio_lsv (QRadioButton)
        """
        self._send_data()
        # NOTE: Do not disable API/MQTT credential fields; users may need to correct mistakes
        # while a run is active.
        widgets = [
            self.fields,
            self.superid_edit,
            self.set_filename_btn,
            self.set_directory_btn,
            self.radio_dcps,
            self.radio_lsv,
            self.load_btn,
            #self.token_btn,
            self.resume_btn,
            self.clear_btn,
            self.load_sweep_btn,            
            self.sweep_start_btn,
            self.curr_sweep_start_btn,
        ]

        for w in widgets:
            # Guard against any None that might exist during early init
            if w is not None:
                w.setEnabled(enabled)

    def _ensure_app_dir(self):
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(APP_DIR, 0o700)
            except Exception:
                pass
        except Exception:
            pass

    def _get_fernet(self):
        self._ensure_app_dir()
        if not KEY_FILE.exists():
            key = Fernet.generate_key()
            KEY_FILE.write_bytes(key)
            try:
                os.chmod(KEY_FILE, 0o600)
            except Exception:
                pass
        else:
            key = KEY_FILE.read_bytes()
        return Fernet(key)

    def _save_token_secure(self, token: str):
        try:
            f = self._get_fernet()
            TOKEN_FILE.write_bytes(f.encrypt(token.encode("utf-8")))
            log_event(f"New Token added at {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            try:
                os.chmod(TOKEN_FILE, 0o600)
            except Exception:
                pass
        except Exception:
            pass

    def _load_token_secure(self):
        try:
            if TOKEN_FILE.exists() and KEY_FILE.exists():
                f = self._get_fernet()
                return f.decrypt(TOKEN_FILE.read_bytes()).decode("utf-8")
        except Exception:
            pass
        return None

    def _save_endpoint_secure(self, endpoint: str):
        try:
            f = self._get_fernet()
            ENDPOINT_FILE.write_bytes(f.encrypt(endpoint.encode("utf-8")))
            try:
                os.chmod(ENDPOINT_FILE, 0o600)
            except Exception:
                pass
        except Exception:
            pass

    def _load_endpoint_secure(self):
        try:
            if ENDPOINT_FILE.exists() and KEY_FILE.exists():
                f = self._get_fernet()
                return f.decrypt(ENDPOINT_FILE.read_bytes()).decode("utf-8")
        except Exception:
            pass
        return None

    def _save_mqtt_config_secure(self, config: dict) -> None:
        try:
            f = self._get_fernet()
            raw = json.dumps(config, indent=2).encode("utf-8")
            MQTT_CONFIG_FILE.write_bytes(f.encrypt(raw))
            try:
                os.chmod(MQTT_CONFIG_FILE, 0o600)
            except Exception:
                pass
        except Exception:
            pass

    def _load_mqtt_config_secure(self):
        try:
            if MQTT_CONFIG_FILE.exists() and KEY_FILE.exists():
                f = self._get_fernet()
                raw = f.decrypt(MQTT_CONFIG_FILE.read_bytes()).decode("utf-8")
                return json.loads(raw)
        except Exception:
            pass
        return None

    def _persist_mqtt_config(self) -> None:
        # Persist even if transport isn't MQTT, so it's ready when user switches.
        try:
            cfg = {
                "host": (self.mqtt_host_edit.text() or "").strip(),
                "port": int(self.mqtt_port_spin.value()),
                "base_topic": (self.mqtt_topic_edit.text() or "").strip(),
                "username": (self.mqtt_user_edit.text() or "").strip(),
                "password": self.mqtt_password_edit.text() or "",
            }
            self._save_mqtt_config_secure(cfg)
            self._saved_mqtt_config = cfg
        except Exception:
            pass
    
    def _persist_endpoint(self):
        endpoint = (self.api_edit.text() or "").strip()
        if not endpoint:
            QMessageBox.warning(self, "Invalid Endpoint", "Endpoint URL cannot be empty.")
            return
        self._save_endpoint_secure(endpoint)
        # Keep any runtime paths in sync
        self.status_label.setText(f"API endpoint saved")


    def _set_graphs(self):
        # NEW: persistent data buffers + curves
        self.max_plot_points = 5000                 # ~1–2 h at 1 Hz, adjust as needed
        self.time_data = deque(maxlen=self.max_plot_points)
        self.voltage_data = deque(maxlen=self.max_plot_points)
        self.flowrate_dataA    = deque(maxlen=self.max_plot_points)
        self.flowrate_dataC    = deque(maxlen=self.max_plot_points)
        self.current_data = deque(maxlen=self.max_plot_points)
        self.decay_data = deque(maxlen=self.max_plot_points)
        self.decay_accel_data = deque(maxlen=self.max_plot_points)
        self.ohmic_data = deque(maxlen=self.max_plot_points)
        self.ref_time = None

        color = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b'][ (self.channel_num-1) % 6 ]

        self.voltage_curve = self.voltage_plot.plot(pen=pg.mkPen(color, width=2), name="Voltage (V)")
        self.flowrate_curveA = self.flowrate_plot.plot(pen=pg.mkPen("#f4e514", width=2), name="Flow Rate (mL/min) ")
        self.flowrate_curveC = self.flowrate_plot.plot(pen=pg.mkPen('#d62728', width=2), name="Flow Rate (mL/min) ")
        self.current_curve = self.current_plot.plot(pen=pg.mkPen(color, width=2), name="Current (mA)")
        self.decay_curve = self.decay_plot.plot(pen=pg.mkPen(color, width=2), name="Decay Rate (V/s)")
        self.ohmic_curve = self.ohmic_res_plot.plot(pen=pg.mkPen(color, width=2), name="Ohmic R (Ω)")

    def on_flow_rate_changedA(self, value: float):
        self.flow_rateA = value
        # optional: print or log it
        # print("Flow rate set to:", self.flow_rateA)
    def on_flow_rate_changedC(self, value: float):
        self.flow_rateC = value

    def show_status_by_code(self, resp, success_msg="✅ Success"):
        """
        Use this everywhere you have resp.status_code.
        Shows simple message from STATUS_MSG; fallback if code not mapped.
        """
        code = getattr(resp, "status_code", None)
        if code is None:
            self.status_label.setText("❌ Unknown response from server.")
            return

        if 200 <= code < 300:
            self.status_label.setText(success_msg)
            return

        self.status_label.setText(self.STATUS_MSG.get(code, f"❌ Request failed (HTTP {code})."))

        

class PowerSupplyPanel(QWidget):
    """Power supply control panel with multiple channels."""
    # signal to push directory changes back down to ChannelPanels
    #directoryUpdated = pyqtSignal(int, str)

    def __init__(self, num_channels: int = 3, parent=None):
        super().__init__(parent)
        self.num_channels = num_channels
        self.instrument_model = ""          # filled by main_window after driver connects
        self._init_ui()
        self.data = []  # (timestamp, channel, voltage, current)
        

    def _init_ui(self):
                
# 1) Create a root horizontal layout and set it on self
        main_layout = QHBoxLayout(self)
        self.setLayout(main_layout)

        # 2) Build your left‐side container of ChannelTabs
        left_container = QWidget()
        left_layout = QVBoxLayout(left_container)
        left_container.setLayout(left_layout)

        self.channel_tabs = QTabWidget()
        self.channel_panels = []

        for i in range(1, self.num_channels + 1):
            panel = ChannelPanel(i, parent=self)
            self.channel_panels.append(panel)
            self.channel_tabs.addTab(panel, f"Channel {i}")

        left_layout.addWidget(self.channel_tabs)

        # 3) Add the left‐side container into the root layout
        main_layout.addWidget(left_container, stretch=1)
        
        # Set size policy
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    
    @pyqtSlot(int)
    def handle_sweep_stopped(self, channel_num: int):
        """Reset accumulated time for this channel when sweep is stopped."""
        self._accumulated_time[channel_num] = 0.0
        # Also update the display immediately
        self.channel_panels[channel_num-1].setExperimentTime("00:00:00")

    def on_channel_directory_changed(self, channel_num: int, directory: str):
        """Keep our own dict up to date when user picks in a ChannelPanel."""
        self._csv_directory[channel_num] = directory
        # If you want to auto-create the CSV as soon as they pick:
        # self.create_csv(channel_num)



