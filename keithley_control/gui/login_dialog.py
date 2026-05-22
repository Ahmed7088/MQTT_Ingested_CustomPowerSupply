import traceback
import os
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, 
                             QLabel, QLineEdit, QPushButton, QFrame,
                             QApplication, QMessageBox)
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QFont, QPixmap, QIcon

from keithley_control.auth.hardware import generate_device_id
from keithley_control.auth.db_auth import DatabaseAuthenticator, AuthError

class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Keithley Control - Login")
        self.setFixedSize(450, 480)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.setStyleSheet("""
            QDialog {
                background-color: #F7F9FC;
            }
            QLabel#TitleLabel {
                font-size: 16pt;
                font-weight: bold;
                color: #2C3E50;
            }
            QLabel#SubTitleLabel {
                font-size: 10pt;
                color: #7f8c8d;
                margin-bottom: 5px;
            }
            QLabel#InfoLabel {
                font-size: 8pt;
                color: #b2bec3;
            }
            QLineEdit {
                padding: 8px;
                font-size: 11pt;
                border: 1px solid #BDC3C7;
                border-radius: 4px;
                background-color: #FFFFFF;
            }
            QLineEdit:focus {
                border: 1px solid #17a2b8;
            }
            QPushButton#LoginButton {
                background-color: #17a2b8;
                color: white;
                font-size: 11pt;
                font-weight: bold;
                padding: 10px;
                border-radius: 4px;
                border: none;
            }
            QPushButton#LoginButton:hover {
                background-color: #138496;
            }
            QPushButton#LoginButton:pressed {
                background-color: #117a8b;
            }
        """)

        self.db_auth = None
        self.device_id = generate_device_id()
        self.authenticated = False

        self._setup_ui()
        self._init_auth()

    def _setup_ui(self):
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(40, 30, 40, 10)
        main_layout.setSpacing(15)
        self.setLayout(main_layout)

        # Logo
        logo_label = QLabel()
        logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # Determine paths dynamically
        # Since this executes in main project root or keithley_control script, we try to find the icon:
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "installer", "windows", "resources", "app.ico")
        if os.path.exists(icon_path):
            pixmap = QIcon(icon_path).pixmap(QSize(64, 64))
            logo_label.setPixmap(pixmap)
        main_layout.addWidget(logo_label)

        # Title
        title = QLabel("Power Supply Control")
        title.setObjectName("TitleLabel")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title)
        
        subtitle = QLabel("Sign in to your account")
        subtitle.setObjectName("SubTitleLabel")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(subtitle)

        # Status Label (Hidden by default)
        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setStyleSheet("color: #e74c3c; font-weight: bold;")
        self.status_label.hide()
        main_layout.addWidget(self.status_label)

        # Username
        self.user_input = QLineEdit()
        self.user_input.setPlaceholderText("Username")
        main_layout.addWidget(self.user_input)

        # Password
        self.pass_input = QLineEdit()
        self.pass_input.setPlaceholderText("Password")
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        main_layout.addWidget(self.pass_input)

        main_layout.addSpacing(10)

        # Login button
        self.login_btn = QPushButton("Login")
        self.login_btn.setObjectName("LoginButton")
        self.login_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.login_btn.clicked.connect(self._handle_login)
        main_layout.addWidget(self.login_btn)

        main_layout.addStretch()

        # Detailed Information Area
        info_layout = QVBoxLayout()
        info_layout.setSpacing(2)
        
        req_label = QLabel("Powered by Inov8")
        req_label.setObjectName("InfoLabel")
        req_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(req_label)

        # Device ID Display (subtle)
        device_label = QLabel(f"Hardware Lock ID: {self.device_id[:12]}...")
        device_label.setStyleSheet("color: #b2bec3; font-size: 8pt;")
        device_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(device_label)
        
        copy_label = QLabel("© 2026 Inovat8. All Rights Reserved.")
        copy_label.setObjectName("InfoLabel")
        copy_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(copy_label)

        main_layout.addLayout(info_layout)

        
    def _show_error(self, message: str):
        self.status_label.setText(message)
        self.status_label.setStyleSheet("color: #e74c3c; font-weight: bold;")
        self.status_label.show()
        
    def _show_info(self, message: str):
        self.status_label.setText(message)
        self.status_label.setStyleSheet("color: #17a2b8; font-weight: bold;")
        self.status_label.show()

    def _init_auth(self):
        try:
            self.db_auth = DatabaseAuthenticator()
        except AuthError as e:
            self._show_error("Database configuration error.")
            
    def _handle_login(self):
        username = self.user_input.text().strip()
        password = self.pass_input.text().strip()

        if not username or not password:
            self._show_error("Username and password cannot be empty.")
            return

        if not self.db_auth:
            try:
                 self.db_auth = DatabaseAuthenticator()
            except AuthError as e:
                 self._show_error("Cannot connect to Database.")
                 return

        self.login_btn.setEnabled(False)
        self.login_btn.setText("Authenticating...")
        self._show_info("Connecting to server...")
        QApplication.processEvents() # Force UI update before blocking DB call
        
        # Check for localadmin bypass first
        if username.lower() == "localadmin":
            result = self.db_auth.authenticate_local_admin(password)
        else:
            # Regular server authentication
            result = self.db_auth.authenticate_user(username, password, self.device_id)
            
            # If server connection fails, offer local login fallback
            if not result.get("success") and "Database Error" in result.get("message", ""):
                reply = QMessageBox.question(
                    self, "Connection Error",
                    "Could not connect to the authentication server. Would you like to try logging in with the Local Admin password?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                )
                if reply == QMessageBox.StandardButton.Yes:
                    self._show_info("Current mode: Local Authentication")
                    result = self.db_auth.authenticate_local_admin(password)

        self.login_btn.setEnabled(True)
        self.login_btn.setText("Login")

        if result.get("success"):
            self.authenticated = True
            self.is_admin = result.get("is_admin", False)
            self.accept()
        else:
            self._show_error(result.get("message", "Unknown error occurred."))
            self.pass_input.clear()
            self.pass_input.setFocus()

