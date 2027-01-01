#!/usr/bin/env python3
"""
walrus_gui.py
=============
Graphical management interface for the UPSIREN Walrus Assassin 90 LCD driver.

Features:
  - Live LCD temperature preview (CPU / GPU / alternating)
  - USB HID device detection (VID 0x5131, PID 0x2007)
  - Systemd user service management (start, stop, restart, enable/disable)
  - Full configuration editor for ~/.local/share/walrus-lcd/config.toml
  - Journald log viewer for cooler-lcd.service

Requirements:
  - PyQt6
  - psutil (optional, for live CPU temps)
  - pynvml (optional, for live NVIDIA GPU temps)
"""

from __future__ import annotations

import datetime
import glob
import os
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

try:
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen
    from PyQt6.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QFormLayout,
        QFrame,
        QGridLayout,
        QHBoxLayout,
        QLabel,
        QMainWindow,
        QMenu,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QSpinBox,
        QSystemTrayIcon,
        QTabWidget,
        QVBoxLayout,
        QWidget,
    )
except ImportError as exc:
    print(
        "[!] PyQt6 is required for walrus-gui.\n"
        "    Install it with:\n"
        "      Arch:   sudo pacman -S python-pyqt6\n"
        "      Debian: sudo apt install python3-pyqt6\n"
        "      Fedora: sudo dnf install python3-pyqt6\n"
        "      pip:    pip install PyQt6",
        file=sys.stderr,
    )
    raise SystemExit(1) from exc

warnings.filterwarnings("ignore", category=FutureWarning)
try:
    import psutil

    _HAS_PSUTIL = True
except Exception:
    _HAS_PSUTIL = False

try:
    import pynvml

    _HAS_PYNVML = True
except Exception:
    _HAS_PYNVML = False

try:
    import tomllib
except ImportError:
    tomllib = None  # type: ignore[assignment]

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
APP_NAME = "Walrus LCD Manager"
APP_VERSION = "1.0.0"
VID = 0x5131
PID = 0x2007
SERVICE_NAME = "cooler-lcd.service"

DEFAULTS: dict = {
    "temp_source": "auto",
    "switch_seconds": 6,
    "refresh_ms": 200,
    "clamp_max": 89,
}

STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0b1120;
    color: #e2e8f0;
    font-family: "Inter", "Noto Sans", "Segoe UI", sans-serif;
    font-size: 13px;
}
QTabWidget::pane {
    border: 1px solid #1e293b;
    border-radius: 10px;
    background-color: #0f172a;
    padding: 8px;
}
QTabBar::tab {
    background-color: #0f172a;
    color: #94a3b8;
    border: 1px solid #1e293b;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 8px 18px;
    margin-right: 4px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #1e293b;
    color: #38bdf8;
    border-color: #334155;
}
QTabBar::tab:hover:!selected {
    color: #e2e8f0;
}
QFrame.card {
    background-color: #131c31;
    border: 1px solid #1e293b;
    border-radius: 12px;
}
QLabel.section-title {
    color: #94a3b8;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.2px;
    text-transform: uppercase;
}
QLabel.metric-value {
    color: #f8fafc;
    font-size: 26px;
    font-weight: 700;
    font-family: monospace;
}
QLabel.status-ok {
    color: #34d399;
    font-weight: 600;
}
QLabel.status-warn {
    color: #fbbf24;
    font-weight: 600;
}
QLabel.status-err {
    color: #f87171;
    font-weight: 600;
}
QPushButton {
    background-color: #1e293b;
    color: #e2e8f0;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #273549;
    border-color: #475569;
}
QPushButton:pressed {
    background-color: #0f172a;
}
QPushButton:disabled {
    color: #475569;
    background-color: #0f172a;
    border-color: #1e293b;
}
QPushButton.primary {
    background-color: #0284c7;
    border-color: #0ea5e9;
    color: #ffffff;
}
QPushButton.primary:hover {
    background-color: #0369a1;
}
QPushButton.success {
    background-color: #059669;
    border-color: #10b981;
    color: #ffffff;
}
QPushButton.success:hover {
    background-color: #047857;
}
QPushButton.danger {
    background-color: #b91c1c;
    border-color: #ef4444;
    color: #ffffff;
}
QPushButton.danger:hover {
    background-color: #991b1b;
}
QComboBox, QSpinBox {
    background-color: #0f172a;
    color: #f8fafc;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 10px;
    min-width: 180px;
}
QComboBox:focus, QSpinBox:focus {
    border-color: #38bdf8;
}
QComboBox QAbstractItemView {
    background-color: #0f172a;
    color: #f8fafc;
    border: 1px solid #334155;
    selection-background-color: #0284c7;
}
QPlainTextEdit {
    background-color: #060a14;
    color: #cbd5e1;
    border: 1px solid #1e293b;
    border-radius: 8px;
    font-family: "JetBrains Mono", "Fira Code", monospace;
    font-size: 12px;
    padding: 6px;
}
"""


# ---------------------------------------------------------------------------
# Config helpers (shared format with walrus_lcd.py & config_walrus.py)
# ---------------------------------------------------------------------------
def _config_path() -> Path:
    env_override = os.environ.get("WALRUS_LCD_CONFIG", "").strip()
    if env_override:
        return Path(env_override)
    return Path.home() / ".local/share/walrus-lcd/config.toml"


def _parse_toml_text(text: str) -> dict:
    result: dict = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, val = stripped.partition("=")
        key = key.strip()
        val = val.strip().strip('"')
        try:
            result[key] = int(val)
            continue
        except ValueError:
            pass
        try:
            result[key] = float(val)
            continue
        except ValueError:
            pass
        result[key] = val
    return result


def load_config() -> dict:
    path = _config_path()
    if not path.is_file():
        return dict(DEFAULTS)
    try:
        if tomllib is not None:
            with open(path, "rb") as f:
                raw = tomllib.load(f)
        else:
            with open(path, "r", encoding="utf-8") as f:
                raw = _parse_toml_text(f.read())
    except Exception:
        return dict(DEFAULTS)

    cfg = {**DEFAULTS, **{k: v for k, v in raw.items() if k in DEFAULTS}}
    if cfg["temp_source"] not in ("cpu", "gpu", "auto"):
        cfg["temp_source"] = "auto"
    if not isinstance(cfg["switch_seconds"], int) or cfg["switch_seconds"] < 1:
        cfg["switch_seconds"] = DEFAULTS["switch_seconds"]
    if not isinstance(cfg["refresh_ms"], int) or cfg["refresh_ms"] < 50:
        cfg["refresh_ms"] = DEFAULTS["refresh_ms"]
    if not isinstance(cfg["clamp_max"], int) or not (1 <= cfg["clamp_max"] <= 100):
        cfg["clamp_max"] = DEFAULTS["clamp_max"]
    return cfg


def save_config(cfg: dict) -> Path:
    path = _config_path()
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    content = (
        f"# Walrus Assassin 90 LCD driver configuration\n"
        f"# Generated by walrus-gui on {timestamp}\n"
        f"\n"
        f'temp_source = "{cfg["temp_source"]}"\n'
        f'switch_seconds = {int(cfg["switch_seconds"])}\n'
        f'refresh_ms = {int(cfg["refresh_ms"])}\n'
        f'clamp_max = {int(cfg["clamp_max"])}\n'
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=".walrus_gui_",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp_path, str(path))
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    return path


# ---------------------------------------------------------------------------
# Hardware & systemd helpers
# ---------------------------------------------------------------------------
def find_hidraw(vid: int = VID, pid: int = PID) -> str | None:
    for path in sorted(glob.glob("/dev/hidraw*")):
        hid_n = path.replace("/dev/hidraw", "")
        uevent = f"/sys/class/hidraw/hidraw{hid_n}/device/uevent"
        try:
            with open(uevent, encoding="utf-8") as f:
                content = f.read()
            if f"HID_ID=0003:{vid:08X}:{pid:08X}" in content:
                return path
        except OSError:
            continue
    return None


def _run_cmd(args: list[str], timeout: int = 8) -> tuple[int, str, str]:
    try:
        res = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return res.returncode, res.stdout.strip(), res.stderr.strip()
    except (subprocess.SubprocessError, OSError) as exc:
        return -1, "", str(exc)


def service_active_state() -> str:
    rc, out, _ = _run_cmd(["systemctl", "--user", "is-active", SERVICE_NAME], timeout=4)
    if rc == 0 and out:
        return out
    if out:
        return out
    return "unavailable"


def service_enabled_state() -> str:
    rc, out, _ = _run_cmd(["systemctl", "--user", "is-enabled", SERVICE_NAME], timeout=4)
    if out:
        return out
    return "unknown" if rc != 0 else "enabled"


def fetch_service_logs(lines: int = 120) -> str:
    rc, out, err = _run_cmd(
        ["journalctl", "--user", "-u", SERVICE_NAME, "-n", str(lines), "--no-pager"],
        timeout=5,
    )
    if rc == 0:
        return out or "(No log entries found yet.)"
    return f"Unable to read logs: {err or 'systemctl/journalctl unavailable'}"


def find_icon() -> QIcon:
    candidates = [
        Path(__file__).resolve().parent.parent / "assets" / "walrus-lcd.svg",
        Path("/usr/share/icons/hicolor/scalable/apps/walrus-lcd.svg"),
        Path.home() / ".local/share/icons/hicolor/scalable/apps/walrus-lcd.svg",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return QIcon(str(candidate))
    return QIcon()


class SensorReader:
    def __init__(self) -> None:
        self._gpu = None
        self._gpu_tried = False

    def _init_gpu(self) -> None:
        if self._gpu_tried or not _HAS_PYNVML:
            return
        self._gpu_tried = True
        try:
            pynvml.nvmlInit()
            self._gpu = pynvml.nvmlDeviceGetHandleByIndex(0)
        except Exception:
            self._gpu = None

    def cpu_temp(self) -> float | None:
        if not _HAS_PSUTIL:
            return None
        try:
            temps = psutil.sensors_temperatures()
        except Exception:
            return None
        for key in ("k10temp", "coretemp", "zenpower"):
            if temps.get(key):
                pkg = next(
                    (s for s in temps[key] if s.label and ("Package" in s.label or "Tctl" in s.label)),
                    None,
                )
                return float((pkg or temps[key][0]).current)
        for key in temps:
            for s in temps[key]:
                if s.current >= 10.0:
                    return float(s.current)
        return None

    def gpu_temp(self) -> float | None:
        self._init_gpu()
        if not self._gpu:
            return None
        try:
            return float(pynvml.nvmlDeviceGetTemperature(self._gpu, pynvml.NVML_TEMPERATURE_GPU))
        except Exception:
            self._gpu = None
            return None


# ---------------------------------------------------------------------------
# Simulated cooler LCD widget
# ---------------------------------------------------------------------------
class LcdPreviewWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(190, 190)
        self.setMaximumSize(220, 220)
        self._temp: int | None = None
        self._label: str = "CPU"
        self._clamp_max: int = 89

    def update_reading(self, temp: float | None, label: str, clamp_max: int) -> None:
        self._temp = int(round(temp)) if temp is not None else None
        self._label = label
        self._clamp_max = clamp_max
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        size = min(self.width(), self.height()) - 14
        x = (self.width() - size) // 2
        y = (self.height() - size) // 2

        # Outer bezel
        painter.setBrush(QColor("#060a14"))
        painter.setPen(QPen(QColor("#334155"), 4))
        painter.drawEllipse(x, y, size, size)

        # Accent ring color based on temperature
        if self._temp is None:
            accent = QColor("#64748b")
        elif self._temp >= 90:
            accent = QColor("#ef4444")
        elif self._temp >= 75:
            accent = QColor("#f59e0b")
        else:
            accent = QColor("#22d3ee")

        # Progress arc
        ring_pad = 12
        arc_rect_x = x + ring_pad
        arc_rect_y = y + ring_pad
        arc_size = size - 2 * ring_pad
        painter.setPen(QPen(QColor("#1e293b"), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(arc_rect_x, arc_rect_y, arc_size, arc_size, 0, 360 * 16)

        if self._temp is not None:
            shown = max(0, min(self._clamp_max, self._temp))
            ratio = max(0.05, min(1.0, shown / 100.0))
            span = int(-ratio * 360 * 16)
            painter.setPen(QPen(accent, 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(arc_rect_x, arc_rect_y, arc_size, arc_size, 90 * 16, span)
            temp_text = f"{shown}°"
        else:
            temp_text = "--°"

        # Temperature text
        painter.setPen(accent)
        temp_font = QFont("monospace", 34, QFont.Weight.Bold)
        painter.setFont(temp_font)
        painter.drawText(x, y + size // 2 - 28, size, 52, Qt.AlignmentFlag.AlignCenter, temp_text)

        # Source badge
        painter.setPen(QColor("#94a3b8"))
        sub_font = QFont("sans-serif", 10, QFont.Weight.Bold)
        painter.setFont(sub_font)
        painter.drawText(x, y + size // 2 + 24, size, 22, Qt.AlignmentFlag.AlignCenter, f"{self._label} • UPSIREN")


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------
class WalrusGuiWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setMinimumSize(680, 560)
        self.resize(740, 620)

        icon = find_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)

        self.sensors = SensorReader()
        self.cfg = load_config()
        self._cycle_tick = 0
        self._tray: QSystemTrayIcon | None = None

        self._build_ui()
        self._load_config_into_form()
        self._setup_tray(icon)
        self._refresh_all()

        self._timer = QTimer(self)
        self._timer.setInterval(1500)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # Header
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("🐋 Walrus Assassin 90")
        title.setStyleSheet("font-size: 20px; font-weight: 800; color: #f8fafc;")
        subtitle = QLabel("Linux LCD Driver • Control Center")
        subtitle.setStyleSheet("color: #94a3b8; font-size: 12px;")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()

        self.lbl_device_badge = QLabel("Checking HID…")
        self.lbl_device_badge.setStyleSheet(
            "background-color: #1e293b; border-radius: 999px; padding: 6px 14px; font-weight: 600;"
        )
        header.addWidget(self.lbl_device_badge)
        main_layout.addLayout(header)

        # Tabs
        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs, 1)

        self.tabs.addTab(self._build_dashboard_tab(), "Dashboard")
        self.tabs.addTab(self._build_config_tab(), "Configuration")
        self.tabs.addTab(self._build_logs_tab(), "Logs")

    def _build_dashboard_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)
        layout.setContentsMargins(8, 8, 8, 8)

        # Top row: LCD Preview + Metrics
        top = QHBoxLayout()
        top.setSpacing(12)

        lcd_card = QFrame()
        lcd_card.setProperty("class", "card")
        lcd_layout = QVBoxLayout(lcd_card)
        lcd_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lcd_title = QLabel("LIVE LCD PREVIEW")
        lcd_title.setProperty("class", "section-title")
        lcd_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lcd_preview = LcdPreviewWidget()
        lcd_layout.addWidget(lcd_title)
        lcd_layout.addWidget(self.lcd_preview, 0, Qt.AlignmentFlag.AlignCenter)
        top.addWidget(lcd_card, 0)

        metrics_col = QVBoxLayout()
        metrics_col.setSpacing(12)

        # Sensor card
        sensor_card = QFrame()
        sensor_card.setProperty("class", "card")
        sg = QGridLayout(sensor_card)
        sg.setContentsMargins(16, 14, 16, 14)

        cpu_hdr = QLabel("CPU TEMP")
        cpu_hdr.setProperty("class", "section-title")
        gpu_hdr = QLabel("GPU TEMP")
        gpu_hdr.setProperty("class", "section-title")
        self.lbl_cpu_temp = QLabel("-- °C")
        self.lbl_cpu_temp.setProperty("class", "metric-value")
        self.lbl_gpu_temp = QLabel("-- °C")
        self.lbl_gpu_temp.setProperty("class", "metric-value")
        sg.addWidget(cpu_hdr, 0, 0)
        sg.addWidget(gpu_hdr, 0, 1)
        sg.addWidget(self.lbl_cpu_temp, 1, 0)
        sg.addWidget(self.lbl_gpu_temp, 1, 1)
        metrics_col.addWidget(sensor_card)

        # Service status card
        status_card = QFrame()
        status_card.setProperty("class", "card")
        st_layout = QFormLayout(status_card)
        st_layout.setContentsMargins(16, 14, 16, 14)
        st_layout.setVerticalSpacing(8)
        self.lbl_hid_path = QLabel("—")
        self.lbl_service_state = QLabel("—")
        self.lbl_autostart_state = QLabel("—")
        self.lbl_active_mode = QLabel("—")
        st_layout.addRow("HID Device:", self.lbl_hid_path)
        st_layout.addRow("Driver Service:", self.lbl_service_state)
        st_layout.addRow("Autostart:", self.lbl_autostart_state)
        st_layout.addRow("Display Mode:", self.lbl_active_mode)
        metrics_col.addWidget(status_card)

        top.addLayout(metrics_col, 1)
        layout.addLayout(top)

        # Service controls card
        ctrl_card = QFrame()
        ctrl_card.setProperty("class", "card")
        ctrl_layout = QVBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(16, 14, 16, 14)
        ctrl_hdr = QLabel("SERVICE CONTROLS (cooler-lcd.service)")
        ctrl_hdr.setProperty("class", "section-title")
        ctrl_layout.addWidget(ctrl_hdr)

        btns = QHBoxLayout()
        self.btn_start = QPushButton("▶ Start")
        self.btn_start.setProperty("class", "success")
        self.btn_start.clicked.connect(lambda: self._service_action("start"))

        self.btn_restart = QPushButton("↻ Restart")
        self.btn_restart.setProperty("class", "primary")
        self.btn_restart.clicked.connect(lambda: self._service_action("restart"))

        self.btn_stop = QPushButton("■ Stop")
        self.btn_stop.setProperty("class", "danger")
        self.btn_stop.clicked.connect(lambda: self._service_action("stop"))

        self.btn_toggle_autostart = QPushButton("Toggle Autostart")
        self.btn_toggle_autostart.clicked.connect(self._toggle_autostart)

        btns.addWidget(self.btn_start)
        btns.addWidget(self.btn_restart)
        btns.addWidget(self.btn_stop)
        btns.addWidget(self.btn_toggle_autostart)
        ctrl_layout.addLayout(btns)

        self.lbl_action_msg = QLabel("")
        self.lbl_action_msg.setStyleSheet("color: #94a3b8; font-size: 12px;")
        ctrl_layout.addWidget(self.lbl_action_msg)
        layout.addWidget(ctrl_card)

        layout.addStretch()
        return page

    def _build_config_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(14)

        card = QFrame()
        card.setProperty("class", "card")
        form = QFormLayout(card)
        form.setContentsMargins(20, 20, 20, 20)
        form.setVerticalSpacing(14)

        self.cmb_source = QComboBox()
        self.cmb_source.addItem("Auto (alternate CPU ↔ GPU)", "auto")
        self.cmb_source.addItem("CPU temperature only", "cpu")
        self.cmb_source.addItem("GPU temperature only (NVIDIA)", "gpu")

        self.spn_switch = QSpinBox()
        self.spn_switch.setRange(1, 300)
        self.spn_switch.setSuffix(" s")

        self.spn_refresh = QSpinBox()
        self.spn_refresh.setRange(50, 5000)
        self.spn_refresh.setSingleStep(50)
        self.spn_refresh.setSuffix(" ms")

        self.spn_clamp = QSpinBox()
        self.spn_clamp.setRange(1, 100)
        self.spn_clamp.setSuffix(" °C")

        form.addRow("Temperature source:", self.cmb_source)
        form.addRow("CPU/GPU switch interval:", self.spn_switch)
        form.addRow("HID refresh interval:", self.spn_refresh)
        form.addRow("Maximum clamped temperature:", self.spn_clamp)

        note = QLabel(
            "Display firmware supports 0–89 °C normally. Values ≥ 90 trigger blink alarm; "
            "≥ 120 show 'h1' error."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #94a3b8; font-size: 12px;")
        form.addRow("", note)

        layout.addWidget(card)

        self.lbl_cfg_path = QLabel(f"Config file: {_config_path()}")
        self.lbl_cfg_path.setStyleSheet("color: #64748b; font-size: 12px;")
        layout.addWidget(self.lbl_cfg_path)

        btn_row = QHBoxLayout()
        btn_save = QPushButton("💾 Save & Restart Service")
        btn_save.setProperty("class", "primary")
        btn_save.clicked.connect(self._save_config)

        btn_reset = QPushButton("Reset Defaults")
        btn_reset.clicked.connect(self._reset_config)

        btn_row.addWidget(btn_save)
        btn_row.addWidget(btn_reset)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self.lbl_save_status = QLabel("")
        self.lbl_save_status.setStyleSheet("font-weight: 600;")
        layout.addWidget(self.lbl_save_status)

        layout.addStretch()
        return page

    def _build_logs_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        top = QHBoxLayout()
        btn_refresh = QPushButton("↻ Refresh Logs")
        btn_refresh.clicked.connect(self._refresh_logs)
        self.chk_auto_logs = QCheckBox("Auto-refresh")
        top.addWidget(btn_refresh)
        top.addWidget(self.chk_auto_logs)
        top.addStretch()
        layout.addLayout(top)

        self.txt_logs = QPlainTextEdit()
        self.txt_logs.setReadOnly(True)
        layout.addWidget(self.txt_logs, 1)
        return page

    def _setup_tray(self, icon: QIcon) -> None:
        if icon.isNull() or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(icon, self)
        tray.setToolTip(APP_NAME)
        menu = QMenu()
        act_show = QAction("Open Walrus LCD Manager", self)
        act_show.triggered.connect(self.showNormal)
        act_restart = QAction("Restart Service", self)
        act_restart.triggered.connect(lambda: self._service_action("restart"))
        act_quit = QAction("Quit", self)
        act_quit.triggered.connect(QApplication.instance().quit)
        menu.addAction(act_show)
        menu.addAction(act_restart)
        menu.addSeparator()
        menu.addAction(act_quit)
        tray.setContextMenu(menu)
        tray.show()
        self._tray = tray

    def _load_config_into_form(self) -> None:
        idx = self.cmb_source.findData(self.cfg["temp_source"])
        self.cmb_source.setCurrentIndex(idx if idx >= 0 else 0)
        self.spn_switch.setValue(int(self.cfg["switch_seconds"]))
        self.spn_refresh.setValue(int(self.cfg["refresh_ms"]))
        self.spn_clamp.setValue(int(self.cfg["clamp_max"]))

    def _save_config(self) -> None:
        proposed = {
            "temp_source": self.cmb_source.currentData(),
            "switch_seconds": int(self.spn_switch.value()),
            "refresh_ms": int(self.spn_refresh.value()),
            "clamp_max": int(self.spn_clamp.value()),
        }
        try:
            path = save_config(proposed)
            self.cfg = proposed
        except OSError as exc:
            QMessageBox.critical(self, "Save Error", f"Could not save configuration:\n{exc}")
            return

        state = service_active_state()
        if state == "active":
            rc, _, err = _run_cmd(["systemctl", "--user", "restart", SERVICE_NAME])
            if rc == 0:
                self.lbl_save_status.setText(f"✅ Saved to {path} and restarted {SERVICE_NAME}.")
                self.lbl_save_status.setStyleSheet("color: #34d399; font-weight: 600;")
            else:
                self.lbl_save_status.setText(f"⚠️ Saved, but restart failed: {err}")
                self.lbl_save_status.setStyleSheet("color: #fbbf24; font-weight: 600;")
        else:
            self.lbl_save_status.setText(f"✅ Saved to {path} (service not running).")
            self.lbl_save_status.setStyleSheet("color: #38bdf8; font-weight: 600;")
        self._refresh_all()

    def _reset_config(self) -> None:
        ans = QMessageBox.question(
            self,
            "Reset Configuration",
            "Reset all settings to their default values?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.cfg = dict(DEFAULTS)
        self._load_config_into_form()
        self._save_config()

    def _service_action(self, action: str) -> None:
        rc, _, err = _run_cmd(["systemctl", "--user", action, SERVICE_NAME], timeout=10)
        if rc == 0:
            self.lbl_action_msg.setText(f"Service '{action}' succeeded.")
        else:
            self.lbl_action_msg.setText(f"Service '{action}' failed: {err or 'unavailable'}")
        self._refresh_status()
        if self.tabs.currentIndex() == 2:
            self._refresh_logs()

    def _toggle_autostart(self) -> None:
        enabled = service_enabled_state()
        action = "disable" if enabled == "enabled" else "enable"
        rc, _, err = _run_cmd(["systemctl", "--user", action, SERVICE_NAME], timeout=10)
        if rc == 0:
            self.lbl_action_msg.setText(f"Autostart {action}d.")
        else:
            self.lbl_action_msg.setText(f"Failed to {action} autostart: {err or 'unavailable'}")
        self._refresh_status()

    def _refresh_status(self) -> None:
        hid = find_hidraw(VID, PID)
        if hid:
            self.lbl_hid_path.setText(f"{hid} ({VID:04x}:{PID:04x})")
            self.lbl_hid_path.setStyleSheet("color: #34d399; font-weight: 600;")
            self.lbl_device_badge.setText(f"● Connected ({hid})")
            self.lbl_device_badge.setStyleSheet(
                "background-color: #064e3b; color: #6ee7b7; border-radius: 999px; "
                "padding: 6px 14px; font-weight: 600;"
            )
        else:
            self.lbl_hid_path.setText("Not detected")
            self.lbl_hid_path.setStyleSheet("color: #f87171; font-weight: 600;")
            self.lbl_device_badge.setText("● Device Not Found")
            self.lbl_device_badge.setStyleSheet(
                "background-color: #450a0a; color: #fca5a5; border-radius: 999px; "
                "padding: 6px 14px; font-weight: 600;"
            )

        state = service_active_state()
        self.lbl_service_state.setText(state)
        if state == "active":
            self.lbl_service_state.setStyleSheet("color: #34d399; font-weight: 600;")
        elif state in ("inactive", "deactivating"):
            self.lbl_service_state.setStyleSheet("color: #fbbf24; font-weight: 600;")
        else:
            self.lbl_service_state.setStyleSheet("color: #f87171; font-weight: 600;")

        enabled = service_enabled_state()
        self.lbl_autostart_state.setText(enabled)
        if enabled == "enabled":
            self.btn_toggle_autostart.setText("Disable Autostart")
        else:
            self.btn_toggle_autostart.setText("Enable Autostart")

        mode_labels = {
            "cpu": "CPU only",
            "gpu": "GPU only",
            "auto": f"Auto (switch every {self.cfg['switch_seconds']}s)",
        }
        self.lbl_active_mode.setText(mode_labels.get(self.cfg["temp_source"], self.cfg["temp_source"]))

    def _refresh_sensors(self) -> None:
        cpu = self.sensors.cpu_temp()
        gpu = self.sensors.gpu_temp()

        self.lbl_cpu_temp.setText(f"{cpu:.1f} °C" if cpu is not None else "N/A")
        self.lbl_gpu_temp.setText(f"{gpu:.1f} °C" if gpu is not None else "N/A")

        mode = self.cfg["temp_source"]
        if mode == "gpu" and gpu is not None:
            shown_temp, shown_lbl = gpu, "GPU"
        elif mode == "auto":
            steps_per_switch = max(1, int(round(self.cfg["switch_seconds"] / 1.5)))
            show_gpu = ((self._cycle_tick // steps_per_switch) % 2 == 1) and gpu is not None
            shown_temp, shown_lbl = (gpu, "GPU") if show_gpu else (cpu, "CPU")
        else:
            shown_temp, shown_lbl = cpu, "CPU"

        self.lcd_preview.update_reading(shown_temp, shown_lbl, int(self.cfg["clamp_max"]))

    def _refresh_logs(self) -> None:
        self.txt_logs.setPlainText(fetch_service_logs())
        scrollbar = self.txt_logs.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _refresh_all(self) -> None:
        self._refresh_status()
        self._refresh_sensors()
        self._refresh_logs()

    def _on_tick(self) -> None:
        self._cycle_tick += 1
        self._refresh_status()
        self._refresh_sensors()
        if self.chk_auto_logs.isChecked() and self.tabs.currentIndex() == 2:
            self._refresh_logs()


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(STYLESHEET)
    window = WalrusGuiWindow()
    window.show()
    raise SystemExit(app.exec())


if __name__ == "__main__":
    main()
