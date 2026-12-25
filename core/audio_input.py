"""Mikrofon erişimi, canlı ses seviyesi ölçümü ve Türkçe konuşma tanıma (STT) modülü."""

from __future__ import annotations

import io
import math
import queue
import time
import wave
from typing import Callable, Optional

import numpy as np
import sounddevice as sd
import speech_recognition as sr
from PySide6.QtCore import QThread, Signal

SAMPLE_RATE = 16000
CHANNELS = 1
SAMPLE_WIDTH = 2  # int16 -> 2 byte
BLOCK_SIZE = 1024  # ~64 ms


def list_microphones() -> list[dict]:
    """Kullanılabilir giriş (mikrofon) aygıtlarını temiz ve tekilleştirilmiş biçimde listeler."""
    try:
        devices = sd.query_devices()
        default_in = sd.default.device[0] if isinstance(sd.default.device, (tuple, list)) else None
        try:
            default_hostapi = sd.default.hostapi
        except Exception:
            default_hostapi = None
    except Exception:
        return []

    def _collect(filter_hostapi: Optional[int]) -> list[dict]:
        found: list[dict] = []
        seen_names: set[str] = set()
        for idx, dev in enumerate(devices):
            if dev.get("max_input_channels", 0) <= 0:
                continue
            if filter_hostapi is not None and dev.get("hostapi") != filter_hostapi:
                continue
            name = str(dev.get("name", f"Mikrofon {idx}")).strip()
            key = name.lower()
            if key in seen_names:
                continue
            seen_names.add(key)
            found.append(
                {
                    "index": idx,
                    "name": name,
                    "is_default": idx == default_in,
                }
            )
        return found

    mics = _collect(default_hostapi)
    if not mics:
        mics = _collect(None)
    return mics


def test_microphone(device_index: Optional[int] = None) -> tuple[bool, str]:
    """Seçili mikrofonun açılabildiğini ve Windows erişim izninin bulunduğunu doğrular."""
    try:
        dev_info = sd.query_devices(device_index, kind="input")
        dev_name = str(dev_info.get("name", "Varsayılan Mikrofon"))
        with sd.InputStream(
            device=device_index,
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="int16",
            blocksize=BLOCK_SIZE,
        ) as stream:
            stream.read(BLOCK_SIZE)
        return True, f"Mikrofon hazır: {dev_name}"
    except Exception as exc:
        msg = str(exc)
        return (
            False,
            f"Mikrofona erişilemedi ({msg}). Windows Ayarlar > Gizlilik ve Güvenlik > Mikrofon iznini kontrol edin.",
        )


def _pcm_to_wav_bytes(pcm_bytes: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class VoiceRecorderThread(QThread):
    """Arka planda mikrofonu dinler, sessizlikte otomatik durur ve Türkçe metne çevirir."""

    level_changed = Signal(float)
    state_changed = Signal(str)
    transcription_ready = Signal(str)
    error_occurred = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        device_index: Optional[int] = None,
        auto_stop_silence_sec: float = 1.8,
        max_duration_sec: float = 30.0,
        fallback_transcriber: Optional[Callable[[bytes], str]] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.device_index = device_index
        self.auto_stop_silence_sec = max(0.8, float(auto_stop_silence_sec))
        self.max_duration_sec = max(5.0, float(max_duration_sec))
        self.fallback_transcriber = fallback_transcriber
        self._stop_requested = False
        self._cancel_requested = False

    def request_stop(self) -> None:
        """Kaydı bitirip mevcut konuşmayı hemen metne çevirmeye geçer."""
        self._stop_requested = True

    def request_cancel(self) -> None:
        """Kaydı metne çevirmeden iptal eder."""
        self._cancel_requested = True
        self._stop_requested = True

    def run(self) -> None:
        audio_queue: queue.Queue[np.ndarray] = queue.Queue()

        def _callback(indata, frames, time_info, status):
            audio_queue.put(indata.copy())

        frames_list: list[np.ndarray] = []
        ambient_samples: list[float] = []
        speech_started = False
        silence_elapsed = 0.0
        start_time = time.monotonic()
        block_duration = BLOCK_SIZE / float(SAMPLE_RATE)
        threshold = 280.0

        self.state_changed.emit("calibrating")

        try:
            with sd.InputStream(
                device=self.device_index,
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype="int16",
                blocksize=BLOCK_SIZE,
                callback=_callback,
            ):
                while not self._stop_requested:
                    try:
                        chunk = audio_queue.get(timeout=0.15)
                    except queue.Empty:
                        if time.monotonic() - start_time >= self.max_duration_sec:
                            break
                        continue

                    frames_list.append(chunk)
                    float_chunk = chunk.astype(np.float32)
                    rms = float(np.sqrt(np.mean(float_chunk * float_chunk)))

                    # Arayüz ses dalgası için 0.0..1.0 arası yumuşak normalize seviye
                    norm_level = min(1.0, math.log1p(rms / 120.0) / 3.4) if rms > 10 else 0.0
                    self.level_changed.emit(norm_level)

                    elapsed = time.monotonic() - start_time

                    # İlk ~0.35 sn ortam gürültüsü kalibrasyonu
                    if len(ambient_samples) < 5:
                        ambient_samples.append(rms)
                        if len(ambient_samples) == 5:
                            avg_ambient = sum(ambient_samples) / len(ambient_samples)
                            threshold = max(240.0, min(1800.0, avg_ambient * 2.1 + 120.0))
                            self.state_changed.emit("listening")
                        continue

                    if rms >= threshold:
                        if not speech_started:
                            speech_started = True
                            self.state_changed.emit("speech_detected")
                        silence_elapsed = 0.0
                    else:
                        if speech_started:
                            silence_elapsed += block_duration
                            if silence_elapsed >= self.auto_stop_silence_sec:
                                break
                        elif elapsed >= 8.5:
                            # Hiç konuşma başlamadıysa makul sürede dur
                            break

                    if elapsed >= self.max_duration_sec:
                        break
        except Exception as exc:
            self.level_changed.emit(0.0)
            self.error_occurred.emit(
                f"Mikrofon kaydı başlatılamadı: {exc}. Mikrofon ayarlarınızı kontrol edin."
            )
            return

        self.level_changed.emit(0.0)

        if self._cancel_requested:
            self.cancelled.emit()
            return

        if not frames_list or (not speech_started and not self._stop_requested):
            self.error_occurred.emit("Konuşma algılanmadı. Mikrofona biraz daha yakın konuşup tekrar deneyin.")
            return

        pcm_array = np.concatenate(frames_list, axis=0)
        pcm_bytes = pcm_array.tobytes()

        # Çok kısa kayıt koruması (< 0.35 sn)
        if len(pcm_bytes) < int(SAMPLE_RATE * SAMPLE_WIDTH * 0.35):
            self.error_occurred.emit("Kayıt çok kısaydı. Sorunuzu söyleyip tekrar deneyin.")
            return

        self.state_changed.emit("transcribing")
        text = self._transcribe(pcm_bytes)
        if text:
            self.transcription_ready.emit(text)
        else:
            self.error_occurred.emit(
                "Konuşmanız metne çevrilemedi. İnternet bağlantınızı kontrol edip tekrar deneyin."
            )

    def _transcribe(self, pcm_bytes: bytes) -> str:
        recognizer = sr.Recognizer()
        audio_data = sr.AudioData(pcm_bytes, SAMPLE_RATE, SAMPLE_WIDTH)

        try:
            recognized = recognizer.recognize_google(audio_data, language="tr-TR")
            if recognized and recognized.strip():
                return recognized.strip()
        except sr.UnknownValueError:
            # Gürültülü kayıtlarda Gemini ses çözümleme yedeğini dene
            pass
        except sr.RequestError:
            # Google Speech erişilemezse Gemini yedeğini dene
            pass
        except Exception:
            pass

        if self.fallback_transcriber is not None:
            try:
                wav_bytes = _pcm_to_wav_bytes(pcm_bytes)
                fallback_text = self.fallback_transcriber(wav_bytes)
                if fallback_text and fallback_text.strip():
                    return fallback_text.strip()
            except Exception:
                pass

        return ""
