from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, 
                             QTableWidget, QTableWidgetItem, QPushButton, 
                             QLabel, QLineEdit, QDialog, QFormLayout, 
                             QMessageBox, QHeaderView, QDateEdit, QComboBox, QSizePolicy)
from PyQt6.QtCore import Qt, QDate
from datetime import datetime

class UserDialog(QDialog):
    def __init__(self, parent=None, user_data=None):
        super().__init__(parent)
        self.user_data = user_data
        self.setWindowTitle("Add User" if not user_data else "Edit User")
        self.setup_ui()

    def setup_ui(self):
        layout = QFormLayout(self)
        
        self.username_input = QLineEdit()
        if self.user_data:
            self.username_input.setText(self.user_data.get('username', ''))
        layout.addRow("Username:", self.username_input)
        
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setPlaceholderText("(Leave blank to keep current)" if self.user_data else "")
        layout.addRow("Password:", self.password_input)
        
        self.sub_end_input = QDateEdit()
        self.sub_end_input.setCalendarPopup(True)
        if self.user_data and self.user_data.get('subscription_end_date'):
            # handle both string and datetime
            dt = self.user_data['subscription_end_date']
            if isinstance(dt, str):
                try:
                    dt = datetime.fromisoformat(dt.replace('Z', '+00:00'))
                except:
                    dt = datetime.now()
            self.sub_end_input.setDate(QDate(dt.year, dt.month, dt.day))
        else:
            self.sub_end_input.setDate(QDate.currentDate().addMonths(1))
        layout.addRow("Sub End Date:", self.sub_end_input)
        
        self.is_admin_cb = QPushButton("Is Admin: No")
        self.is_admin_cb.setCheckable(True)
        if self.user_data and self.user_data.get('is_admin'):
            self.is_admin_cb.setChecked(True)
            self.is_admin_cb.setText("Is Admin: Yes")
        
        self.is_admin_cb.clicked.connect(lambda: self.is_admin_cb.setText(f"Is Admin: {'Yes' if self.is_admin_cb.isChecked() else 'No'}"))
        layout.addRow("Role:", self.is_admin_cb)

        buttons = QHBoxLayout()
        save_btn = QPushButton("Save")
        save_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        layout.addRow(buttons)

    def get_data(self):
        return {
            "username": self.username_input.text().strip(),
            "password": self.password_input.text().strip(),
            "sub_end": self.sub_end_input.date().toPyDate().isoformat(),
            "is_admin": self.is_admin_cb.isChecked()
        }

class DatabaseConfigDialog(QDialog):
    def __init__(self, db_auth, parent=None):
        super().__init__(parent)
        self.db_auth = db_auth
        self.setWindowTitle("Database Settings")
        self.setup_ui()

    def setup_ui(self):
        layout = QFormLayout(self)
        
        self.db_type_input = QComboBox()
        self.db_type_input.addItems(["mysql", "postgresql"])
        self.db_type_input.setCurrentText(self.db_auth.db_type)
        layout.addRow("DB Type:", self.db_type_input)
        
        self.host_input = QLineEdit(self.db_auth.host)
        layout.addRow("Host:", self.host_input)
        
        self.port_input = QLineEdit(str(self.db_auth.port))
        layout.addRow("Port:", self.port_input)
        
        self.user_input = QLineEdit(self.db_auth.user)
        layout.addRow("User:", self.user_input)
        
        self.password_input = QLineEdit(self.db_auth.password)
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addRow("Password:", self.password_input)
        
        self.database_input = QLineEdit(self.db_auth.database)
        layout.addRow("Database:", self.database_input)
        
        buttons = QHBoxLayout()
        save_btn = QPushButton("Save & Reconnect")
        save_btn.clicked.connect(self.handle_save)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        layout.addRow(buttons)

    def handle_save(self):
        try:
            self.db_auth.update_config(
                db_type=self.db_type_input.currentText(),
                host=self.host_input.text().strip(),
                port=self.port_input.text().strip(),
                user=self.user_input.text().strip(),
                password=self.password_input.text(),
                database=self.database_input.text().strip()
            )
            QMessageBox.information(self, "Success", "Database configuration updated and secured.")
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to update config: {e}")

class LocalPasswordDialog(QDialog):
    def __init__(self, db_auth, parent=None):
        super().__init__(parent)
        self.db_auth = db_auth
        self.setWindowTitle("Change Local Admin Password")
        self.setup_ui()

    def setup_ui(self):
        layout = QFormLayout(self)
        
        self.new_pass = QLineEdit()
        self.new_pass.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addRow("New Password:", self.new_pass)
        
        self.confirm_pass = QLineEdit()
        self.confirm_pass.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addRow("Confirm Password:", self.confirm_pass)
        
        buttons = QHBoxLayout()
        save_btn = QPushButton("Update Password")
        save_btn.clicked.connect(self.handle_save)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        layout.addRow(buttons)

    def handle_save(self):
        p1 = self.new_pass.text().strip()
        p2 = self.confirm_pass.text().strip()
        
        if not p1:
             QMessageBox.warning(self, "Error", "Password cannot be empty.")
             return
        if p1 != p2:
             QMessageBox.warning(self, "Error", "Passwords do not match.")
             return
             
        try:
            self.db_auth.update_local_admin_password(p1)
            QMessageBox.information(self, "Success", "Local admin password updated and secured.")
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to update: {e}")

class UserManagementPanel(QWidget):
    def __init__(self, db_auth, parent=None):
        super().__init__(parent)
        self.db_auth = db_auth
        self.setup_ui()
        self.refresh_users()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        
        header = QHBoxLayout()
        title = QLabel("User Management")
        title.setStyleSheet("font-size: 14pt; font-weight: bold;")
        header.addWidget(title)
        
        add_btn = QPushButton("Add New User")
        add_btn.clicked.connect(self.add_user)
        header.addStretch()
        header.addWidget(add_btn)
        
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_users)
        header.addWidget(refresh_btn)

        db_settings_btn = QPushButton("⚙️ Database Settings")
        db_settings_btn.clicked.connect(self.open_db_settings)
        header.addWidget(db_settings_btn)

        local_admin_pwd_btn = QPushButton("🛡️ Local Password")
        local_admin_pwd_btn.setToolTip("Change the offline local admin password")
        local_admin_pwd_btn.clicked.connect(self.change_local_password)
        header.addWidget(local_admin_pwd_btn)
        
        layout.addLayout(header)
        
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["ID", "Username", "Hardware Lock", "Sub Expire", "Status", "Actions"])

        # Make sure action buttons are fully visible inside cells
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.verticalHeader().setMinimumWidth(40)
        self.table.horizontalHeader().setMinimumHeight(28)
        
        # Adjust column sizing
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents) # ID
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)      # Username
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)          # Hardware Lock
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents) # Sub Expire
        header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)      # Status
        header_view.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)            # Actions
        self.table.setColumnWidth(5, 280) # Ensure enough space for 3 buttons
        
        layout.addWidget(self.table)

    def refresh_users(self):
        try:
            users = self.db_auth.get_all_users()
            self.table.setRowCount(len(users))
            for i, user in enumerate(users):
                self.table.setItem(i, 0, QTableWidgetItem(str(user['id'])))
                self.table.setItem(i, 1, QTableWidgetItem(user['username']))
                self.table.setItem(i, 2, QTableWidgetItem(user.get('device_id') or "Unlocked"))
                
                sub_date = user.get('subscription_end_date')
                if isinstance(sub_date, datetime):
                    sub_date = sub_date.strftime("%Y-%m-%d")
                self.table.setItem(i, 3, QTableWidgetItem(str(sub_date)))
                
                status_text = "Active" if user.get('is_active', True) else "Inactive"
                if user.get('is_admin'):
                    status_text += " (Admin)"
                self.table.setItem(i, 4, QTableWidgetItem(status_text))
                
                # Actions
                actions_widget = QWidget()
                actions_layout = QHBoxLayout(actions_widget)
                actions_layout.setContentsMargins(5, 2, 5, 2)
                actions_layout.setSpacing(6)
                
                edit_btn = QPushButton("Edit")
                edit_btn.setMinimumHeight(26)
                edit_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                edit_btn.clicked.connect(lambda _, u=user: self.edit_user(u))
                
                unlock_btn = QPushButton("Unlock HW")
                unlock_btn.setMinimumHeight(26)
                unlock_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                unlock_btn.setToolTip("Allow login from NEW hardware")
                unlock_btn.clicked.connect(lambda _, u=user: self.unlock_hardware(u))
                
                delete_btn = QPushButton("Delete")
                delete_btn.setMinimumHeight(26)
                delete_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                delete_btn.setStyleSheet("background-color: #e74c3c;")
                delete_btn.clicked.connect(lambda _, u=user: self.delete_user(u))
                
                actions_layout.addWidget(edit_btn)
                actions_layout.addWidget(unlock_btn)
                actions_layout.addWidget(delete_btn)
                
                self.table.setCellWidget(i, 5, actions_widget)
                self.table.setRowHeight(i, 40)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to fetch users: {e}")

    def add_user(self):
        dialog = UserDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            if not data['username'] or not data['password']:
                QMessageBox.warning(self, "Warning", "Username and Password required.")
                return
            try:
                self.db_auth.create_user(data['username'], data['password'], data['sub_end'], data['is_admin'])
                self.refresh_users()
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to create user: {e}")

    def edit_user(self, user):
        dialog = UserDialog(self, user)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            try:
                # Update only if fields changed (simplification)
                self.db_auth.update_user(
                    user['id'], 
                    username=data['username'], 
                    password=data['password'] if data['password'] else None,
                    sub_end_date=data['sub_end'],
                    is_admin=data['is_admin']
                )
                self.refresh_users()
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to update user: {e}")

    def unlock_hardware(self, user):
        reply = QMessageBox.question(self, "Confirm Unlock", 
                                   f"Are you sure you want to clear the hardware lock for {user['username']}?",
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            try:
                self.db_auth.clear_hardware_lock(user['id'])
                self.refresh_users()
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to unlock: {e}")

    def delete_user(self, user):
        if user['username'].lower() == 'admin':
             QMessageBox.warning(self, "Stopped", "Cannot delete the protection 'admin' account.")
             return
             
        reply = QMessageBox.question(self, "Confirm Delete", 
                                   f"Are you sure you want to delete user {user['username']}?",
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            try:
                self.db_auth.delete_user(user['id'])
                self.refresh_users()
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to delete: {e}")

    def open_db_settings(self):
        dialog = DatabaseConfigDialog(self.db_auth, self)
        dialog.exec()

    def change_local_password(self):
        dialog = LocalPasswordDialog(self.db_auth, self)
        dialog.exec()
