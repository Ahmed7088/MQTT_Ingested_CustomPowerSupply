"""Main entry point for the Power Supply Control application."""

import os
import sys

# Add the project root directory to Python path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from PyQt6.QtWidgets import QApplication, QDialog, QPushButton, QProxyStyle, QStyle
from PyQt6.QtCore import QObject, QEvent, Qt
from PyQt6.QtGui import QPainter, QColor, QPen
from keithley_control.gui.main_window import MainWindow

def _apply_styles(app: QApplication):
    app.setStyleSheet("""
    QWidget {
        background-color: #F8F9FA;
        color: #1a1a1a;
        font-family: "Segoe UI", "Roboto", "Inter", sans-serif;
        font-size: 10pt;
    }

    QMainWindow {
        background-color: #E8EAED;
    }

    /* === LABELS === */
    QLabel {
        background-color: transparent;
        padding: 3px 5px;
        color: #2C3E50;
        font-size: 10pt;
    }

    /* Default: don't clip long label text */
    QLabel {
        qproperty-wordWrap: true;
    }

    QLabel[class="section-header"] {
        font-size: 11pt;
        font-weight: 600;
        color: #1976D2;
        padding: 8px 4px 4px 4px;
        background-color: transparent;
    }

    /* Scientific data output label - highlighted for visibility */
    QLabel#LOutput {
        background-color: #E8F5E9;
        border: 2px solid #4CAF50;
        border-left: 4px solid #2E7D32;
        padding: 6px 10px;
        border-radius: 4px;
        color: #1B5E20;
        font-weight: 600;
        font-family: "Consolas", "Monaco", monospace;
        font-size: 10.5pt;
    }

    /* Status indicators */
    QLabel[class="status-label"] {
        padding: 4px 8px;
        border-radius: 3px;
        font-weight: 500;
        font-size: 9.5pt;
    }

    QLabel[status="connected"] {
        background-color: #E8F5E9;
        color: #2E7D32;
        border: 1px solid #4CAF50;
    }

    QLabel[status="disconnected"] {
        background-color: #FFEBEE;
        color: #C62828;
        border: 1px solid #EF5350;
    }

    QLabel[status="running"] {
        background-color: #FFF3E0;
        color: #E65100;
        border: 1px solid #FF9800;
    }

    /* === INPUT FIELDS === */
    QLineEdit {
        background-color: #FFFFFF;
        border: 1px solid #CFD8DC;
        padding: 5px 8px;
        border-radius: 4px;
        selection-background-color: #64B5F6;
        selection-color: white;
    }

    QLineEdit:focus {
        border: 2px solid #1976D2;
        background-color: #FAFAFA;
    }

    QLineEdit:disabled {
        background-color: #F5F5F5;
        color: #9E9E9E;
        border: 1px solid #E0E0E0;
    }

    QLineEdit[readOnly="true"] {
        background-color: #ECEFF1;
        border: 1px solid #B0BEC5;
        color: #37474F;
    }

    /* === SPINBOXES (Scientific Parameters) === */
    QDoubleSpinBox, QSpinBox {
        background-color: #FFFFFF;
        border: 1px solid #CFD8DC;
        border-radius: 4px;
        padding-left: 6px;
        padding-right: 28px;
        padding-top: 4px;
        padding-bottom: 4px;
        font-family: "Consolas", "Courier New", monospace;
        font-size: 10pt;
        selection-background-color: #64B5F6;
    }

    QDoubleSpinBox:focus, QSpinBox:focus {
        border: 2px solid #1976D2;
        background-color: #FAFAFA;
    }

    QDoubleSpinBox:disabled, QSpinBox:disabled {
        background-color: #F5F5F5;
        color: #9E9E9E;
        border: 1px solid #E0E0E0;
    }

    QAbstractSpinBox::up-button {
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 22px;
        background-color: #ECEFF1;
        border-left: 1px solid #CFD8DC;
        border-top-right-radius: 3px;
    }

    QAbstractSpinBox::up-button:hover {
        background-color: #CFD8DC;
    }

    QAbstractSpinBox::down-button {
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 22px;
        background-color: #ECEFF1;
        border-left: 1px solid #CFD8DC;
        border-bottom-right-radius: 3px;
    }

    QAbstractSpinBox::down-button:hover {
        background-color: #CFD8DC;
    }

    /* Arrow glyphs are drawn by the app style (see _SpinBoxPlusMinusStyle). */
    QAbstractSpinBox::up-arrow { }
    QAbstractSpinBox::down-arrow { }

    /* === COMBO BOXES === */
    QComboBox {
        background-color: #FFFFFF;
        border: 1px solid #CFD8DC;
        padding: 5px 8px;
        border-radius: 4px;
        min-height: 22px;
    }

    QComboBox:focus {
        border: 2px solid #1976D2;
    }

    QComboBox:disabled {
        background-color: #F5F5F5;
        color: #9E9E9E;
        border: 1px solid #E0E0E0;
    }

    QComboBox::drop-down {
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 20px;
        border-left: 1px solid #CFD8DC;
        background-color: #ECEFF1;
        border-top-right-radius: 3px;
        border-bottom-right-radius: 3px;
    }

    QComboBox::drop-down:hover {
        background-color: #CFD8DC;
    }

    QComboBox QAbstractItemView {
        background-color: #FFFFFF;
        border: 2px solid #1976D2;
        selection-background-color: #1976D2;
        selection-color: white;
        outline: none;
    }

    /* === BUTTONS === */

    /* Primary action buttons (Start/Run operations) */
    QPushButton {
        background-color: #1976D2;
        color: white;
        border: none;
        padding: 8px 16px;
        border-radius: 5px;
        font-weight: 600;
        min-height: 28px;
        font-size: 10pt;
    }

    QPushButton:hover {
        background-color: #1565C0;
    }

    QPushButton:pressed {
        background-color: #0D47A1;
    }

    QPushButton:disabled {
        background-color: #E0E0E0;
        color: #9E9E9E;
        border: 1px solid #BDBDBD;
    }

    /* Buttons embedded inside tables: tighten padding so text doesn't clip */
    QTableWidget QPushButton, QTableView QPushButton {
        padding: 4px 10px;
        min-height: 22px;
        font-size: 9.5pt;
    }

    /* Start/Resume buttons - Green for GO actions */
    QPushButton[action="start"],
    QPushButton#StartSweep {
        background-color: #388E3C;
    }

    QPushButton[action="start"]:hover,
    QPushButton#StartSweep:hover {
        background-color: #2E7D32;
    }

    QPushButton[action="start"]:pressed,
    QPushButton#StartSweep:pressed {
        background-color: #1B5E20;
    }

    /* Pause buttons - Amber for WAIT actions */
    QPushButton[action="pause"],
    QPushButton#Pause {
        background-color: #F57C00;
    }

    QPushButton[action="pause"]:hover,
    QPushButton#Pause:hover {
        background-color: #E65100;
    }

    QPushButton[action="pause"]:pressed,
    QPushButton#Pause:pressed {
        background-color: #BF360C;
    }

    /* Stop/Abort buttons - Red for STOP actions */
    QPushButton[action="stop"],
    QPushButton#StopSweep {
        background-color: #D32F2F;
    }

    QPushButton[action="stop"]:hover,
    QPushButton#StopSweep:hover {
        background-color: #C62828;
    }

    QPushButton[action="stop"]:pressed,
    QPushButton#StopSweep:pressed {
        background-color: #B71C1C;
    }

    /* Secondary action buttons */
    QPushButton[class="secondary"] {
        background-color: #00796B;
    }

    QPushButton[class="secondary"]:hover {
        background-color: #00695C;
    }

    /* File operation buttons */
    QPushButton[action="load"],
    QPushButton#LoadExperiments,
    QPushButton#LoadSweepFile {
        background-color: #0288D1;
    }

    QPushButton[action="load"]:hover,
    QPushButton#LoadExperiments:hover,
    QPushButton#LoadSweepFile:hover {
        background-color: #0277BD;
    }

    QPushButton[action="save"],
    QPushButton#CreateNewCSV {
        background-color: #7B1FA2;
    }

    QPushButton[action="save"]:hover,
    QPushButton#CreateNewCSV:hover {
        background-color: #6A1B9A;
    }

    /* Update/Set buttons - Teal accent */
    QPushButton#SetFileName,
    QPushButton#SetDirectory,
    QPushButton#UpdateToken {
        background-color: #00897B;
    }

    QPushButton#SetFileName:hover,
    QPushButton#SetDirectory:hover,
    QPushButton#UpdateToken:hover {
        background-color: #00796B;
    }

    /* Device control buttons - Sidebar */
    QPushButton#RefreshButton,
    QPushButton#ConnectDevice,
    QPushButton#Disconnect,
    QPushButton#ClearAllDevices {
        background-color: #455A64;
        font-size: 9.5pt;
        padding: 10px 14px;
    }

    QPushButton#RefreshButton:hover,
    QPushButton#ConnectDevice:hover,
    QPushButton#Disconnect:hover,
    QPushButton#ClearAllDevices:hover {
        background-color: #37474F;
    }

    /* Logout/Critical buttons */
    QPushButton#LogoutButton {
        background-color: #C62828;
        margin-top: 12px;
    }

    QPushButton#LogoutButton:hover {
        background-color: #B71C1C;
    }

    /* Toggle buttons (checked state) */
    QPushButton:checked {
        background-color: #D32F2F;
        color: white;
    }

    QPushButton:checked:hover {
        background-color: #C62828;
    }

    /* === CHECKBOXES & RADIO BUTTONS === */
    QCheckBox, QRadioButton {
        spacing: 6px;
        color: #2C3E50;
    }

    QCheckBox:disabled, QRadioButton:disabled {
        color: #9E9E9E;
    }

    QCheckBox::indicator, QRadioButton::indicator {
        width: 18px;
        height: 18px;
    }

    QCheckBox::indicator {
        border: 2px solid #90A4AE;
        border-radius: 3px;
        background-color: white;
    }

    QCheckBox::indicator:checked {
        background-color: #1976D2;
        border-color: #1976D2;
        image: url(none); /* Use default checkmark */
    }

    QCheckBox::indicator:hover {
        border-color: #1976D2;
    }

    QRadioButton::indicator {
        border: 2px solid #90A4AE;
        border-radius: 9px;
        background-color: white;
    }

    QRadioButton::indicator:checked {
        background-color: #1976D2;
        border-color: #1976D2;
    }

    QRadioButton::indicator:hover {
        border-color: #1976D2;
    }

    /* === FRAMES & GROUP BOXES === */
    QFrame, QGroupBox {
        background-color: #FFFFFF;
        border: 1px solid #CFD8DC;
        border-radius: 6px;
        padding: 8px;
    }

    QGroupBox {
        font-weight: 600;
        padding-top: 24px;
    }

    QGroupBox::title {
        subcontrol-origin: margin;
        subcontrol-position: top left;
        padding: 4px 10px;
        color: #1976D2;
        font-weight: 700;
        font-size: 10.5pt;
        background-color: transparent;
        left: 12px;
        top: 8px;
    }

    /* Special frame for channel controls */
    QFrame#ChannelFrame {
        background-color: #F5F7FA;
        border: 2px solid #1976D2;
        border-radius: 8px;
        padding: 12px;
    }

    /* === TABS === */
    QTabWidget::pane {
        border: 1px solid #CFD8DC;
        background-color: #FFFFFF;
        border-radius: 4px;
        padding: 8px;
        top: -1px;
    }

    QTabBar::tab {
        background: #ECEFF1;
        color: #546E7A;
        padding: 8px 18px;
        margin-right: 2px;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        font-weight: 500;
        font-size: 10pt;
        min-width: 80px;
    }

    QTabBar::tab:selected {
        background: #FFFFFF;
        color: #1976D2;
        font-weight: 700;
        border-bottom: 3px solid #1976D2;
    }

    QTabBar::tab:hover:!selected {
        background: #CFD8DC;
        color: #37474F;
    }

    /* === TABLES === */
    QTableView {
        background-color: #FFFFFF;
        gridline-color: #E0E0E0;
        selection-background-color: #BBDEFB;
        selection-color: #0D47A1;
        border: 1px solid #CFD8DC;
        border-radius: 4px;
        font-family: "Consolas", "Courier New", monospace;
        font-size: 9.5pt;
    }

    QTableView::item {
        padding: 4px 6px;
    }

    /* Avoid clipped table text where wrapping is enabled */
    QTableWidget::item, QTableView::item {
        padding: 6px 8px;
    }

    QTableView::item:selected {
        background-color: #90CAF9;
        color: #0D47A1;
    }

    QHeaderView::section {
        background-color: #ECEFF1;
        border: 1px solid #CFD8DC;
        padding: 9px 10px;
        font-weight: 700;
        font-size: 9.5pt;
        color: #37474F;
        min-height: 28px;
    }

    QHeaderView::section:horizontal {
        border-top: none;
        border-left: none;
    }

    QHeaderView::section:vertical {
        border-top: none;
        border-left: none;
    }

    /* Make row-number/index column readable */
    QHeaderView::section:vertical {
        padding-left: 10px;
        padding-right: 6px;
        min-width: 34px;
    }

    /* === LIST VIEWS === */
    QListView {
        background-color: #FFFFFF;
        border: 1px solid #CFD8DC;
        border-radius: 4px;
        padding: 4px;
        outline: none;
    }

    QListView::item {
        padding: 6px 8px;
        border-radius: 3px;
    }

    QListView::item:selected {
        background-color: #1976D2;
        color: white;
    }

    QListView::item:hover {
        background-color: #E3F2FD;
        color: #0D47A1;
    }

    /* === TREE VIEWS (Instrument List) === */
    QTreeWidget {
        background-color: #FFFFFF;
        border: 1px solid #CFD8DC;
        border-radius: 4px;
        outline: none;
    }

    QTreeWidget::item {
        padding: 6px 8px;
        border-radius: 3px;
    }

    /* Force visible highlight even if item text is colored red/green */
    QTreeWidget::item:selected {
        background-color: #1976D2;
        color: white;
    }

    QTreeWidget::item:selected:active {
        background-color: #1565C0;
        color: white;
    }

    /* === SCROLL BARS === */
    QScrollBar:vertical {
        background: #F5F5F5;
        width: 12px;
        border-radius: 6px;
    }

    QScrollBar::handle:vertical {
        background: #BDBDBD;
        border-radius: 6px;
        min-height: 30px;
    }

    QScrollBar::handle:vertical:hover {
        background: #9E9E9E;
    }

    QScrollBar:horizontal {
        background: #F5F5F5;
        height: 12px;
        border-radius: 6px;
    }

    QScrollBar::handle:horizontal {
        background: #BDBDBD;
        border-radius: 6px;
        min-width: 30px;
    }

    QScrollBar::handle:horizontal:hover {
        background: #9E9E9E;
    }

    QScrollBar::add-line, QScrollBar::sub-line {
        border: none;
        background: none;
    }

    /* === PROGRESS BAR === */
    QProgressBar {
        border: 1px solid #CFD8DC;
        border-radius: 4px;
        background-color: #F5F5F5;
        text-align: center;
        font-weight: 600;
        color: #37474F;
    }

    QProgressBar::chunk {
        background-color: #1976D2;
        border-radius: 3px;
    }

    /* === MENU BAR === */
    QMenuBar {
        background-color: #37474F;
        color: white;
        padding: 2px;
    }

    QMenuBar::item {
        padding: 6px 12px;
        background-color: transparent;
    }

    QMenuBar::item:selected {
        background-color: #546E7A;
    }

    QMenu {
        background-color: white;
        border: 1px solid #CFD8DC;
    }

    QMenu::item {
        padding: 6px 24px 6px 12px;
    }

    QMenu::item:selected {
        background-color: #E3F2FD;
        color: #1976D2;
    }

    /* === TOOL TIP === */
    QToolTip {
        background-color: #37474F;
        color: white;
        border: 1px solid #263238;
        padding: 6px 8px;
        border-radius: 4px;
        font-size: 9.5pt;
    }

    /* === STATUS BAR === */
    QStatusBar {
        background-color: #ECEFF1;
        color: #37474F;
        font-size: 9.5pt;
    }

    /* === SPLITTER === */
    QSplitter::handle {
        background-color: #CFD8DC;
    }

    QSplitter::handle:horizontal {
        width: 2px;
    }

    QSplitter::handle:vertical {
        height: 2px;
    }

    QSplitter::handle:hover {
        background-color: #1976D2;
    }

    /* ============================================
    CUSTOM SCIENTIFIC STYLING
    ============================================ */

    /* Instrument sidebar */
    QWidget#InstrumentPanel {
        background-color: #263238;
    }

    QLabel#InstrumentLabel {
        color: #ECEFF1;
        font-weight: 500;
    }

    /* Channel indicator */
    QLabel#ChannelIndicator {
        background-color: #1976D2;
        color: white;
        padding: 8px 12px;
        font-weight: 700;
        font-size: 11pt;
        border-radius: 4px;
    }

    /* Experiment ID display */
    QLineEdit#ExperimentID {
        font-family: "Consolas", "Courier New", monospace;
        font-weight: 600;
        background-color: #E8F5E9;
        border: 2px solid #4CAF50;
    }

    /* Sync status indicator */
    QLabel#SyncStatus[synced="true"] {
        background-color: #4CAF50;
        color: white;
        padding: 4px 10px;
        border-radius: 12px;
        font-weight: 700;
    }

    QLabel#SyncStatus[synced="false"] {
        background-color: #FFC107;
        color: #37474F;
        padding: 4px 10px;
        border-radius: 12px;
        font-weight: 700;
    }

     
    """)
from keithley_control.gui.login_dialog import LoginDialog

class _AutoToolTipFilter(QObject):
    """Default tooltip to button text when missing."""
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Enter and isinstance(obj, QPushButton):
            try:
                if obj.text() and not obj.toolTip():
                    obj.setToolTip(obj.text())
            except Exception:
                pass
        return super().eventFilter(obj, event)

class _SpinBoxPlusMinusStyle(QProxyStyle):
    """Draw + (green) and - (red) on spinbox up/down indicators."""
    def drawPrimitive(self, element, option, painter, widget=None):
        if element in (QStyle.PrimitiveElement.PE_IndicatorSpinUp, QStyle.PrimitiveElement.PE_IndicatorSpinDown):
            painter.save()
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                rect = option.rect.adjusted(2, 2, -2, -2)

                is_up = element == QStyle.PrimitiveElement.PE_IndicatorSpinUp
                color = QColor("#2E7D32") if is_up else QColor("#C62828")
                pen = QPen(color, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)

                cx = rect.center().x()
                cy = rect.center().y()
                half = max(3, min(rect.width(), rect.height()) // 3)

                # Horizontal line
                painter.drawLine(cx - half, cy, cx + half, cy)
                # Vertical line (only for +)
                if is_up:
                    painter.drawLine(cx, cy - half, cx, cy + half)
            finally:
                painter.restore()
            return
        return super().drawPrimitive(element, option, painter, widget)

def main():
    """Start the application."""
    app = QApplication(sys.argv)
    app.installEventFilter(_AutoToolTipFilter(app))
    app.setStyle(_SpinBoxPlusMinusStyle(app.style()))
    # load your global QSS
    try:
        _apply_styles(app)
    except Exception as e:
        # stylesheet not shipped — fall back to default
        print(f"Warning: stylesheet not found continuing without it.")
        
    while True:
        # Show Login Dialog First
        login = LoginDialog()
        if login.exec() == QDialog.DialogCode.Accepted:
            # Retrieve session info
            is_admin = getattr(login, 'is_admin', False)
            db_auth = getattr(login, 'db_auth', None)
            
            # If authenticated, show main window
            window = MainWindow(is_admin=is_admin, db_auth=db_auth)
            window.show()
            
            # Start event loop
            exit_code = app.exec()
            
            # If exit_code is 93, it means logout was clicked
            if exit_code == 93:
                # Clean up and restart loop
                window.close()
                continue
            else:
                # Actual exit
                sys.exit(exit_code)
        else:
            # User cancelled login or failed, exit application
            sys.exit(0)

if __name__ == '__main__':
    main()
