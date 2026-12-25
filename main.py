"""Yapay Zeka Destekli Masaüstü Sesli Asistan — Uygulama giriş noktası."""

from __future__ import annotations

import ctypes
import os
import sys

from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from core.config import APP_ICON_ICO, APP_ICON_PNG, APP_VERSION, AppConfig
from ui.main_window import MainWindow
from ui.styles import get_stylesheet, set_active_theme


def _configure_windows_taskbar_id() -> None:
    """Windows görev çubuğunun Python yerine özel uygulama simgemizi göstermesini sağlar."""
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "SesliAIAsistan.MasaustuUygulama.2"
        )
    except Exception:
        pass


def main() -> int:
    _configure_windows_taskbar_id()

    app = QApplication(sys.argv)
    app.setApplicationName("Sesli AI Asistan")
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("SesliAsistan")
    app.setFont(QFont("Segoe UI", 10))

    config = AppConfig.load()
    set_active_theme(config.theme)
    app.setStyleSheet(get_stylesheet(config.theme))

    icon_path = APP_ICON_ICO if APP_ICON_ICO.exists() else APP_ICON_PNG
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow(config)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
