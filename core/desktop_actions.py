"""İzin kontrollü, güvenli Windows masaüstü dosya/klasör ve sistem aracı işlem modülü.

Güvenlik kuralları:
- Yalnızca kullanıcı 'Dosya ve İşlem İzni'ni (action_permission_granted=True) açıkça verdiğinde çalışır.
- Kalıcı silme veya Windows sistem klasörlerine yazma/değiştirme işlemleri kesinlikle engellidir.
- Masaüstü, Belgeler, İndirilenler gibi özel Windows klasörlerini (OneDrive yönlendirmesi dahil) doğru çözümler.
"""

from __future__ import annotations

import ctypes
import difflib
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import uuid
import webbrowser
from collections import deque
from pathlib import Path
from typing import Any

import psutil

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Windows Known Folder GUID tanımları
_KNOWN_FOLDER_GUIDS = {
    "desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
    "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
    "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
    "music": "{4BD8D571-6D19-48D3-BE97-422220080E43}",
    "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}",
}

_LOCATION_ALIASES = {
    "masaüstü": "desktop",
    "masaustu": "desktop",
    "masa üstü": "desktop",
    "masa ustu": "desktop",
    "masaüstünde": "desktop",
    "masaustunde": "desktop",
    "masaüstüne": "desktop",
    "masaustune": "desktop",
    "desktop": "desktop",
    "belgeler": "documents",
    "belgelerim": "documents",
    "documents": "documents",
    "indirilenler": "downloads",
    "downloads": "downloads",
    "resimler": "pictures",
    "resimlerim": "pictures",
    "pictures": "pictures",
    "müzik": "music",
    "muzik": "music",
    "music": "music",
    "videolar": "videos",
    "videos": "videos",
}

_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

_PROTECTED_ROOT_PREFIXES = (
    "windows",
    "program files",
    "program files (x86)",
    "programdata",
    "system volume information",
    "$recycle.bin",
    "recovery",
)


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _get_windows_known_folder(key: str) -> Path:
    """Windows Shell API (SHGetKnownFolderPath) ile gerçek Masaüstü/Belgeler yolunu bulur."""
    fallback_map = {
        "desktop": Path.home() / "Desktop",
        "documents": Path.home() / "Documents",
        "downloads": Path.home() / "Downloads",
        "pictures": Path.home() / "Pictures",
        "music": Path.home() / "Music",
        "videos": Path.home() / "Videos",
    }
    fallback = fallback_map.get(key, Path.home() / "Desktop")
    if os.name != "nt" or key not in _KNOWN_FOLDER_GUIDS:
        return fallback

    try:
        guid_obj = uuid.UUID(_KNOWN_FOLDER_GUIDS[key])
        guid_struct = _GUID(
            guid_obj.time_low,
            guid_obj.time_mid,
            guid_obj.time_hi_version,
            (ctypes.c_ubyte * 8)(*guid_obj.bytes[8:]),
        )
        path_ptr = ctypes.c_wchar_p()
        hr = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(guid_struct),
            0,
            None,
            ctypes.byref(path_ptr),
        )
        if hr == 0 and path_ptr.value:
            resolved = Path(path_ptr.value)
            ctypes.windll.ole32.CoTaskMemFree(path_ptr)
            if resolved.exists():
                return resolved
    except Exception:
        pass

    return fallback


def get_desktop_path() -> Path:
    """Kullanıcının gerçek Masaüstü klasör yolunu döndürür."""
    return _get_windows_known_folder("desktop")


def resolve_location(location: str = "masaüstü") -> Path:
    """Türkçe/İngilizce konum adını veya sürücü/klasör yolunu gerçek Path nesnesine çevirir."""
    raw = (location or "masaüstü").strip().strip('"').strip("'")
    if not raw:
        return get_desktop_path()

    norm = raw.lower().replace("\\", "/").strip("/")
    if norm in _LOCATION_ALIASES:
        return _get_windows_known_folder(_LOCATION_ALIASES[norm])

    # Örn: "masaüstü/projeler" veya "desktop/okul" biçimini destekle
    parts = norm.split("/", 1)
    if len(parts) == 2 and parts[0] in _LOCATION_ALIASES:
        base = _get_windows_known_folder(_LOCATION_ALIASES[parts[0]])
        rel_sub = raw.replace("\\", "/").split("/", 1)[1].strip("/")
        return (base / rel_sub).resolve()

    # Sadece sürücü harfi: "D", "D:", "D:\"
    if re.fullmatch(r"[a-zA-Z]:?", raw):
        drive = f"{raw[0].upper()}:\\"
        return Path(drive)

    candidate = Path(raw).expanduser()
    if candidate.is_absolute():
        return candidate.resolve()

    # Göreli bir konum adı verildiyse Masaüstü altında çöz
    return (get_desktop_path() / candidate).resolve()


def _is_protected_system_path(target: Path) -> bool:
    """Windows kritik sistem klasörlerini korur."""
    resolved = target.resolve()
    parts = [p.lower() for p in resolved.parts]
    if len(parts) >= 2:
        # parts[0] genelde 'c:\\', parts[1] kök klasör adıdır
        root_folder = parts[1]
        if root_folder in _PROTECTED_ROOT_PREFIXES:
            return True
    for part in parts:
        if part in ("system volume information", "$recycle.bin"):
            return True
    return False


def _sanitize_relative_segments(raw_name: str) -> list[str]:
    """Klasör/dosya adındaki geçersiz Windows karakterlerini ve '..' kaçışlarını doğrular."""
    cleaned = (raw_name or "").strip().replace("\\", "/")
    if not cleaned:
        raise ValueError("Ad boş olamaz.")

    segments: list[str] = []
    for seg in cleaned.split("/"):
        seg = seg.strip()
        if not seg:
            continue
        if seg in (".", ".."):
            raise ValueError("Güvenlik nedeniyle göreli üst dizin ('..') kullanılamaz.")
        if re.search(r'[<>:"|?*]', seg):
            raise ValueError(f"Geçersiz Windows dosya/klasör karakteri içeriyor: {seg}")
        stem = seg.split(".")[0].upper()
        if stem in _WINDOWS_RESERVED_NAMES:
            raise ValueError(f"Windows tarafından ayrılmış isim kullanılamaz: {seg}")
        if seg.endswith(".") or seg.endswith(" "):
            seg = seg.rstrip(". ")
        if not seg:
            raise ValueError("Geçerli bir ad belirtin.")
        segments.append(seg)

    if not segments:
        raise ValueError("Geçerli bir ad belirtin.")
    return segments


def _permission_denied_payload(action_title: str) -> dict[str, Any]:
    return {
        "card_type": "action_result",
        "success": False,
        "permission_denied": True,
        "action_title": action_title,
        "message": (
            "Dosya ve İşlem İzni kapalı olduğu için bu işlem yapılmadı. "
            "Sol menüden '🗂 İşlem İzni' düğmesini açarak tekrar isteyebilirsiniz."
        ),
    }


def create_folder(
    folder_name: str,
    location: str = "masaüstü",
    permission_granted: bool = False,
) -> dict[str, Any]:
    """Belirtilen konumda (varsayılan: Masaüstü) yeni klasör oluşturur."""
    if not permission_granted:
        return _permission_denied_payload("Klasör Oluşturma")

    try:
        base_dir = resolve_location(location)
        segments = _sanitize_relative_segments(folder_name)
        target_path = (base_dir.joinpath(*segments)).resolve()

        if _is_protected_system_path(target_path):
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Klasör Oluşturma",
                "path": str(target_path),
                "message": "Güvenlik kuralı gereği Windows sistem klasörleri içinde işlem yapılamaz.",
            }

        # Sürücü var mı kontrol et
        drive_root = Path(target_path.anchor)
        if not drive_root.exists():
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Klasör Oluşturma",
                "path": str(target_path),
                "message": f"{target_path.anchor} sürücüsü bulunamadı.",
            }

        already_exists = target_path.exists()
        if already_exists and target_path.is_file():
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Klasör Oluşturma",
                "path": str(target_path),
                "message": f"Bu konumda aynı isimde bir dosya zaten mevcut: {target_path}",
            }

        target_path.mkdir(parents=True, exist_ok=True)
        return {
            "card_type": "action_result",
            "success": True,
            "already_existed": already_exists,
            "action_title": "Klasör Oluşturuldu" if not already_exists else "Klasör Zaten Mevcut",
            "name": target_path.name,
            "path": str(target_path),
            "message": (
                f"'{target_path.name}' klasörü başarıyla oluşturuldu: {target_path}"
                if not already_exists
                else f"'{target_path.name}' klasörü bu konumda zaten mevcuttu: {target_path}"
            ),
        }
    except Exception as exc:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Klasör Oluşturma",
            "message": f"Klasör oluşturulamadı: {exc}",
        }


def create_text_file(
    file_name: str,
    content: str = "",
    location: str = "masaüstü",
    permission_granted: bool = False,
) -> dict[str, Any]:
    """Belirtilen konumda (varsayılan: Masaüstü) yeni bir metin/not dosyası oluşturur (var olanın üzerine yazmaz)."""
    if not permission_granted:
        return _permission_denied_payload("Metin Dosyası Oluşturma")

    try:
        base_dir = resolve_location(location)
        segments = _sanitize_relative_segments(file_name)
        if "." not in segments[-1]:
            segments[-1] = f"{segments[-1]}.txt"

        target_path = (base_dir.joinpath(*segments)).resolve()
        if _is_protected_system_path(target_path):
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Dosya Oluşturma",
                "path": str(target_path),
                "message": "Güvenlik kuralı gereği Windows sistem klasörleri içinde dosya oluşturulamaz.",
            }

        if target_path.exists():
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Dosya Zaten Mevcut",
                "path": str(target_path),
                "message": f"Veri kaybını önlemek için mevcut dosyanın üzerine yazılmadı: {target_path}",
            }

        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(content or "", encoding="utf-8")
        return {
            "card_type": "action_result",
            "success": True,
            "action_title": "Dosya Oluşturuldu",
            "name": target_path.name,
            "path": str(target_path),
            "message": f"'{target_path.name}' dosyası oluşturuldu: {target_path}",
        }
    except Exception as exc:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Dosya Oluşturma",
            "message": f"Dosya oluşturulamadı: {exc}",
        }


def rename_item(
    old_name: str,
    new_name: str,
    location: str = "masaüstü",
    permission_granted: bool = False,
) -> dict[str, Any]:
    """Belirtilen konumdaki bir klasörün veya dosyanın adını güvenli şekilde değiştirir."""
    if not permission_granted:
        return _permission_denied_payload("Yeniden Adlandırma")

    try:
        base_dir = resolve_location(location)
        old_segs = _sanitize_relative_segments(old_name)
        new_segs = _sanitize_relative_segments(new_name)
        if len(new_segs) != 1:
            raise ValueError("Yeni ad yalnızca klasör veya dosya adı olmalıdır.")

        source = (base_dir.joinpath(*old_segs)).resolve()
        dest = (source.parent / new_segs[0]).resolve()

        if _is_protected_system_path(source) or _is_protected_system_path(dest):
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Yeniden Adlandırma",
                "message": "Güvenlik kuralı gereği sistem klasörlerinde yeniden adlandırma yapılamaz.",
            }

        if not source.exists():
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Yeniden Adlandırma",
                "path": str(source),
                "message": f"'{old_name}' bulunamadı: {source}",
            }

        if dest.exists():
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Yeniden Adlandırma",
                "path": str(dest),
                "message": f"'{new_name}' adında bir öğe zaten mevcut: {dest}",
            }

        source.rename(dest)
        return {
            "card_type": "action_result",
            "success": True,
            "action_title": "Yeniden Adlandırıldı",
            "name": dest.name,
            "path": str(dest),
            "message": f"'{source.name}' öğesinin adı '{dest.name}' olarak değiştirildi: {dest}",
        }
    except Exception as exc:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Yeniden Adlandırma",
            "message": f"Yeniden adlandırılamadı: {exc}",
        }


def list_folder_contents(location: str = "masaüstü", limit: int = 25) -> dict[str, Any]:
    """Masaüstü, Belgeler, İndirilenler veya belirtilen klasördeki öğeleri listeler (salt-okunur)."""
    try:
        target = resolve_location(location)
        if not target.exists() or not target.is_dir():
            return {
                "card_type": "folder_list",
                "found": False,
                "path": str(target),
                "message": f"Klasör bulunamadı: {target}",
            }

        safe_limit = max(5, min(50, int(limit or 25)))
        folders: list[str] = []
        files: list[str] = []
        with os.scandir(target) as it:
            for entry in it:
                if entry.name.startswith(".") or entry.name.lower() == "desktop.ini":
                    continue
                if entry.is_dir(follow_symlinks=False):
                    folders.append(entry.name)
                else:
                    files.append(entry.name)

        folders.sort(key=str.lower)
        files.sort(key=str.lower)
        return {
            "card_type": "folder_list",
            "found": True,
            "path": str(target),
            "folder_count": len(folders),
            "file_count": len(files),
            "folders": folders[:safe_limit],
            "files": files[:safe_limit],
        }
    except Exception as exc:
        return {
            "card_type": "folder_list",
            "found": False,
            "message": f"Klasör içeriği okunamadı: {exc}",
        }


_SPECIAL_EXPLORER_SHELL_TARGETS: dict[str, tuple[str, str]] = {
    "geri donusum kutusu": ("Geri Dönüşüm Kutusu", "shell:RecycleBinFolder"),
    "cop kutusu": ("Geri Dönüşüm Kutusu", "shell:RecycleBinFolder"),
    "recycle bin": ("Geri Dönüşüm Kutusu", "shell:RecycleBinFolder"),
    "bu bilgisayar": ("Bu Bilgisayar", "shell:MyComputerFolder"),
    "bilgisayarim": ("Bu Bilgisayar", "shell:MyComputerFolder"),
    "this pc": ("Bu Bilgisayar", "shell:MyComputerFolder"),
    "hizli erisim": ("Hızlı Erişim", "shell:Quick Access"),
    "quick access": ("Hızlı Erişim", "shell:Quick Access"),
    "baslangic klasoru": ("Başlangıç Klasörü", "shell:Startup"),
    "startup folder": ("Başlangıç Klasörü", "shell:Startup"),
}

_SPECIAL_ENV_FOLDERS: dict[str, str] = {
    "temp": "TEMP",
    "gecici dosyalar": "TEMP",
    "appdata": "APPDATA",
    "localappdata": "LOCALAPPDATA",
}


def open_in_explorer(
    location: str = "masaüstü",
    permission_granted: bool = False,
) -> dict[str, Any]:
    """Belirtilen klasörü, sürücüyü veya özel Windows konumunu (Geri Dönüşüm Kutusu, Bu Bilgisayar, Temp, AppData vb.) Dosya Gezgini'nde açar."""
    if not permission_granted:
        return _permission_denied_payload("Klasörü Açma")

    try:
        raw_norm = (location or "masaüstü").translate(_TR_ASCII_MAP).lower().strip()
        if raw_norm in _SPECIAL_EXPLORER_SHELL_TARGETS:
            title, shell_uri = _SPECIAL_EXPLORER_SHELL_TARGETS[raw_norm]
            if os.name == "nt":
                subprocess.Popen(["explorer.exe", shell_uri])
            return {
                "card_type": "action_result",
                "success": True,
                "action_title": f"{title} Açıldı",
                "message": f"Windows Dosya Gezgini'nde {title} açıldı.",
            }

        if raw_norm in _SPECIAL_ENV_FOLDERS:
            env_val = os.environ.get(_SPECIAL_ENV_FOLDERS[raw_norm], "")
            if env_val and Path(env_val).exists():
                target = Path(env_val)
            else:
                target = resolve_location(location)
        else:
            target = resolve_location(location)

        if not target.exists():
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Klasörü Açma",
                "path": str(target),
                "message": f"Belirtilen yol bulunamadı: {target}",
            }

        if os.name == "nt":
            if target.is_file():
                subprocess.Popen(["explorer.exe", f"/select,{target}"])
            else:
                subprocess.Popen(["explorer.exe", str(target)])

        return {
            "card_type": "action_result",
            "success": True,
            "action_title": "Dosya Gezgini Açıldı",
            "path": str(target),
            "message": f"Windows Dosya Gezgini'nde açıldı: {target}",
        }
    except Exception as exc:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Klasörü Açma",
            "message": f"Klasör açılamadı: {exc}",
        }


WINDOWS_SETTINGS_PAGES: dict[str, tuple[str, str]] = {
    # Kişiselleştirme ve Görünüm
    "wallpaper": ("Duvar Kağıdı (Arka Plan) Ayarları", "ms-settings:personalization-background"),
    "background": ("Duvar Kağıdı (Arka Plan) Ayarları", "ms-settings:personalization-background"),
    "duvar_kagidi": ("Duvar Kağıdı (Arka Plan) Ayarları", "ms-settings:personalization-background"),
    "arka_plan": ("Duvar Kağıdı (Arka Plan) Ayarları", "ms-settings:personalization-background"),
    "personalization": ("Kişiselleştirme Ayarları", "ms-settings:personalization"),
    "kisisellestirme": ("Kişiselleştirme Ayarları", "ms-settings:personalization"),
    "colors": ("Renkler ve Tema Ayarları", "ms-settings:colors"),
    "renkler": ("Renkler ve Tema Ayarları", "ms-settings:colors"),
    "dark_mode": ("Renkler ve Koyu Tema Ayarları", "ms-settings:colors"),
    "tema": ("Renkler ve Tema Ayarları", "ms-settings:colors"),
    "themes": ("Temalar", "ms-settings:themes"),
    "temalar": ("Temalar", "ms-settings:themes"),
    "lockscreen": ("Kilit Ekranı Ayarları", "ms-settings:lockscreen"),
    "kilit_ekrani": ("Kilit Ekranı Ayarları", "ms-settings:lockscreen"),
    "taskbar": ("Görev Çubuğu Ayarları", "ms-settings:taskbar"),
    "gorev_cubugu": ("Görev Çubuğu Ayarları", "ms-settings:taskbar"),
    "fonts": ("Yazı Tipleri", "ms-settings:fonts"),
    # Sistem, Ekran, Ses, Depolama, Pil
    "display": ("Ekran ve Çözünürlük Ayarları", "ms-settings:display"),
    "ekran": ("Ekran ve Çözünürlük Ayarları", "ms-settings:display"),
    "cozunurluk": ("Ekran ve Çözünürlük Ayarları", "ms-settings:display"),
    "nightlight": ("Gece Işığı Ayarları", "ms-settings:nightlight"),
    "gece_isigi": ("Gece Işığı Ayarları", "ms-settings:nightlight"),
    "sound": ("Ses Ayarları", "ms-settings:sound"),
    "ses": ("Ses Ayarları", "ms-settings:sound"),
    "notifications": ("Bildirim Ayarları", "ms-settings:notifications"),
    "bildirimler": ("Bildirim Ayarları", "ms-settings:notifications"),
    "storage_settings": ("Depolama Ayarları", "ms-settings:storagesense"),
    "storage": ("Depolama Ayarları", "ms-settings:storagesense"),
    "depolama": ("Depolama Ayarları", "ms-settings:storagesense"),
    "battery_settings": ("Pil ve Güç Ayarları", "ms-settings:powersleep"),
    "battery": ("Pil ve Güç Ayarları", "ms-settings:powersleep"),
    "power": ("Pil ve Güç Ayarları", "ms-settings:powersleep"),
    "pil": ("Pil ve Güç Ayarları", "ms-settings:powersleep"),
    "guc": ("Pil ve Güç Ayarları", "ms-settings:powersleep"),
    "battery_saver": ("Pil Tasarrufu Ayarları", "ms-settings:batterysaver"),
    "pil_tasarrufu": ("Pil Tasarrufu Ayarları", "ms-settings:batterysaver"),
    "about": ("Sistem Hakkında", "ms-settings:about"),
    "sistem_hakkinda": ("Sistem Hakkında", "ms-settings:about"),
    # Ağ, Bluetooth, Cihazlar
    "wifi": ("Wi-Fi Ayarları", "ms-settings:network-wifi"),
    "ethernet": ("Ethernet Ayarları", "ms-settings:network-ethernet"),
    "vpn": ("VPN Ayarları", "ms-settings:network-vpn"),
    "proxy": ("Proxy Ayarları", "ms-settings:network-proxy"),
    "hotspot": ("Mobil Etkin Nokta Ayarları", "ms-settings:network-mobilehotspot"),
    "airplane_mode": ("Uçak Modu Ayarları", "ms-settings:network-airplanemode"),
    "network": ("Ağ ve İnternet Ayarları", "ms-settings:network-status"),
    "ag": ("Ağ ve İnternet Ayarları", "ms-settings:network-status"),
    "bluetooth": ("Bluetooth ve Cihaz Ayarları", "ms-settings:bluetooth"),
    "devices": ("Bluetooth ve Cihazlar", "ms-settings:connecteddevices"),
    "usb": ("USB Ayarları", "ms-settings:usb"),
    "printers": ("Yazıcılar ve Tarayıcılar", "ms-settings:printers"),
    "yazicilar": ("Yazıcılar ve Tarayıcılar", "ms-settings:printers"),
    "mouse": ("Fare ve Dokunmatik Yüzey Ayarları", "ms-settings:mousetouchpad"),
    "fare": ("Fare ve Dokunmatik Yüzey Ayarları", "ms-settings:mousetouchpad"),
    "touchpad": ("Dokunmatik Yüzey Ayarları", "ms-settings:devices-touchpad"),
    "keyboard": ("Yazma ve Klavye Ayarları", "ms-settings:typing"),
    "klavye": ("Yazma ve Klavye Ayarları", "ms-settings:typing"),
    # Uygulamalar, Güncelleme, Güvenlik, Gizlilik
    "apps": ("Yüklü Uygulamalar", "ms-settings:appsfeatures"),
    "installed_apps": ("Yüklü Uygulamalar", "ms-settings:appsfeatures"),
    "uygulamalar": ("Yüklü Uygulamalar", "ms-settings:appsfeatures"),
    "default_apps": ("Varsayılan Uygulamalar", "ms-settings:defaultapps"),
    "varsayilan_uygulamalar": ("Varsayılan Uygulamalar", "ms-settings:defaultapps"),
    "startup_apps": ("Başlangıç Uygulamaları", "ms-settings:startupapps"),
    "baslangic_uygulamalari": ("Başlangıç Uygulamaları", "ms-settings:startupapps"),
    "windows_update": ("Windows Update Ayarları", "ms-settings:windowsupdate"),
    "guncelleme": ("Windows Update Ayarları", "ms-settings:windowsupdate"),
    "recovery": ("Kurtarma ve Sıfırlama Ayarları", "ms-settings:recovery"),
    "kurtarma": ("Kurtarma ve Sıfırlama Ayarları", "ms-settings:recovery"),
    "troubleshoot": ("Sorun Giderme Ayarları", "ms-settings:troubleshoot"),
    "sorun_giderme": ("Sorun Giderme Ayarları", "ms-settings:troubleshoot"),
    "windows_security": ("Windows Güvenliği", "ms-settings:windowsdefender"),
    "guvenlik": ("Windows Güvenliği", "ms-settings:windowsdefender"),
    "defender": ("Windows Güvenliği", "ms-settings:windowsdefender"),
    "privacy": ("Gizlilik ve Güvenlik Ayarları", "ms-settings:privacy"),
    "gizlilik": ("Gizlilik ve Güvenlik Ayarları", "ms-settings:privacy"),
    "privacy_microphone": ("Mikrofon Gizlilik Ayarları", "ms-settings:privacy-microphone"),
    "mikrofon_gizlilik": ("Mikrofon Gizlilik Ayarları", "ms-settings:privacy-microphone"),
    "privacy_camera": ("Kamera Gizlilik Ayarları", "ms-settings:privacy-webcam"),
    "kamera_gizlilik": ("Kamera Gizlilik Ayarları", "ms-settings:privacy-webcam"),
    "privacy_location": ("Konum Gizlilik Ayarları", "ms-settings:privacy-location"),
    "konum": ("Konum Gizlilik Ayarları", "ms-settings:privacy-location"),
    # Zaman, Dil, Hesaplar, Oyun, Erişilebilirlik, Pano, Çoklu Görev
    "date_time": ("Tarih ve Saat Ayarları", "ms-settings:dateandtime"),
    "tarih_saat": ("Tarih ve Saat Ayarları", "ms-settings:dateandtime"),
    "language": ("Dil ve Bölge Ayarları", "ms-settings:regionlanguage"),
    "dil": ("Dil ve Bölge Ayarları", "ms-settings:regionlanguage"),
    "accounts": ("Hesap Ayarları", "ms-settings:yourinfo"),
    "hesaplar": ("Hesap Ayarları", "ms-settings:yourinfo"),
    "signin": ("Oturum Açma ve Parola/PIN Seçenekleri", "ms-settings:signinoptions"),
    "parola": ("Oturum Açma ve Parola/PIN Seçenekleri", "ms-settings:signinoptions"),
    "pin": ("Oturum Açma ve Parola/PIN Seçenekleri", "ms-settings:signinoptions"),
    "gaming": ("Oyun Modu Ayarları", "ms-settings:gaming-gamemode"),
    "oyun": ("Oyun Modu Ayarları", "ms-settings:gaming-gamemode"),
    "accessibility": ("Erişilebilirlik Ayarları", "ms-settings:easeofaccess-display"),
    "erisilebilirlik": ("Erişilebilirlik Ayarları", "ms-settings:easeofaccess-display"),
    "clipboard": ("Pano Ayarları", "ms-settings:clipboard"),
    "pano": ("Pano Ayarları", "ms-settings:clipboard"),
    "multitasking": ("Çoklu Görev Ayarları", "ms-settings:multitasking"),
    "activation": ("Windows Etkinleştirme", "ms-settings:activation"),
    "etkinlestirme": ("Windows Etkinleştirme", "ms-settings:activation"),
    "settings_home": ("Windows Ayarlar", "ms-settings:"),
    "ayarlar": ("Windows Ayarlar", "ms-settings:"),
}

_TR_ASCII_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def resolve_windows_settings_uri(utility: str) -> tuple[str, str] | None:
    """Ayar takma adını veya resmi ms-settings URI'sini güvenli biçimde doğrular ve çözümler."""
    raw = (utility or "").strip()
    if not raw:
        return None

    low = raw.lower()
    if low.startswith("ms-settings:"):
        # Yalnızca güvenli resmi ms-settings:<sayfa-adi> formatına izin ver
        if re.fullmatch(r"ms-settings:[a-z0-9\-_]*", low):
            for _alias, (title, uri) in WINDOWS_SETTINGS_PAGES.items():
                if uri == low:
                    return title, low
            return "Windows Ayarları", low
        return None

    norm = raw.translate(_TR_ASCII_MAP).lower().strip()
    norm = re.sub(r"[\s\-]+", "_", norm)
    if norm in WINDOWS_SETTINGS_PAGES:
        return WINDOWS_SETTINGS_PAGES[norm]
    return None


def open_windows_settings(
    target: str,
    permission_granted: bool = False,
) -> dict[str, Any]:
    """Windows Ayarları uygulamasında istenen herhangi bir ayar sayfasını açar."""
    if not permission_granted:
        return _permission_denied_payload("Windows Ayarları Açma")

    if os.name != "nt":
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Windows Ayarları",
            "message": "Windows Ayarları yalnızca Windows işletim sisteminde açılabilir.",
        }

    resolved = resolve_windows_settings_uri(target)
    if resolved is None:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Windows Ayarları",
            "message": (
                f"Geçerli bir Windows Ayarları sayfası eşleştirilemedi: '{target}'. "
                "Resmi bir 'ms-settings:...' adresi veya bilinen bir ayar adı verin."
            ),
        }

    title, uri = resolved
    try:
        os.startfile(uri)
        return {
            "card_type": "action_result",
            "success": True,
            "action_title": f"{title} Açıldı",
            "message": f"Windows {title} sayfası açıldı ({uri}).",
        }
    except Exception as exc:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": title,
            "message": f"Ayarlar sayfası açılamadı ({uri}): {exc}",
        }


# Yerleşik güvenli Windows sistem ve Denetim Masası araçları
_BUILTIN_SYSTEM_TOOLS: dict[str, tuple[str, list[str]]] = {
    "task_manager": ("Görev Yöneticisi", ["taskmgr.exe"]),
    "gorev_yoneticisi": ("Görev Yöneticisi", ["taskmgr.exe"]),
    "control_panel": ("Denetim Masası", ["control.exe"]),
    "denetim_masasi": ("Denetim Masası", ["control.exe"]),
    "device_manager": ("Aygıt Yöneticisi", ["mmc.exe", "devmgmt.msc"]),
    "aygit_yoneticisi": ("Aygıt Yöneticisi", ["mmc.exe", "devmgmt.msc"]),
    "disk_management": ("Disk Yönetimi", ["mmc.exe", "diskmgmt.msc"]),
    "disk_yonetimi": ("Disk Yönetimi", ["mmc.exe", "diskmgmt.msc"]),
    "services": ("Windows Hizmetleri", ["mmc.exe", "services.msc"]),
    "hizmetler": ("Windows Hizmetleri", ["mmc.exe", "services.msc"]),
    "event_viewer": ("Olay Görüntüleyicisi", ["mmc.exe", "eventvwr.msc"]),
    "olay_goruntuleyicisi": ("Olay Görüntüleyicisi", ["mmc.exe", "eventvwr.msc"]),
    "computer_management": ("Bilgisayar Yönetimi", ["mmc.exe", "compmgmt.msc"]),
    "bilgisayar_yonetimi": ("Bilgisayar Yönetimi", ["mmc.exe", "compmgmt.msc"]),
    "network_connections": ("Ağ Bağlantıları", ["control.exe", "ncpa.cpl"]),
    "ag_baglantilari": ("Ağ Bağlantıları", ["control.exe", "ncpa.cpl"]),
    "programs_and_features": ("Program Ekle veya Kaldır", ["control.exe", "appwiz.cpl"]),
    "program_ekle_kaldir": ("Program Ekle veya Kaldır", ["control.exe", "appwiz.cpl"]),
    "power_options": ("Klasik Güç Seçenekleri", ["control.exe", "powercfg.cpl"]),
    "guc_secenekleri": ("Klasik Güç Seçenekleri", ["control.exe", "powercfg.cpl"]),
    "sound_classic": ("Klasik Ses Aygıtları", ["control.exe", "mmsys.cpl"]),
    "system_properties": ("Sistem Özellikleri ve Ortam Değişkenleri", ["control.exe", "sysdm.cpl"]),
    "sistem_ozellikleri": ("Sistem Özellikleri ve Ortam Değişkenleri", ["control.exe", "sysdm.cpl"]),
    "environment_variables": ("Ortam Değişkenleri", ["rundll32.exe", "sysdm.cpl,EditEnvironmentVariables"]),
    "ortam_degiskenleri": ("Ortam Değişkenleri", ["rundll32.exe", "sysdm.cpl,EditEnvironmentVariables"]),
    "firewall": ("Windows Güvenlik Duvarı", ["control.exe", "firewall.cpl"]),
    "guvenlik_duvari": ("Windows Güvenlik Duvarı", ["control.exe", "firewall.cpl"]),
    "resource_monitor": ("Kaynak İzleyicisi", ["resmon.exe"]),
    "kaynak_izleyicisi": ("Kaynak İzleyicisi", ["resmon.exe"]),
    "performance_monitor": ("Performans İzleyicisi", ["mmc.exe", "perfmon.msc"]),
    "system_info": ("Sistem Bilgisi (msinfo32)", ["msinfo32.exe"]),
    "sistem_bilgisi": ("Sistem Bilgisi (msinfo32)", ["msinfo32.exe"]),
    "dxdiag": ("DirectX Tanılama Aracı", ["dxdiag.exe"]),
    "msconfig": ("Sistem Yapılandırması", ["msconfig.exe"]),
    "remote_desktop": ("Uzak Masaüstü Bağlantısı", ["mstsc.exe"]),
    "uzak_masaustu": ("Uzak Masaüstü Bağlantısı", ["mstsc.exe"]),
    "calculator": ("Hesap Makinesi", ["calc.exe"]),
    "hesap_makinesi": ("Hesap Makinesi", ["calc.exe"]),
    "notepad": ("Not Defteri", ["notepad.exe"]),
    "not_defteri": ("Not Defteri", ["notepad.exe"]),
    "paint": ("Paint", ["mspaint.exe"]),
    "magnifier": ("Büyüteç", ["magnify.exe"]),
    "on_screen_keyboard": ("Ekran Klavyesi", ["osk.exe"]),
    "character_map": ("Karakter Eşlem", ["charmap.exe"]),
    "cmd": ("Komut İstemi (CMD)", ["cmd.exe"]),
    "powershell": ("Windows PowerShell", ["powershell.exe"]),
}


def resolve_system32_applet(name: str) -> tuple[str, list[str]] | None:
    """System32 klasöründe gerçekten var olan güvenli .cpl veya .msc aracını doğrular."""
    clean = (name or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_\-]+\.(?:cpl|msc)", clean):
        return None
    sys_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    applet_path = sys_root / "System32" / clean
    if not applet_path.is_file():
        return None
    if clean.endswith(".cpl"):
        return f"Denetim Masası Aracı ({clean})", ["control.exe", str(applet_path)]
    return f"Yönetim Konsolu ({clean})", ["mmc.exe", str(applet_path)]


def open_system_tool(
    tool: str,
    drive_letter: str = "C",
    permission_granted: bool = False,
) -> dict[str, Any]:
    """Windows yerleşik sistem/Denetim Masası araçlarını (.msc, .cpl, Disk Temizleme, Pil Raporu, Terminal vb.) açar."""
    if not permission_granted:
        return _permission_denied_payload("Windows Aracı Açma")

    if os.name != "nt":
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Windows Aracı",
            "message": "Bu araç yalnızca Windows işletim sisteminde desteklenir.",
        }

    raw = (tool or "").strip()
    norm = re.sub(r"[\s\-]+", "_", raw.translate(_TR_ASCII_MAP).lower())

    try:
        if norm in ("disk_cleanup", "disk_temizleme", "cleanmgr"):
            letter = (drive_letter or "C").strip().upper()[:1]
            if not letter.isalpha():
                letter = "C"
            subprocess.Popen(["cleanmgr.exe", "/d", letter])
            return {
                "card_type": "action_result",
                "success": True,
                "action_title": f"{letter}: Disk Temizleme Açıldı",
                "message": f"{letter}: sürücüsü için Windows Disk Temizleme aracı açıldı.",
            }

        if norm in ("battery_report", "pil_raporu"):
            report_path = get_desktop_path() / "pil-raporu.html"
            res = subprocess.run(
                ["powercfg", "/batteryreport", "/output", str(report_path)],
                capture_output=True,
                text=True,
                timeout=8.0,
                creationflags=CREATE_NO_WINDOW,
            )
            if res.returncode == 0 and report_path.exists():
                os.startfile(str(report_path))
                return {
                    "card_type": "action_result",
                    "success": True,
                    "action_title": "Detaylı Pil Raporu Oluşturuldu ve Açıldı",
                    "path": str(report_path),
                    "message": f"Resmi Windows pil raporu Masaüstü'ne kaydedildi ve tarayıcıda açıldı: {report_path}",
                }
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Pil Raporu",
                "message": "Bu bilgisayarda pil raporu oluşturulamadı (pil bulunmuyor olabilir).",
            }

        if norm in ("snipping_tool", "ekran_alintisi", "ekran_goruntusu_araci"):
            os.startfile("ms-screenclip:")
            return {
                "card_type": "action_result",
                "success": True,
                "action_title": "Ekran Alıntısı Aracı Açıldı",
                "message": "Windows Ekran Alıntısı Aracı başlatıldı.",
            }

        if norm in ("store", "microsoft_store"):
            os.startfile("ms-windows-store:")
            return {
                "card_type": "action_result",
                "success": True,
                "action_title": "Microsoft Store Açıldı",
                "message": "Microsoft Store açıldı.",
            }

        if norm in ("terminal", "windows_terminal"):
            exe = shutil.which("wt.exe") or "powershell.exe"
            subprocess.Popen([exe])
            return {
                "card_type": "action_result",
                "success": True,
                "action_title": "Windows Terminal Açıldı",
                "message": "Terminal penceresi açıldı.",
            }

        if norm in _BUILTIN_SYSTEM_TOOLS:
            title, cmd = _BUILTIN_SYSTEM_TOOLS[norm]
            subprocess.Popen(cmd)
            return {
                "card_type": "action_result",
                "success": True,
                "action_title": f"{title} Açıldı",
                "message": f"Windows {title} başlatıldı.",
            }

        # System32 içindeki herhangi bir gerçek .cpl veya .msc aracını aç
        applet = resolve_system32_applet(raw)
        if applet is not None:
            title, cmd = applet
            subprocess.Popen(cmd)
            return {
                "card_type": "action_result",
                "success": True,
                "action_title": f"{title} Açıldı",
                "message": f"{title} başlatıldı.",
            }

        # Eğer Windows Ayarlar sayfası verildiyse oraya yönlendir
        if resolve_windows_settings_uri(raw) is not None:
            return open_windows_settings(raw, permission_granted=permission_granted)

        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Windows Aracı",
            "message": f"'{tool}' adlı yerleşik sistem aracı bulunamadı. Kurulu bir uygulamaysa open_application aracını kullanın.",
        }
    except Exception as exc:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Windows Aracı",
            "message": f"Araç başlatılamadı: {exc}",
        }


def open_windows_utility(
    utility: str,
    drive_letter: str = "C",
    permission_granted: bool = False,
) -> dict[str, Any]:
    """Geriye dönük uyumluluk sarmalayıcısı: ayar sayfası veya sistem aracını açar."""
    if resolve_windows_settings_uri(utility) is not None:
        return open_windows_settings(utility, permission_granted=permission_granted)
    return open_system_tool(utility, drive_letter=drive_letter, permission_granted=permission_granted)


# ---------------------------------------------------------------------------
# Kurulu Herhangi Bir Masaüstü / Microsoft Store Uygulamasını Bulup Açma
# ---------------------------------------------------------------------------
_APP_SHORTCUT_ALIASES: dict[str, list[str]] = {
    "chrome": ["google chrome", "chrome"],
    "edge": ["microsoft edge", "edge"],
    "vscode": ["visual studio code", "vs code"],
    "vs code": ["visual studio code", "vs code"],
    "word": ["microsoft word", "word"],
    "excel": ["microsoft excel", "excel"],
    "powerpoint": ["microsoft powerpoint", "powerpoint"],
    "hesap makinesi": ["hesap makinesi", "calculator"],
    "not defteri": ["not defteri", "notepad"],
    "fotograflar": ["fotograflar", "photos"],
    "kamera": ["kamera", "camera"],
    "saat": ["saat", "clock"],
    "takvim": ["takvim", "calendar"],
    "posta": ["outlook", "posta", "mail"],
}


def _norm_app_text(text: str) -> str:
    s = (text or "").translate(_TR_ASCII_MAP).lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _collect_start_menu_shortcuts() -> list[tuple[str, Path]]:
    """Başlat Menüsü kısayollarını (.lnk) güvenli biçimde tarar."""
    roots = [
        Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs",
        Path(os.environ.get("ProgramData", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs",
    ]
    found: list[tuple[str, Path]] = []
    for root in roots:
        if not root.exists():
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            for fname in filenames:
                if not fname.lower().endswith(".lnk"):
                    continue
                lower_name = fname.lower()
                if "uninstall" in lower_name or "kaldır" in lower_name or "kaldir" in lower_name:
                    continue
                p = Path(dirpath) / fname
                found.append((p.stem, p))
    return found


def _collect_start_apps_uwp() -> list[tuple[str, str]]:
    """Windows Get-StartApps üzerinden yüklü Microsoft Store / Başlat uygulamalarını okur."""
    if os.name != "nt":
        return []
    try:
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress",
            ],
            capture_output=True,
            text=True,
            timeout=5.0,
            creationflags=CREATE_NO_WINDOW,
            encoding="utf-8",
            errors="replace",
        )
        stdout = (completed.stdout or "").strip()
        if completed.returncode != 0 or not stdout:
            return []
        data = json.loads(stdout)
        if isinstance(data, dict):
            data = [data]
        results: list[tuple[str, str]] = []
        for item in data:
            name = str(item.get("Name") or "").strip()
            app_id = str(item.get("AppID") or "").strip()
            if name and app_id:
                results.append((name, app_id))
        return results
    except Exception:
        return []


def find_installed_application(app_name: str) -> dict[str, Any] | None:
    """Bilgisayarda kurulu bir uygulamayı Başlat Menüsü kısayolları veya StartApps üzerinden bulur."""
    query = _norm_app_text(app_name)
    if not query:
        return None

    search_terms = _APP_SHORTCUT_ALIASES.get(query, [query])

    def _score(candidate_name: str) -> float:
        cand = _norm_app_text(candidate_name)
        if not cand:
            return 0.0
        best = 0.0
        for term in search_terms:
            if cand == term:
                return 1.0
            if cand.startswith(term + " ") or cand == term:
                best = max(best, 0.94)
            elif term in cand:
                best = max(best, 0.86 - min(0.15, (len(cand) - len(term)) * 0.006))
            elif cand in term and len(cand) >= 4:
                best = max(best, 0.78)
            else:
                ratio = difflib.SequenceMatcher(None, term, cand).ratio()
                if ratio >= 0.74:
                    best = max(best, ratio * 0.85)
        return best

    # 1) Önce Başlat Menüsü .lnk kısayolları (hızlı ve doğrudan)
    best_match: dict[str, Any] | None = None
    best_score = 0.0
    for name, lnk_path in _collect_start_menu_shortcuts():
        sc = _score(name)
        if sc > best_score:
            best_score = sc
            best_match = {"kind": "lnk", "name": name, "target": str(lnk_path), "score": sc}

    if best_match and best_score >= 0.82:
        return best_match

    # 2) Microsoft Store / UWP uygulamaları (WhatsApp, Spotify, Fotoğraflar, Hesap Makinesi vb.)
    for name, app_id in _collect_start_apps_uwp():
        sc = _score(name)
        if sc > best_score:
            best_score = sc
            best_match = {"kind": "uwp", "name": name, "target": app_id, "score": sc}

    if best_match and best_score >= 0.65:
        return best_match
    return None


def open_application(
    app_name: str,
    permission_granted: bool = False,
) -> dict[str, Any]:
    """Bilgisayarda yüklü herhangi bir masaüstü veya Microsoft Store uygulamasını bulup açar."""
    if not permission_granted:
        return _permission_denied_payload("Uygulama Açma")

    if os.name != "nt":
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Uygulama Açma",
            "message": "Uygulama başlatma yalnızca Windows'ta desteklenir.",
        }

    norm = re.sub(r"[\s\-]+", "_", (app_name or "").translate(_TR_ASCII_MAP).lower().strip())
    if norm in _BUILTIN_SYSTEM_TOOLS:
        return open_system_tool(norm, permission_granted=permission_granted)
    if resolve_windows_settings_uri(app_name) is not None:
        return open_windows_settings(app_name, permission_granted=permission_granted)

    match = find_installed_application(app_name)
    if match is None:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Uygulama Bulunamadı",
            "message": f"'{app_name}' adlı kurulu bir uygulama Başlat Menüsü veya Microsoft Store uygulamaları arasında bulunamadı.",
        }

    try:
        if match["kind"] == "lnk":
            os.startfile(match["target"])
            return {
                "card_type": "action_result",
                "success": True,
                "action_title": f"{match['name']} Açıldı",
                "path": match["target"],
                "message": f"'{match['name']}' uygulaması başlatıldı.",
            }
        # UWP / StartApp
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{match['target']}"])
        return {
            "card_type": "action_result",
            "success": True,
            "action_title": f"{match['name']} Açıldı",
            "message": f"'{match['name']}' uygulaması başlatıldı.",
        }
    except Exception as exc:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Uygulama Açma",
            "message": f"'{match['name']}' başlatılamadı: {exc}",
        }


def validate_web_url(raw_url: str) -> str | None:
    """Yalnızca güvenli http/https web adreslerini doğrular."""
    text = (raw_url or "").strip()
    if not text or any(ch in text for ch in ("\r", "\n", "\x00")):
        return None
    if "://" not in text and "." in text and " " not in text:
        text = "https://" + text
    parsed = urllib.parse.urlparse(text)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None
    return text


def open_website(
    url: str,
    permission_granted: bool = False,
) -> dict[str, Any]:
    """Varsayılan tarayıcıda güvenli bir web sitesini (https://...) veya arama sayfasını açar."""
    if not permission_granted:
        return _permission_denied_payload("Web Sitesi Açma")

    safe_url = validate_web_url(url)
    if safe_url is None:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Web Sitesi Açma",
            "message": f"Geçerli bir http/https web adresi verilmedi: '{url}'.",
        }

    try:
        webbrowser.open(safe_url, new=2)
        return {
            "card_type": "action_result",
            "success": True,
            "action_title": "Web Sayfası Açıldı",
            "message": f"Varsayılan tarayıcıda açıldı: {safe_url}",
        }
    except Exception as exc:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Web Sitesi Açma",
            "message": f"Web sayfası açılamadı: {exc}",
        }


# ---------------------------------------------------------------------------
# Tüm Bilgisayarda Akıllı Dosya/Klasör Arama ve Çoklu Taşıma
# ---------------------------------------------------------------------------
_SEARCH_SKIP_DIRS_GLOBAL = {
    "windows",
    "program files",
    "program files (x86)",
    "programdata",
    "system volume information",
    "$recycle.bin",
    "$windows.~bt",
    "recovery",
    "perflogs",
    "msocache",
    "appdata",
    "node_modules",
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".pnpm-store",
    ".cache",
    "site-packages",
    "windowsapps",
}

_SEARCH_SKIP_DIRS_SCOPED = {
    "system volume information",
    "$recycle.bin",
    "node_modules",
    ".git",
    ".venv",
    "__pycache__",
}


def _norm_search_text(text: str) -> str:
    s = (text or "").translate(_TR_ASCII_MAP).lower().strip()
    s = re.sub(r"[\s_\-\.]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _format_file_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} TB"


def _score_search_entry(
    entry_name: str,
    raw_query_norm: str,
    query_tokens: list[str],
    ext_filter: str,
) -> float:
    """Dosya/klasör adını aranan sorguya göre Türkçe ve kısmi eşleşmeyle puanlar (0..100)."""
    name_low = entry_name.translate(_TR_ASCII_MAP).lower()
    stem = Path(entry_name).stem.translate(_TR_ASCII_MAP).lower()
    ext = Path(entry_name).suffix.lower()

    if ext_filter and ext != ext_filter:
        return 0.0

    name_clean = _norm_search_text(entry_name)
    stem_clean = _norm_search_text(stem)

    if name_low == raw_query_norm or stem == raw_query_norm or stem_clean == raw_query_norm:
        return 100.0
    if name_clean == raw_query_norm:
        return 98.0
    if stem_clean.startswith(raw_query_norm) or name_clean.startswith(raw_query_norm):
        return 90.0
    if raw_query_norm in name_low or raw_query_norm in name_clean:
        return 82.0
    if len(query_tokens) > 1 and all(tok in name_clean for tok in query_tokens):
        return 76.0
    if len(raw_query_norm) >= 4:
        ratio = difflib.SequenceMatcher(None, raw_query_norm, stem_clean).ratio()
        if ratio >= 0.78:
            return round(60.0 + ratio * 14.0, 1)
    return 0.0


def _bfs_scan_roots(
    roots: list[Path],
    raw_query_norm: str,
    query_tokens: list[str],
    ext_filter: str,
    item_type: str,
    skip_dirs: set[str],
    max_depth: int,
    deadline: float,
    max_matches: int,
    seen_paths: set[str],
    priority_bonus: float = 0.0,
) -> list[dict[str, Any]]:
    """Breadth-First Search (genişlik öncelikli) ile üst dizinleri anında tarar."""
    matches: list[dict[str, Any]] = []
    queue: deque[tuple[Path, int]] = deque()
    for root in roots:
        if root.exists() and root.is_dir():
            queue.append((root, 0))

    visited_dirs: set[str] = set()

    while queue and time.monotonic() < deadline:
        current, depth = queue.popleft()
        key = str(current).lower()
        if key in visited_dirs:
            continue
        visited_dirs.add(key)

        try:
            with os.scandir(current) as it:
                entries = list(it)
        except OSError:
            continue

        for entry in entries:
            if time.monotonic() >= deadline:
                break
            name = entry.name
            name_lower = name.lower()
            if name_lower == "desktop.ini":
                continue

            try:
                if entry.is_symlink():
                    continue
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError:
                continue

            # Eşleşme kontrolü
            type_ok = (
                item_type == "any"
                or (item_type == "folder" and is_dir)
                or (item_type == "file" and not is_dir)
            )
            if type_ok:
                score = _score_search_entry(name, raw_query_norm, query_tokens, ext_filter)
                if score > 0.0:
                    full_str = entry.path
                    norm_key = full_str.lower()
                    if norm_key not in seen_paths:
                        seen_paths.add(norm_key)
                        size_str = ""
                        if not is_dir:
                            try:
                                size_str = _format_file_size(entry.stat(follow_symlinks=False).st_size)
                            except OSError:
                                size_str = ""
                        matches.append(
                            {
                                "name": name,
                                "path": full_str,
                                "parent": str(Path(full_str).parent),
                                "type": "Klasör" if is_dir else "Dosya",
                                "size_human": size_str,
                                "score": score + priority_bonus - min(5.0, depth * 0.6),
                            }
                        )
                        if len(matches) >= max_matches * 3 and score >= 95.0:
                            # Çok yüksek kaliteli eşleşmeler fazlasıyla bulunduysa erken dön
                            return matches

            # Alt klasörleri BFS kuyruğuna ekle
            if is_dir and depth < max_depth:
                if name_lower in skip_dirs:
                    continue
                if name.startswith(".") and name_lower not in (".env",):
                    continue
                queue.append((Path(entry.path), depth + 1))

    return matches


def find_files(
    query: str,
    scope: str = "all",
    item_type: str = "any",
    max_results: int = 12,
    open_first_in_explorer: bool = False,
    permission_granted: bool = False,
) -> dict[str, Any]:
    """Masaüstü, Belgeler, İndirilenler veya C:/D: dahil tüm bilgisayarda dosya/klasör arar.

    Not: Arama salt-okunurdur. open_first_in_explorer=True ve permission_granted=True ise
    bulunan en iyi eşleşmeyi Windows Dosya Gezgini'nde seçili halde otomatik açar.
    """
    raw_q = (query or "").strip().strip('"').strip("'")
    if not raw_q:
        return {
            "card_type": "search_results",
            "query": "",
            "found": False,
            "count": 0,
            "results": [],
            "message": "Aramak istediğiniz dosya veya klasör adını belirtin.",
        }

    # Uzantı filtresi var mı? Örn: "rapor.pdf" veya "*.pdf"
    ext_filter = ""
    search_core = raw_q
    if raw_q.startswith("*.") and len(raw_q) > 2:
        ext_filter = raw_q[1:].lower()
        search_core = ""
    elif "." in raw_q and not raw_q.endswith("."):
        possible_ext = Path(raw_q).suffix.lower()
        if re.fullmatch(r"\.[a-z0-9]{1,6}", possible_ext):
            ext_filter = possible_ext
            search_core = Path(raw_q).stem

    raw_query_norm = _norm_search_text(search_core) if search_core else ext_filter
    query_tokens = [t for t in raw_query_norm.split() if t]
    safe_type = (item_type or "any").strip().lower()
    if safe_type not in ("any", "file", "folder"):
        safe_type = "any"
    safe_limit = max(1, min(25, int(max_results or 12)))

    scope_raw = (scope or "all").strip()
    scope_norm = scope_raw.translate(_TR_ASCII_MAP).lower()
    is_global = scope_norm in ("", "all", "tum bilgisayar", "bilgisayar", "her yer", "hepsi", "pc")

    seen_paths: set[str] = set()
    all_matches: list[dict[str, Any]] = []
    start_ts = time.monotonic()

    if is_global:
        # Aşama 1: Kullanıcı sıcak noktaları (Masaüstü, İndirilenler, Belgeler, Resimler, Videolar, Müzik)
        priority_roots: list[Path] = []
        for folder_key in ("desktop", "downloads", "documents", "pictures", "videos", "music"):
            p = _get_windows_known_folder(folder_key)
            if p.exists() and p not in priority_roots:
                priority_roots.append(p)
        home_dir = Path.home()
        if home_dir.exists() and home_dir not in priority_roots:
            priority_roots.append(home_dir)

        stage1 = _bfs_scan_roots(
            roots=priority_roots,
            raw_query_norm=raw_query_norm,
            query_tokens=query_tokens,
            ext_filter=ext_filter,
            item_type=safe_type,
            skip_dirs=_SEARCH_SKIP_DIRS_GLOBAL,
            max_depth=4,
            deadline=start_ts + 1.0,
            max_matches=safe_limit,
            seen_paths=seen_paths,
            priority_bonus=8.0,
        )
        all_matches.extend(stage1)

        # Aşama 2: Tüm yerel sürücüler (D:, E:, C: — veri sürücüleri önce)
        sys_drive = os.environ.get("SystemDrive", "C:").upper()
        data_drives: list[Path] = []
        sys_drives: list[Path] = []
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in (part.opts or "").lower() or not part.fstype:
                continue
            mp = Path(part.mountpoint)
            if not mp.exists():
                continue
            if part.mountpoint.upper().startswith(sys_drive):
                sys_drives.append(mp)
            else:
                data_drives.append(mp)

        drive_roots = data_drives + sys_drives
        stage2 = _bfs_scan_roots(
            roots=drive_roots,
            raw_query_norm=raw_query_norm,
            query_tokens=query_tokens,
            ext_filter=ext_filter,
            item_type=safe_type,
            skip_dirs=_SEARCH_SKIP_DIRS_GLOBAL,
            max_depth=5,
            deadline=start_ts + 4.2,
            max_matches=safe_limit,
            seen_paths=seen_paths,
            priority_bonus=0.0,
        )
        all_matches.extend(stage2)
        searched_label = "Tüm Bilgisayar (Masaüstü, Kullanıcı Klasörleri ve Tüm Diskler)"
    else:
        target_root = resolve_location(scope_raw)
        if not target_root.exists():
            return {
                "card_type": "search_results",
                "query": raw_q,
                "scope": str(target_root),
                "found": False,
                "count": 0,
                "results": [],
                "message": f"Belirtilen arama konumu bulunamadı: {target_root}",
            }
        # Eğer tam bir sürücü kökü (C:\ veya D:\) istendiyse sistem klasörlerini atla
        is_drive_root = target_root == Path(target_root.anchor)
        skip_set = _SEARCH_SKIP_DIRS_GLOBAL if is_drive_root else _SEARCH_SKIP_DIRS_SCOPED
        all_matches = _bfs_scan_roots(
            roots=[target_root],
            raw_query_norm=raw_query_norm,
            query_tokens=query_tokens,
            ext_filter=ext_filter,
            item_type=safe_type,
            skip_dirs=skip_set,
            max_depth=6,
            deadline=start_ts + 3.8,
            max_matches=safe_limit,
            seen_paths=seen_paths,
            priority_bonus=0.0,
        )
        searched_label = str(target_root)

    # En iyi eşleşmeye göre sırala
    all_matches.sort(key=lambda m: (-m["score"], len(m["path"])))
    top_results = all_matches[:safe_limit]

    opened_in_explorer = False
    opened_path = ""
    if open_first_in_explorer and top_results:
        if permission_granted and os.name == "nt":
            best_path = Path(top_results[0]["path"])
            try:
                if best_path.is_file():
                    subprocess.Popen(["explorer.exe", f"/select,{best_path}"])
                else:
                    subprocess.Popen(["explorer.exe", str(best_path)])
                opened_in_explorer = True
                opened_path = str(best_path)
            except Exception:
                pass

    elapsed_ms = int((time.monotonic() - start_ts) * 1000)
    return {
        "card_type": "search_results",
        "query": raw_q,
        "scope": searched_label,
        "found": len(top_results) > 0,
        "count": len(top_results),
        "elapsed_ms": elapsed_ms,
        "opened_in_explorer": opened_in_explorer,
        "opened_path": opened_path,
        "results": [
            {
                "name": r["name"],
                "path": r["path"],
                "parent": r["parent"],
                "type": r["type"],
                "size_human": r["size_human"],
            }
            for r in top_results
        ],
        "message": (
            f"'{raw_q}' için {len(top_results)} sonuç bulundu ({elapsed_ms} ms)."
            if top_results
            else f"'{raw_q}' için {searched_label} konumunda eşleşen dosya veya klasör bulunamadı."
        ),
    }


def _find_single_source_item(item_spec: str, base_dir: Path) -> tuple[Path | None, list[str]]:
    """Taşınacak tek bir öğeyi tam yol, tam ad veya uzantısız/Türkçe-duyarsız eşleşme ile bulur."""
    raw = (item_spec or "").strip().strip('"').strip("'")
    if not raw:
        return None, []

    # 1) Doğrudan tam yol verildiyse
    candidate = Path(raw).expanduser()
    if candidate.is_absolute() and candidate.exists():
        return candidate.resolve(), []

    # 2) Kaynak klasör altında birebir ad eşleşmesi
    direct = base_dir / raw
    if direct.exists():
        return direct.resolve(), []

    # 3) Kaynak klasör içinde büyük/küçük harf, Türkçe karakter ve uzantısız stem eşleşmesi
    norm_target = _norm_search_text(raw)
    exact_matches: list[Path] = []
    partial_matches: list[Path] = []

    if base_dir.exists() and base_dir.is_dir():
        try:
            with os.scandir(base_dir) as it:
                for entry in it:
                    if entry.name.lower() == "desktop.ini":
                        continue
                    e_name_norm = _norm_search_text(entry.name)
                    e_stem_norm = _norm_search_text(Path(entry.name).stem)
                    if e_name_norm == norm_target or e_stem_norm == norm_target:
                        exact_matches.append(Path(entry.path).resolve())
                    elif norm_target and (norm_target in e_name_norm or norm_target in e_stem_norm):
                        partial_matches.append(Path(entry.path).resolve())
        except OSError:
            pass

    if len(exact_matches) == 1:
        return exact_matches[0], []
    if len(exact_matches) > 1:
        return None, [str(p) for p in exact_matches[:5]]
    if len(partial_matches) == 1:
        return partial_matches[0], []
    if len(partial_matches) > 1:
        return None, [str(p) for p in partial_matches[:5]]

    return None, []


def move_items(
    item_names: list[str],
    destination: str,
    source_location: str = "masaüstü",
    create_destination_if_missing: bool = True,
    permission_granted: bool = False,
) -> dict[str, Any]:
    """Bir veya birden fazla dosya/klasörü (ör. ['a', 'b', 'c']) güvenli şekilde hedef klasöre taşır.

    - Masaüstü, Belgeler, İndirilenler veya C:/D: arası taşımayı destekler.
    - Uzantı belirtilmese bile (ör. 'a' -> 'a.pdf') tekil eşleşmeleri otomatik bulur.
    - Windows sistem klasörlerine dokunmaz ve hedefte aynı isimde dosya varsa üzerine yazmaz.
    """
    if not permission_granted:
        return _permission_denied_payload("Dosya / Klasör Taşıma")

    if isinstance(item_names, str):
        names_list = [s.strip() for s in re.split(r"[,;\n]+", item_names) if s.strip()]
    else:
        names_list = [str(s).strip() for s in (item_names or []) if str(s).strip()]

    if not names_list:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Dosya / Klasör Taşıma",
            "message": "Taşınacak en az bir dosya veya klasör adı belirtmelisiniz.",
        }

    try:
        src_base = resolve_location(source_location)

        # Hedef klasörü akıllı çözümle
        dest_raw = (destination or "").strip().strip('"').strip("'")
        dest_candidate = resolve_location(dest_raw)
        if not dest_candidate.exists() and not Path(dest_raw).is_absolute():
            # Eğer kaynak Masaüstü değilse (ör. D:\), hedefin kaynak klasör altında olup olmadığını kontrol et
            alt_dest = (src_base / dest_raw).resolve()
            if alt_dest.exists() and alt_dest.is_dir():
                dest_candidate = alt_dest
            elif src_base != get_desktop_path() and not any(
                dest_raw.translate(_TR_ASCII_MAP).lower().startswith(a) for a in _LOCATION_ALIASES
            ):
                dest_candidate = alt_dest

        dest_dir = dest_candidate.resolve()
        if _is_protected_system_path(dest_dir):
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Dosya / Klasör Taşıma",
                "path": str(dest_dir),
                "message": "Güvenlik kuralı gereği Windows sistem klasörlerine taşıma yapılamaz.",
            }

        if dest_dir.exists() and not dest_dir.is_dir():
            return {
                "card_type": "action_result",
                "success": False,
                "action_title": "Dosya / Klasör Taşıma",
                "path": str(dest_dir),
                "message": f"Hedef bir klasör değil, dosya: {dest_dir}",
            }

        if not dest_dir.exists():
            if not create_destination_if_missing:
                return {
                    "card_type": "action_result",
                    "success": False,
                    "action_title": "Dosya / Klasör Taşıma",
                    "path": str(dest_dir),
                    "message": f"Hedef klasör bulunamadı: {dest_dir}",
                }
            drive_root = Path(dest_dir.anchor)
            if not drive_root.exists():
                return {
                    "card_type": "action_result",
                    "success": False,
                    "action_title": "Dosya / Klasör Taşıma",
                    "path": str(dest_dir),
                    "message": f"{dest_dir.anchor} sürücüsü bulunamadı.",
                }
            dest_dir.mkdir(parents=True, exist_ok=True)

        moved: list[dict[str, str]] = []
        failed: list[dict[str, Any]] = []

        for raw_item in names_list:
            src_path, ambiguous = _find_single_source_item(raw_item, src_base)
            if src_path is None:
                if ambiguous:
                    failed.append(
                        {
                            "item": raw_item,
                            "reason": "Birden fazla eşleşme bulundu, hangisinin taşınacağı belirsiz.",
                            "candidates": ambiguous,
                        }
                    )
                else:
                    failed.append(
                        {
                            "item": raw_item,
                            "reason": f"'{src_base}' içinde bulunamadı.",
                        }
                    )
                continue

            if _is_protected_system_path(src_path):
                failed.append(
                    {
                        "item": raw_item,
                        "reason": "Windows sistem dosyası/klasörü taşınamaz.",
                    }
                )
                continue

            dest_target = (dest_dir / src_path.name).resolve()
            if src_path == dest_dir or (src_path.is_dir() and src_path in dest_dir.parents):
                failed.append(
                    {
                        "item": src_path.name,
                        "reason": "Bir klasör kendi içine taşınamaz.",
                    }
                )
                continue

            if src_path == dest_target:
                failed.append(
                    {
                        "item": src_path.name,
                        "reason": "Öğe zaten hedef klasörde.",
                    }
                )
                continue

            if dest_target.exists():
                failed.append(
                    {
                        "item": src_path.name,
                        "reason": f"Hedefte aynı isimde bir öğe zaten var ({dest_target}). Üzerine yazılmadı.",
                    }
                )
                continue

            try:
                shutil.move(str(src_path), str(dest_target))
                moved.append(
                    {
                        "name": src_path.name,
                        "from": str(src_path),
                        "to": str(dest_target),
                    }
                )
            except Exception as move_exc:
                failed.append({"item": src_path.name, "reason": str(move_exc)})

        moved_names = [m["name"] for m in moved]
        if moved and not failed:
            title = f"{len(moved)} Öğe Taşındı" if len(moved) > 1 else f"'{moved[0]['name']}' Taşındı"
            msg = f"Taşınanlar: {', '.join(moved_names)} → {dest_dir}"
            success = True
        elif moved and failed:
            title = f"{len(moved)} Öğe Taşındı, {len(failed)} Öğe Atlandı"
            fail_summary = "; ".join(f"{f['item']}: {f['reason']}" for f in failed)
            msg = f"Taşınanlar: {', '.join(moved_names)} → {dest_dir}. Atlananlar: {fail_summary}"
            success = True
        else:
            title = "Taşıma Yapılamadı"
            fail_summary = "; ".join(f"{f['item']}: {f['reason']}" for f in failed)
            msg = f"Hiçbir öğe taşınamadı. Detay: {fail_summary}"
            success = False

        return {
            "card_type": "action_result",
            "success": success,
            "action_title": title,
            "path": str(dest_dir),
            "moved_count": len(moved),
            "moved": moved,
            "failed": failed,
            "message": msg,
        }
    except Exception as exc:
        return {
            "card_type": "action_result",
            "success": False,
            "action_title": "Dosya / Klasör Taşıma",
            "message": f"Taşıma sırasında hata oluştu: {exc}",
        }
