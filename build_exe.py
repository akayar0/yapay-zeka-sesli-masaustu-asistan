"""Sesli AI Asistan uygulamasını tek dosya Windows .exe olarak derler (PyInstaller)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    icon_ico = ROOT / "assets" / "app_icon.ico"
    icon_png = ROOT / "assets" / "app_icon.png"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "SesliAIAsistan",
        "--icon",
        str(icon_ico),
        "--add-data",
        f"{icon_ico};assets",
        "--add-data",
        f"{icon_png};assets",
        "--collect-all",
        "_sounddevice_data",
        "--collect-data",
        "certifi",
        "--collect-submodules",
        "edge_tts",
        "--hidden-import",
        "PySide6.QtMultimedia",
        "--hidden-import",
        "PySide6.QtNetwork",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "unittest",
        "--exclude-module",
        "pytest",
        str(ROOT / "main.py"),
    ]

    print("PyInstaller derlemesi başlatılıyor...")
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode == 0:
        out_exe = ROOT / "dist" / "SesliAIAsistan.exe"
        size_mb = out_exe.stat().st_size / (1024 * 1024) if out_exe.exists() else 0.0
        print(f"\nDerleme tamamlandı: {out_exe} ({size_mb:.1f} MB)")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
