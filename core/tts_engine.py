"""Doğal Türkçe sesli okuma modülü (Microsoft Edge TTS + ElevenLabs + Windows SAPI çevrimdışı yedeği)."""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import uuid
from pathlib import Path
from typing import Any

import edge_tts
import requests
from PySide6.QtCore import QThread, Signal

from core.config import TTS_CACHE_DIR

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ELEVENLABS_API_BASE = "https://api.elevenlabs.io/v1"


def clean_text_for_speech(text: str) -> str:
    """Markdown işaretlerini, kod bloklarını ve gereksiz sembolleri doğal konuşma metnine çevirir."""
    if not text:
        return ""

    cleaned = text
    cleaned = re.sub(r"```[\s\S]*?```", " ", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"^#{1,6}\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = cleaned.replace("**", "").replace("__", "").replace("`", "")
    cleaned = re.sub(r"(?<!\w)\*(?!\s)", "", cleaned)
    cleaned = re.sub(r"(?<!\s)\*(?!\w)", "", cleaned)
    cleaned = re.sub(r"^\s*[-•*]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(
        r"[^\w\s.,!?;:%+/()'\"\-çğıöşüÇĞİÖŞÜ]",
        " ",
        cleaned,
    )
    cleaned = re.sub(r"\n+", ". ", cleaned)
    cleaned = re.sub(r"\.\s*\.", ".", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    max_chars = 2200
    if len(cleaned) > max_chars:
        cut = cleaned[:max_chars]
        last_dot = max(cut.rfind("."), cut.rfind("!"), cut.rfind("?"))
        cleaned = cut[: last_dot + 1] if last_dot > 400 else cut + "..."

    return cleaned


def cleanup_tts_cache(keep_latest: int = 3) -> None:
    """Önbellekte biriken eski geçici ses dosyalarını temizler."""
    if not TTS_CACHE_DIR.exists():
        return
    try:
        files = sorted(
            [p for p in TTS_CACHE_DIR.iterdir() if p.is_file() and p.suffix in (".mp3", ".wav")],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old_file in files[keep_latest:]:
            try:
                old_file.unlink(missing_ok=True)
            except OSError:
                pass
    except OSError:
        pass


def _extract_elevenlabs_error(resp: requests.Response) -> str:
    """ElevenLabs HTTP hata yanıtından okunabilir Türkçe/net hata mesajı çıkarır."""
    try:
        payload = resp.json()
        detail = payload.get("detail")
        if isinstance(detail, dict):
            status = str(detail.get("status") or "")
            msg = str(detail.get("message") or "")
            if "quota" in status.lower() or "quota" in msg.lower():
                return "ElevenLabs karakter kotanız dolmuş görünüyor."
            if "invalid_api_key" in status.lower() or resp.status_code == 401:
                return "ElevenLabs API anahtarı geçersiz."
            return msg or status or f"HTTP {resp.status_code}"
        if isinstance(detail, str) and detail:
            return detail
    except Exception:
        pass
    if resp.status_code == 401:
        return "ElevenLabs API anahtarı geçersiz (401)."
    if resp.status_code == 403:
        return "ElevenLabs API anahtarının bu işlem için yetkisi eksik (403)."
    if resp.status_code == 429:
        return "ElevenLabs istek sınırı aşıldı (429)."
    return f"ElevenLabs HTTP {resp.status_code}"


def fetch_elevenlabs_voices(api_key: str) -> tuple[bool, list[dict[str, str]], str]:
    """Kullanıcının ElevenLabs hesabındaki tüm sesleri (hazır + klonlanmış + kitaplık) listeler."""
    key = (api_key or "").strip()
    if not key:
        return False, [], "Önce ElevenLabs API anahtarınızı girin."

    try:
        resp = requests.get(
            f"{ELEVENLABS_API_BASE}/voices",
            headers={"xi-api-key": key, "Accept": "application/json"},
            timeout=12,
        )
        if resp.status_code != 200:
            return False, [], _extract_elevenlabs_error(resp)

        data = resp.json()
        raw_voices = data.get("voices") or []
        voices: list[dict[str, str]] = []
        for item in raw_voices:
            vid = str(item.get("voice_id") or "").strip()
            name = str(item.get("name") or "").strip()
            category = str(item.get("category") or "").strip()
            labels = item.get("labels") or {}
            accent = str(labels.get("accent") or labels.get("language") or "").strip()
            if not vid or not name:
                continue
            tag_parts = [p for p in (category, accent) if p]
            label = f"{name} ({', '.join(tag_parts)})" if tag_parts else name
            voices.append(
                {
                    "voice_id": vid,
                    "name": name,
                    "category": category,
                    "label": label,
                }
            )

        # Kişisel/klonlanmış sesleri üstte, hazır sesleri altta sırala
        voices.sort(key=lambda v: (v["category"] == "premade", v["name"].lower()))
        return True, voices, f"ElevenLabs hesabınızdan {len(voices)} ses yüklendi."
    except requests.RequestException as exc:
        return False, [], f"ElevenLabs bağlantı hatası: {exc}"
    except Exception as exc:
        return False, [], f"Ses listesi alınamadı: {exc}"


def synthesize_elevenlabs_mp3(
    text: str,
    api_key: str,
    voice_id: str,
    model_id: str = "eleven_multilingual_v2",
    stability: float = 0.50,
    output_path: Path | None = None,
) -> bytes:
    """ElevenLabs REST API üzerinden Türkçe/çok dilli doğal MP3 sesi üretir."""
    key = (api_key or "").strip()
    vid = (voice_id or "").strip()
    if not key:
        raise ValueError("ElevenLabs API anahtarı girilmemiş.")
    if not re.fullmatch(r"[A-Za-z0-9_\-]{6,64}", vid):
        raise ValueError("Geçerli bir ElevenLabs Voice ID seçin veya girin.")

    url = f"{ELEVENLABS_API_BASE}/text-to-speech/{vid}"
    payload: dict[str, Any] = {
        "text": text,
        "model_id": model_id or "eleven_multilingual_v2",
        "voice_settings": {
            "stability": max(0.0, min(1.0, float(stability))),
            "similarity_boost": 0.75,
            "style": 0.15,
            "use_speaker_boost": True,
        },
    }
    resp = requests.post(
        url,
        params={"output_format": "mp3_44100_128"},
        headers={
            "xi-api-key": key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        json=payload,
        timeout=30,
    )
    if resp.status_code != 200:
        raise RuntimeError(_extract_elevenlabs_error(resp))

    audio_bytes = resp.content
    if not audio_bytes or len(audio_bytes) < 256:
        raise RuntimeError("ElevenLabs boş ses verisi döndürdü.")

    if output_path is not None:
        output_path.write_bytes(audio_bytes)
    return audio_bytes


class TTSSynthesizerThread(QThread):
    """Arka planda metni seçili motorla (ElevenLabs veya Edge TTS) doğal Türkçe ses dosyasına dönüştürür."""

    audio_ready = Signal(str)
    error_occurred = Signal(str)
    fallback_notice = Signal(str)

    def __init__(
        self,
        text: str,
        voice: str = "tr-TR-EmelNeural",
        rate: str = "+0%",
        provider: str = "edge_tts",
        elevenlabs_api_key: str = "",
        elevenlabs_voice_id: str = "",
        elevenlabs_model: str = "eleven_multilingual_v2",
        elevenlabs_stability: float = 0.50,
        allow_fallback: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.text = text
        self.voice = voice
        self.rate = rate
        self.provider = (provider or "edge_tts").strip().lower()
        self.elevenlabs_api_key = (elevenlabs_api_key or "").strip()
        self.elevenlabs_voice_id = (elevenlabs_voice_id or "").strip()
        self.elevenlabs_model = elevenlabs_model or "eleven_multilingual_v2"
        self.elevenlabs_stability = elevenlabs_stability
        self.allow_fallback = allow_fallback

    def run(self) -> None:
        speech_text = clean_text_for_speech(self.text)
        if not speech_text:
            return

        TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cleanup_tts_cache(keep_latest=4)

        # 1) ElevenLabs seçiliyse öncelikle ElevenLabs ile üret
        if self.provider == "elevenlabs":
            el_mp3 = TTS_CACHE_DIR / f"tts_el_{uuid.uuid4().hex[:10]}.mp3"
            try:
                synthesize_elevenlabs_mp3(
                    text=speech_text,
                    api_key=self.elevenlabs_api_key,
                    voice_id=self.elevenlabs_voice_id,
                    model_id=self.elevenlabs_model,
                    stability=self.elevenlabs_stability,
                    output_path=el_mp3,
                )
                self.audio_ready.emit(str(el_mp3))
                return
            except Exception as el_exc:
                if not self.allow_fallback:
                    self.error_occurred.emit(str(el_exc))
                    return
                self.fallback_notice.emit(
                    f"ElevenLabs yanıt veremedi ({el_exc}) — geçici olarak Edge TTS kullanılıyor"
                )

        # 2) Microsoft Edge TTS (varsayılan veya ElevenLabs yedeği)
        mp3_path = TTS_CACHE_DIR / f"tts_{uuid.uuid4().hex[:10]}.mp3"
        try:
            self._synthesize_edge(speech_text, mp3_path)
            if mp3_path.exists() and mp3_path.stat().st_size > 0:
                self.audio_ready.emit(str(mp3_path))
                return
        except Exception as edge_exc:
            edge_error = str(edge_exc)
        else:
            edge_error = "Ses dosyası boş üretildi."

        if not self.allow_fallback:
            self.error_occurred.emit(f"Edge TTS hatası: {edge_error}")
            return

        # 3) Çevrimdışı durumda Windows yerleşik SAPI yedeği
        wav_path = TTS_CACHE_DIR / f"tts_{uuid.uuid4().hex[:10]}.wav"
        if self._synthesize_windows_sapi(speech_text, wav_path):
            self.audio_ready.emit(str(wav_path))
            return

        self.error_occurred.emit(
            f"Sesli okuma oluşturulamadı (edge-tts: {edge_error}). Cevabı ekrandan okuyabilirsiniz."
        )

    def _synthesize_edge(self, text: str, output_path: Path) -> None:
        async def _save() -> None:
            communicate = edge_tts.Communicate(text=text, voice=self.voice, rate=self.rate)
            await communicate.save(str(output_path))

        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            loop.run_until_complete(_save())
        finally:
            loop.close()

    @staticmethod
    def _synthesize_windows_sapi(text: str, output_path: Path) -> bool:
        """İnternet yoksa Windows'un yerleşik SpeechSynthesizer motoruyla WAV üretir."""
        if os.name != "nt":
            return False
        safe_text = text.replace("'", "''")
        safe_path = str(output_path).replace("'", "''")
        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$tr = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'tr-*' } | Select-Object -First 1; "
            "if ($tr) { $s.SelectVoice($tr.VoiceInfo.Name) }; "
            f"$s.SetOutputToWaveFile('{safe_path}'); "
            f"$s.Speak('{safe_text}'); "
            "$s.Dispose();"
        )
        try:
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
                timeout=15,
                creationflags=CREATE_NO_WINDOW,
            )
            return res.returncode == 0 and output_path.exists() and output_path.stat().st_size > 100
        except Exception:
            return False
