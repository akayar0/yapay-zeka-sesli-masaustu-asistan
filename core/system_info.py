"""Salt-okunur Windows sistem, pil/şarj, disk ve süreç analiz modülü.

Bu modül bilgisayarınızda hiçbir dosya silmez veya sistem ayarı değiştirmez;
yalnızca doğru yönlendirme verebilmek için güncel sistem verilerini okur.
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import psutil

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

SKIP_FOLDER_NAMES = {
    "system volume information",
    "$recycle.bin",
    "$windows.~bt",
    "recovery",
    "config.msi",
    "msocache",
}

BATTERY_CHEMISTRY_MAP = {
    1: "Diğer",
    2: "Bilinmiyor",
    3: "Kurşun-Asit",
    4: "Nikel-Kadmiyum",
    5: "Nikel-Metal Hidrit",
    6: "Lityum-İyon (Li-Ion)",
    7: "Çinko-Hava",
    8: "Lityum-Polimer (Li-Po)",
}

BATTERY_STATUS_MAP = {
    1: "Deşarj oluyor (Pilde çalışıyor)",
    2: "Prize takılı",
    3: "Tam dolu",
    4: "Düşük pil",
    5: "Kritik pil",
    6: "Şarj oluyor",
    7: "Şarj oluyor ve yüksek",
    8: "Şarj oluyor ve düşük",
    9: "Şarj oluyor ve kritik",
    11: "Kısmen şarjlı",
}


def _bytes_to_gb(num_bytes: int | float) -> float:
    return round(float(num_bytes) / (1024**3), 2)


def _bytes_to_mb(num_bytes: int | float) -> float:
    return round(float(num_bytes) / (1024**2), 1)


def _format_size(num_bytes: int | float) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            return f"{size:.2f} {unit}" if unit in ("GB", "TB") else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.2f} TB"


def _format_duration_tr(seconds: int | float | None, power_plugged: bool = False) -> str:
    if seconds is None:
        return "Prize takılı" if power_plugged else "Hesaplanıyor / Bilinmiyor"
    if seconds == psutil.POWER_TIME_UNLIMITED:
        return "Prize takılı (sınırsız)"
    if seconds == psutil.POWER_TIME_UNKNOWN or seconds < 0:
        return "Prize takılı" if power_plugged else "Hesaplanıyor / Bilinmiyor"
    total_min = int(seconds // 60)
    hours, minutes = divmod(total_min, 60)
    if hours > 0:
        return f"Yaklaşık {hours} saat {minutes} dakika"
    return f"Yaklaşık {minutes} dakika"


def _run_readonly_powershell_json(script: str, timeout: float = 5.0) -> Any:
    """Windows WMI/CIM salt-okunur sorgusunu pencere açmadan çalıştırır."""
    if os.name != "nt":
        return None
    try:
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
            encoding="utf-8",
            errors="replace",
        )
        stdout = (completed.stdout or "").strip()
        if completed.returncode != 0 or not stdout:
            return None
        return json.loads(stdout)
    except Exception:
        return None


def _read_powercfg_battery_xml() -> dict[str, Any]:
    """Yönetici izni olmadan Windows powercfg /batteryreport /xml çıktısından pil kapasite verilerini okur."""
    if os.name != "nt":
        return {}
    try:
        with tempfile.TemporaryDirectory(prefix="batrep_") as tmpdir:
            xml_path = Path(tmpdir) / "battery_report.xml"
            completed = subprocess.run(
                ["powercfg", "/batteryreport", "/xml", "/output", str(xml_path)],
                capture_output=True,
                text=True,
                timeout=6.0,
                creationflags=CREATE_NO_WINDOW,
            )
            if completed.returncode != 0 or not xml_path.exists():
                return {}

            tree = ET.parse(xml_path)
            root = tree.getroot()

            def _find_text(elem: ET.Element, local_tag: str) -> str:
                for child in elem.iter():
                    if child.tag.split("}")[-1] == local_tag and child.text:
                        return child.text.strip()
                return ""

            battery_elem = None
            for elem in root.iter():
                if elem.tag.split("}")[-1] == "Battery":
                    battery_elem = elem
                    break
            if battery_elem is None:
                return {}

            parsed: dict[str, Any] = {}
            name = _find_text(battery_elem, "Id") or _find_text(battery_elem, "Manufacturer")
            if name:
                parsed["battery_name"] = name
            chem = _find_text(battery_elem, "Chemistry")
            if chem:
                parsed["chemistry"] = chem
            design = _find_text(battery_elem, "DesignCapacity")
            full = _find_text(battery_elem, "FullChargeCapacity")
            cycles = _find_text(battery_elem, "CycleCount")
            if design.isdigit() and int(design) > 0:
                parsed["design_capacity_mwh"] = int(design)
            if full.isdigit() and int(full) > 0:
                parsed["full_charged_capacity_mwh"] = int(full)
            if cycles.isdigit() and int(cycles) > 0:
                parsed["cycle_count"] = int(cycles)
            return parsed
    except Exception:
        return {}


def _apply_battery_health(result: dict[str, Any]) -> None:
    design_cap = result.get("design_capacity_mwh")
    full_cap = result.get("full_charged_capacity_mwh")
    if design_cap and full_cap and int(design_cap) > 0 and int(full_cap) > 0:
        health = round(min(100.0, (float(full_cap) / float(design_cap)) * 100.0), 1)
        wear = round(max(0.0, 100.0 - health), 1)
        result["battery_health_percent"] = health
        result["battery_wear_percent"] = wear
        if health >= 85:
            result["health_comment"] = "Çok iyi durumda"
        elif health >= 70:
            result["health_comment"] = "İyi / normal aşınma düzeyinde"
        elif health >= 55:
            result["health_comment"] = "Orta düzey aşınma — pil süresi kısalmış olabilir"
        else:
            result["health_comment"] = "Belirgin pil aşınması — değişim düşünülebilir"


def get_battery_details() -> dict[str, Any]:
    """Detaylı pil, şarj durumu, tasarım/tam şarj kapasitesi ve pil sağlığı bilgilerini döndürür."""
    bat = psutil.sensors_battery()
    result: dict[str, Any] = {
        "card_type": "battery",
        "has_battery": bat is not None,
        "timestamp": datetime.now().strftime("%H:%M:%S"),
    }

    if bat is None:
        result["summary"] = (
            "Bu bilgisayarda dahili pil algılanmadı (masaüstü bilgisayar veya pil sürücüsü raporlamıyor olabilir)."
        )
        return result

    percent = round(float(bat.percent), 1)
    plugged = bool(bat.power_plugged)
    result.update(
        {
            "percent": percent,
            "power_plugged": plugged,
            "charging_state": "Prize takılı" if plugged else "Pilde çalışıyor",
            "estimated_time_remaining": _format_duration_tr(bat.secsleft, power_plugged=plugged),
        }
    )

    # WMI/CIM üzerinden pil sağlığı, tasarım kapasitesi, tam şarj kapasitesi ve döngü sayısı
    ps_script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$b = Get-CimInstance -ClassName Win32_Battery | Select-Object -First 1
$static = Get-CimInstance -Namespace root\WMI -ClassName BatteryStaticData | Select-Object -First 1
$full = Get-CimInstance -Namespace root\WMI -ClassName BatteryFullChargedCapacity | Select-Object -First 1
$cycle = Get-CimInstance -Namespace root\WMI -ClassName BatteryCycleCount | Select-Object -First 1
$status = Get-CimInstance -Namespace root\WMI -ClassName BatteryStatus | Select-Object -First 1

$obj = [PSCustomObject]@{
    name = if ($b) { $b.Name } else { $null }
    status_code = if ($b) { $b.BatteryStatus } else { $null }
    chemistry_code = if ($b) { $b.Chemistry } else { $null }
    design_voltage_mv = if ($b) { $b.DesignVoltage } else { $null }
    design_capacity_mwh = if ($static) { $static.DesignedCapacity } elseif ($b) { $b.DesignCapacity } else { $null }
    full_charged_capacity_mwh = if ($full) { $full.FullChargedCapacity } else { $null }
    cycle_count = if ($cycle) { $cycle.CycleCount } else { $null }
    current_voltage_mv = if ($status) { $status.Voltage } else { $null }
    charge_rate_mw = if ($status) { $status.ChargeRate } else { $null }
    discharge_rate_mw = if ($status) { $status.DischargeRate } else { $null }
    remaining_capacity_mwh = if ($status) { $status.RemainingCapacity } else { $null }
    power_online = if ($status) { $status.PowerOnline } else { $null }
    charging_flag = if ($status) { $status.Charging } else { $null }
    discharging_flag = if ($status) { $status.Discharging } else { $null }
}
$obj | ConvertTo-Json -Compress
"""
    wmi_data = _run_readonly_powershell_json(ps_script, timeout=5.0)
    if isinstance(wmi_data, dict):
        design_cap = wmi_data.get("design_capacity_mwh")
        full_cap = wmi_data.get("full_charged_capacity_mwh")
        cycle_count = wmi_data.get("cycle_count")
        status_code = wmi_data.get("status_code")
        chem_code = wmi_data.get("chemistry_code")

        if wmi_data.get("name"):
            result["battery_name"] = str(wmi_data["name"]).strip()
        if status_code in BATTERY_STATUS_MAP:
            result["detailed_status"] = BATTERY_STATUS_MAP[status_code]
        if chem_code in BATTERY_CHEMISTRY_MAP:
            result["chemistry"] = BATTERY_CHEMISTRY_MAP[chem_code]
        if wmi_data.get("current_voltage_mv"):
            result["voltage_v"] = round(float(wmi_data["current_voltage_mv"]) / 1000.0, 2)
        elif wmi_data.get("design_voltage_mv"):
            result["voltage_v"] = round(float(wmi_data["design_voltage_mv"]) / 1000.0, 2)

        if design_cap and int(design_cap) > 0:
            result["design_capacity_mwh"] = int(design_cap)
        if full_cap and int(full_cap) > 0:
            result["full_charged_capacity_mwh"] = int(full_cap)
        if wmi_data.get("remaining_capacity_mwh") and int(wmi_data["remaining_capacity_mwh"]) > 0:
            result["remaining_capacity_mwh"] = int(wmi_data["remaining_capacity_mwh"])

        if cycle_count is not None and int(cycle_count) > 0:
            result["cycle_count"] = int(cycle_count)

        charge_rate = wmi_data.get("charge_rate_mw")
        discharge_rate = wmi_data.get("discharge_rate_mw")
        if charge_rate and int(charge_rate) > 0:
            result["charge_rate_w"] = round(float(charge_rate) / 1000.0, 1)
        if discharge_rate and int(discharge_rate) > 0:
            result["discharge_rate_w"] = round(float(discharge_rate) / 1000.0, 1)

    # WMI root\WMI yönetici izni istediğinde powercfg XML raporu ile kapasite ve sağlığı oku
    if "design_capacity_mwh" not in result or "full_charged_capacity_mwh" not in result:
        xml_data = _read_powercfg_battery_xml()
        for k, v in xml_data.items():
            result.setdefault(k, v)

    _apply_battery_health(result)

    result["windows_report_command"] = "powercfg /batteryreport"
    return result


def list_all_drives() -> dict[str, Any]:
    """Bilgisayardaki tüm yerel disk bölümlerini ve doluluk durumlarını listeler."""
    drives: list[dict[str, Any]] = []
    seen_mounts: set[str] = set()

    for part in psutil.disk_partitions(all=False):
        mount = part.mountpoint
        if mount in seen_mounts:
            continue
        if "cdrom" in (part.opts or "").lower() or not part.fstype:
            continue
        seen_mounts.add(mount)
        try:
            usage = psutil.disk_usage(mount)
        except OSError:
            continue

        pct = round(float(usage.percent), 1)
        if pct >= 90:
            level = "Kritik"
        elif pct >= 75:
            level = "Dolmaya Yakın"
        else:
            level = "Normal"

        letter = mount.rstrip("\\")
        drives.append(
            {
                "drive": letter,
                "mountpoint": mount,
                "fstype": part.fstype,
                "total_gb": _bytes_to_gb(usage.total),
                "used_gb": _bytes_to_gb(usage.used),
                "free_gb": _bytes_to_gb(usage.free),
                "percent_used": pct,
                "status": level,
            }
        )

    return {
        "card_type": "drives",
        "drive_count": len(drives),
        "drives": drives,
    }


def _safe_dir_size(path: Path, deadline: float, max_entries: int = 8000) -> tuple[int, bool]:
    """Belirli süre ve öğe limiti içinde klasör boyutunu güvenli şekilde hesaplar."""
    total = 0
    count = 0
    truncated = False
    stack = [path]

    while stack:
        if time.monotonic() > deadline or count >= max_entries:
            truncated = True
            break
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    count += 1
                    if count >= max_entries or time.monotonic() > deadline:
                        truncated = True
                        break
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                        elif entry.is_dir(follow_symlinks=False):
                            if entry.name.lower() in SKIP_FOLDER_NAMES:
                                continue
                            stack.append(Path(entry.path))
                    except OSError:
                        continue
        except OSError:
            continue

    return total, truncated


def analyze_drive(drive_letter: str = "C") -> dict[str, Any]:
    """Belirtilen diskin (ör. D veya C) doluluk durumunu ve en çok yer kaplayan klasörlerini analiz eder."""
    cleaned = (drive_letter or "C").strip().upper().replace("\\", "").replace("/", "")
    if not cleaned:
        cleaned = "C"
    if not cleaned.endswith(":"):
        cleaned = f"{cleaned[0]}:"
    root_path = Path(f"{cleaned}\\")

    all_drives_info = list_all_drives()
    available_letters = [d["drive"] for d in all_drives_info["drives"]]

    if not root_path.exists():
        return {
            "card_type": "drive_analysis",
            "found": False,
            "requested_drive": cleaned,
            "available_drives": available_letters,
            "message": f"{cleaned} sürücüsü bu bilgisayarda bulunamadı. Mevcut sürücüler: {', '.join(available_letters) or 'Yok'}.",
        }

    try:
        usage = psutil.disk_usage(str(root_path))
    except OSError as exc:
        return {
            "card_type": "drive_analysis",
            "found": False,
            "requested_drive": cleaned,
            "error": str(exc),
        }

    # Kök dizindeki en büyük klasör ve dosyaları zaman sınırlı (maks. ~2.5 sn) tara
    scan_deadline = time.monotonic() + 2.5
    items: list[dict[str, Any]] = []
    skipped_system: list[str] = []

    try:
        with os.scandir(root_path) as it:
            root_entries = list(it)
    except OSError:
        root_entries = []

    # Önce kök dosyaları, sonra klasörleri (sistem klasörleri hariç) incele
    per_dir_budget = max(0.25, 2.2 / max(1, len(root_entries)))
    for entry in root_entries:
        name_lower = entry.name.lower()
        if name_lower in SKIP_FOLDER_NAMES:
            skipped_system.append(entry.name)
            continue
        try:
            if entry.is_symlink():
                continue
            if entry.is_file(follow_symlinks=False):
                size = entry.stat(follow_symlinks=False).st_size
                items.append(
                    {
                        "name": entry.name,
                        "path": entry.path,
                        "type": "Dosya",
                        "size_bytes": size,
                        "size_human": _format_size(size),
                        "approx": False,
                    }
                )
            elif entry.is_dir(follow_symlinks=False):
                if time.monotonic() > scan_deadline:
                    break
                dir_deadline = min(scan_deadline, time.monotonic() + per_dir_budget)
                size, truncated = _safe_dir_size(Path(entry.path), dir_deadline, max_entries=6000)
                items.append(
                    {
                        "name": entry.name,
                        "path": entry.path,
                        "type": "Klasör",
                        "size_bytes": size,
                        "size_human": (_format_size(size) + ("+" if truncated else "")),
                        "approx": truncated,
                    }
                )
        except OSError:
            continue

    items.sort(key=lambda x: x["size_bytes"], reverse=True)
    top_items = items[:8]

    extra_cleanup: dict[str, Any] = {}
    system_drive = os.environ.get("SystemDrive", "C:").upper()
    if cleaned == system_drive:
        temp_dir = Path(os.environ.get("TEMP", ""))
        if temp_dir.exists():
            temp_size, temp_trunc = _safe_dir_size(temp_dir, time.monotonic() + 0.5, max_entries=4000)
            extra_cleanup["temp_folder_path"] = str(temp_dir)
            extra_cleanup["temp_folder_size"] = _format_size(temp_size) + ("+" if temp_trunc else "")
        downloads_dir = Path.home() / "Downloads"
        if downloads_dir.exists():
            dl_size, dl_trunc = _safe_dir_size(downloads_dir, time.monotonic() + 0.5, max_entries=4000)
            extra_cleanup["downloads_folder_path"] = str(downloads_dir)
            extra_cleanup["downloads_folder_size"] = _format_size(dl_size) + ("+" if dl_trunc else "")

    return {
        "card_type": "drive_analysis",
        "found": True,
        "drive": cleaned,
        "total_gb": _bytes_to_gb(usage.total),
        "used_gb": _bytes_to_gb(usage.used),
        "free_gb": _bytes_to_gb(usage.free),
        "percent_used": round(float(usage.percent), 1),
        "top_items": top_items,
        "skipped_protected_folders": skipped_system,
        "extra_cleanup_info": extra_cleanup,
        "safe_windows_tools": [
            f"cleanmgr /d {cleaned[0]} (Windows Disk Temizleme aracı)",
            "Ayarlar > Sistem > Depolama > Depolama Algılayıcısı ve Geçici Dosyalar",
        ],
    }


def get_system_overview() -> dict[str, Any]:
    """İşletim sistemi, CPU, RAM, çalışma süresi, pil ve disk genel özetini döndürür."""
    mem = psutil.virtual_memory()
    cpu_pct = psutil.cpu_percent(interval=0.2)
    boot_ts = psutil.boot_time()
    uptime_delta = timedelta(seconds=max(0, int(time.time() - boot_ts)))
    days = uptime_delta.days
    hours, rem = divmod(uptime_delta.seconds, 3600)
    minutes = rem // 60
    uptime_str = f"{days} gün {hours} saat {minutes} dk" if days else f"{hours} saat {minutes} dk"

    bat = psutil.sensors_battery()
    bat_summary = None
    if bat is not None:
        bat_summary = {
            "percent": round(float(bat.percent), 1),
            "power_plugged": bool(bat.power_plugged),
        }

    return {
        "card_type": "system_overview",
        "os": f"{platform.system()} {platform.release()} (Derleme: {platform.version()})",
        "machine": platform.machine(),
        "processor": platform.processor() or "Bilinmiyor",
        "cpu_cores_physical": psutil.cpu_count(logical=False) or 0,
        "cpu_cores_logical": psutil.cpu_count(logical=True) or 0,
        "cpu_percent": round(float(cpu_pct), 1),
        "ram_total_gb": _bytes_to_gb(mem.total),
        "ram_used_gb": _bytes_to_gb(mem.used),
        "ram_available_gb": _bytes_to_gb(mem.available),
        "ram_percent": round(float(mem.percent), 1),
        "uptime": uptime_str,
        "battery": bat_summary,
        "drives": list_all_drives()["drives"],
    }


def get_top_processes(limit: int = 8) -> dict[str, Any]:
    """Bellek (RAM) ve işlemci kullanımına göre en yoğun çalışan uygulamaları listeler."""
    safe_limit = max(3, min(15, int(limit or 8)))
    procs: list[dict[str, Any]] = []
    for proc in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent"]):
        try:
            info = proc.info
            mem_info = info.get("memory_info")
            mem_mb = _bytes_to_mb(mem_info.rss) if mem_info else 0.0
            procs.append(
                {
                    "pid": info.get("pid"),
                    "name": info.get("name") or "Bilinmeyen",
                    "ram_mb": mem_mb,
                    "cpu_percent": round(float(info.get("cpu_percent") or 0.0), 1),
                }
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    # Aynı isimli süreçleri (ör. Chrome sekmeleri) gruplamadan en çok RAM tüketenleri göster
    procs.sort(key=lambda p: p["ram_mb"], reverse=True)
    return {
        "card_type": "top_processes",
        "processes": procs[:safe_limit],
    }


def get_live_sidebar_snapshot() -> dict[str, Any]:
    """Kenar çubuğu canlı telemetri kartları için hızlı (alt-süreçsiz) özet veri döndürür."""
    mem = psutil.virtual_memory()
    bat = psutil.sensors_battery()
    drives = list_all_drives()["drives"]
    return {
        "cpu_percent": round(float(psutil.cpu_percent(interval=None)), 1),
        "ram_percent": round(float(mem.percent), 1),
        "ram_used_gb": _bytes_to_gb(mem.used),
        "ram_total_gb": _bytes_to_gb(mem.total),
        "battery": (
            {
                "percent": round(float(bat.percent), 1),
                "power_plugged": bool(bat.power_plugged),
            }
            if bat is not None
            else None
        ),
        "drives": drives,
    }
