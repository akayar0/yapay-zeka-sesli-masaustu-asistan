"""Masaüstüne özel simgeli 'Sesli AI Asistan' Windows uygulama kısayolu oluşturur."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from core.config import APP_ICON_ICO, BASE_DIR
from core.desktop_actions import get_desktop_path


def create_desktop_shortcut(shortcut_name: str = "Sesli AI Asistan") -> Path:
    desktop_dir = get_desktop_path()
    shortcut_path = desktop_dir / f"{shortcut_name}.lnk"

    pythonw = BASE_DIR / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        pythonw = Path(sys.executable)

    main_py = BASE_DIR / "main.py"
    icon_ico = APP_ICON_ICO

    def _ps_escape(val: str) -> str:
        return val.replace("'", "''")

    ps_script = f"""
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut('{_ps_escape(str(shortcut_path))}')
$shortcut.TargetPath = '{_ps_escape(str(pythonw))}'
$shortcut.Arguments = '"{_ps_escape(str(main_py))}"'
$shortcut.WorkingDirectory = '{_ps_escape(str(BASE_DIR))}'
$shortcut.Description = 'Yapay Zeka Destekli Masaustu Sesli Asistan'
$shortcut.IconLocation = '{_ps_escape(str(icon_ico))},0'
$shortcut.WindowStyle = 1
$shortcut.Save()
Write-Output $shortcut.FullName
"""
    res = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            ps_script,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or res.stdout.strip() or "Kısayol oluşturulamadı.")
    return shortcut_path


if __name__ == "__main__":
    created = create_desktop_shortcut()
    print(f"SHORTCUT_CREATED: {created}")
