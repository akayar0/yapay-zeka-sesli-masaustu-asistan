"""Uygulama yapılandırması, izin durumu ve .env / config.json yönetimi."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


def _resolve_dirs() -> tuple[Path, Path]:
    """Kaynak (salt-okunur) ve kullanıcı veri (yazılabilir) dizinlerini belirler.

    PyInstaller ile tek dosya (.exe) paketlendiğinde:
    - Kaynaklar (ikonlar vb.) geçici `_MEIPASS` klasöründen okunur.
    - Kalıcı ayarlar (.env, config.json, chat_history.json) varsayılan olarak
      `%LOCALAPPDATA%\\SesliAIAsistan` içinde saklanır (masaüstünü kirletmez).
      Eğer .exe yanında zaten `.env` veya `config.json` varsa taşınabilir mod kullanılır.
    """
    if getattr(sys, "frozen", False):
        resource_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        exe_dir = Path(sys.executable).resolve().parent
        if (exe_dir / ".env").exists() or (exe_dir / "config.json").exists():
            data_dir = exe_dir
        else:
            local_app = os.environ.get("LOCALAPPDATA")
            data_dir = (Path(local_app) / "SesliAIAsistan") if local_app else (Path.home() / ".sesli_ai_asistan")
        data_dir.mkdir(parents=True, exist_ok=True)
        return resource_dir, data_dir

    project_root = Path(__file__).resolve().parent.parent
    return project_root, project_root


RESOURCE_DIR, BASE_DIR = _resolve_dirs()
ASSETS_DIR = RESOURCE_DIR / "assets"
APP_ICON_PNG = ASSETS_DIR / "app_icon.png"
APP_ICON_ICO = ASSETS_DIR / "app_icon.ico"
CONFIG_FILE = BASE_DIR / "config.json"
ENV_FILE = BASE_DIR / ".env"
TTS_CACHE_DIR = BASE_DIR / ".tts_cache"

APP_VERSION = "1.0.0"
DEFAULT_MODEL = "gemini-3.5-flash-lite"

DEPRECATED_MODELS = {
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-2.0-flash",
}

AVAILABLE_MODELS: list[tuple[str, str]] = [
    ("gemini-3.5-flash-lite", "Gemini 3.5 Flash Lite (Önerilen — Hızlı & Görsel Analiz)"),
    ("gemini-3.5-flash", "Gemini 3.5 Flash (Dengeli & Detaylı Analiz)"),
    ("gemini-3.6-flash", "Gemini 3.6 Flash (Gelişmiş)"),
    ("gemini-3.8-flash", "Gemini 3.8 Flash (En Yeni Flash)"),
    ("gemini-3.1-flash-lite", "Gemini 3.1 Flash Lite (Hafif)"),
]

AVAILABLE_VOICES: list[tuple[str, str]] = [
    ("tr-TR-EmelNeural", "Emel (Kadın — Doğal Türkçe)"),
    ("tr-TR-AhmetNeural", "Ahmet (Erkek — Doğal Türkçe)"),
]

TTS_PROVIDERS: list[tuple[str, str]] = [
    ("edge_tts", "Microsoft Edge TTS (Ücretsiz — Emel / Ahmet)"),
    ("elevenlabs", "ElevenLabs (Ultra Doğal Yapay Zeka Sesi)"),
]

ELEVENLABS_MODELS: list[tuple[str, str]] = [
    ("eleven_multilingual_v2", "Multilingual v2 (En Doğal Türkçe)"),
    ("eleven_flash_v2_5", "Flash v2.5 (En Hızlı & %50 Daha Az Kredi)"),
    ("eleven_turbo_v2_5", "Turbo v2.5 (Dengeli & Hızlı)"),
]

DEFAULT_ELEVENLABS_VOICES: list[tuple[str, str]] = [
    ("EXAVITQu4vr4xnSDxMaL", "Sarah (Kadın — Sıcak & Doğal)"),
    ("21m00Tcm4TlvDq8ikWAM", "Rachel (Kadın — Sakin & Net)"),
    ("9BWtsMINqrJLrRacOk9x", "Aria (Kadın — İfadeli)"),
    ("pNInz6obpgDQGcFmaJgB", "Adam (Erkek — Derin & Net)"),
    ("JBFqnCBsd6RMkjVDRZzb", "George (Erkek — Doğal Anlatıcı)"),
    ("CwhRBWXzGAHq8TQ4Fs17", "Roger (Erkek — Samimi)"),
]

SPEECH_RATES: list[tuple[str, str]] = [
    ("-15%", "Yavaş (%85)"),
    ("+0%", "Normal (%100)"),
    ("+12%", "Hızlı (%112)"),
    ("+22%", "Çok Hızlı (%122)"),
]

THEME_MODES: list[tuple[str, str]] = [
    ("dark", "Koyu Tema (Soft Dark)"),
    ("light", "Aydınlık Tema (Soft Light)"),
]


@dataclass
class AppConfig:
    """Kalıcı kullanıcı tercihleri (API anahtarı .env dosyasında tutulur)."""

    model: str = DEFAULT_MODEL
    theme: str = "dark"  # "dark" | "light"
    tts_provider: str = "edge_tts"  # "edge_tts" | "elevenlabs"
    tts_voice: str = "tr-TR-EmelNeural"
    tts_rate: str = "+0%"
    tts_enabled: bool = True
    tts_volume: float = 0.90
    elevenlabs_voice_id: str = "EXAVITQu4vr4xnSDxMaL"
    elevenlabs_voice_name: str = "Sarah"
    elevenlabs_model: str = "eleven_multilingual_v2"
    elevenlabs_stability: float = 0.50
    mic_device_index: Optional[int] = None
    monitor_index: int = 1
    hide_window_on_capture: bool = True
    show_permission_page_on_startup: bool = False
    auto_stop_silence_sec: float = 1.8
    # Kalıcı kullanıcı izin tercihleri (sol menüden veya Ayarlar'dan değiştirilebilir)
    mic_permission_granted: bool = False
    screen_permission_granted: bool = False
    action_permission_granted: bool = False

    def __post_init__(self) -> None:
        TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    @classmethod
    def load(cls) -> "AppConfig":
        """config.json ve .env dosyalarından yapılandırmayı yükler."""
        load_dotenv(dotenv_path=ENV_FILE, override=False)
        config = cls()
        if CONFIG_FILE.exists():
            try:
                raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                persisted_fields = {
                    "model",
                    "theme",
                    "tts_provider",
                    "tts_voice",
                    "tts_rate",
                    "tts_enabled",
                    "tts_volume",
                    "elevenlabs_voice_id",
                    "elevenlabs_voice_name",
                    "elevenlabs_model",
                    "elevenlabs_stability",
                    "mic_device_index",
                    "monitor_index",
                    "hide_window_on_capture",
                    "show_permission_page_on_startup",
                    "auto_stop_silence_sec",
                    "mic_permission_granted",
                    "screen_permission_granted",
                    "action_permission_granted",
                }
                for key in persisted_fields:
                    if key in raw:
                        setattr(config, key, raw[key])
                if config.model in DEPRECATED_MODELS or not config.model:
                    config.model = DEFAULT_MODEL
                    config.save()
            except (json.JSONDecodeError, OSError):
                pass
        return config

    def save(self) -> None:
        """Kalıcı ayarları ve izin tercihlerini config.json dosyasına yazar."""
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        CONFIG_FILE.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _read_env_key(env_name: str, placeholder: str = "") -> str:
        load_dotenv(dotenv_path=ENV_FILE, override=False)
        key = os.environ.get(env_name, "").strip()
        if placeholder and key == placeholder:
            return ""
        return key

    @staticmethod
    def _write_env_key(env_name: str, value: str) -> None:
        clean_val = (value or "").strip()
        os.environ[env_name] = clean_val

        lines: list[str] = []
        if ENV_FILE.exists():
            try:
                lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
            except OSError:
                lines = []

        prefix = f"{env_name}="
        updated = False
        new_lines: list[str] = []
        for line in lines:
            if line.strip().startswith(prefix):
                new_lines.append(f"{prefix}{clean_val}")
                updated = True
            else:
                new_lines.append(line)

        if not updated:
            new_lines.append(f"{prefix}{clean_val}")

        ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
        ENV_FILE.write_text("\n".join(new_lines).strip() + "\n", encoding="utf-8")

    @classmethod
    def get_api_key(cls) -> str:
        """GEMINI_API_KEY değerini ortam değişkeni veya .env dosyasından okur."""
        return cls._read_env_key("GEMINI_API_KEY", "buraya_gemini_api_anahtarinizi_yazin")

    @classmethod
    def save_api_key(cls, api_key: str) -> None:
        """GEMINI_API_KEY değerini .env dosyasına güvenli biçimde kaydeder."""
        cls._write_env_key("GEMINI_API_KEY", api_key)

    @classmethod
    def get_elevenlabs_api_key(cls) -> str:
        """ELEVENLABS_API_KEY değerini ortam değişkeni veya .env dosyasından okur."""
        return cls._read_env_key("ELEVENLABS_API_KEY", "buraya_elevenlabs_api_anahtarinizi_yazin")

    @classmethod
    def save_elevenlabs_api_key(cls, api_key: str) -> None:
        """ELEVENLABS_API_KEY değerini .env dosyasına güvenli biçimde kaydeder."""
        cls._write_env_key("ELEVENLABS_API_KEY", api_key)
