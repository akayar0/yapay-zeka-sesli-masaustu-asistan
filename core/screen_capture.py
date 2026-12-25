"""İzin kontrollü ekran görüntüsü yakalama modülü (mss + Pillow)."""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import datetime

import mss
from PIL import Image


@dataclass
class CapturedScreen:
    """Yapay zeka analizi ve arayüz önizlemesi için yakalanan ekran verisi."""

    image_bytes: bytes
    thumbnail_bytes: bytes
    width: int
    height: int
    monitor_index: int
    captured_at: str


def _open_mss():
    factory = getattr(mss, "MSS", mss.mss)
    return factory()


def list_monitors() -> list[dict]:
    """Kullanılabilir monitörlerin listesini döndürür."""
    monitors: list[dict] = []
    with _open_mss() as sct:
        # sct.monitors[0] tüm ekranların birleşimi, 1..N tekil monitörlerdir.
        for idx, mon in enumerate(sct.monitors):
            if idx == 0 and len(sct.monitors) > 2:
                label = f"Tüm Ekranlar ({mon['width']}x{mon['height']})"
            elif idx == 0:
                continue
            else:
                label = f"Ekran {idx} ({mon['width']}x{mon['height']})"
            monitors.append(
                {
                    "index": idx,
                    "label": label,
                    "width": mon["width"],
                    "height": mon["height"],
                }
            )
    return monitors


def capture_screen(
    permission_granted: bool,
    monitor_index: int = 1,
    max_width: int = 1600,
    quality: int = 82,
) -> CapturedScreen:
    """Ekran izni açıkken ekran görüntüsünü JPEG olarak yakalar.

    Args:
        permission_granted: Kullanıcının ekran iznini açıkça verip vermediği.
        monitor_index: Yakalanacak monitör numarası (1 = ana ekran).
        max_width: Gemini'ye gönderilmeden önce yeniden boyutlandırılacak azami genişlik.
        quality: JPEG kalite düzeyi.
    """
    if not permission_granted:
        raise PermissionError("Ekran görüntüsü yakalamak için ekran izni verilmelidir.")

    with _open_mss() as sct:
        valid_index = monitor_index
        if valid_index < 0 or valid_index >= len(sct.monitors):
            valid_index = 1 if len(sct.monitors) > 1 else 0
        monitor = sct.monitors[valid_index]
        raw = sct.grab(monitor)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    orig_w, orig_h = img.size

    # Yapay zeka için optimize boyut
    ai_img = img
    if orig_w > max_width:
        ratio = max_width / float(orig_w)
        ai_img = img.resize((max_width, max(1, int(orig_h * ratio))), Image.Resampling.LANCZOS)

    img_buf = io.BytesIO()
    ai_img.save(img_buf, format="JPEG", quality=quality, optimize=True)

    # Arayüz önizlemesi için küçük resim
    thumb_w = 420
    thumb_img = ai_img.copy()
    thumb_img.thumbnail((thumb_w, 260), Image.Resampling.LANCZOS)
    thumb_buf = io.BytesIO()
    thumb_img.save(thumb_buf, format="JPEG", quality=78, optimize=True)

    return CapturedScreen(
        image_bytes=img_buf.getvalue(),
        thumbnail_bytes=thumb_buf.getvalue(),
        width=ai_img.width,
        height=ai_img.height,
        monitor_index=valid_index,
        captured_at=datetime.now().strftime("%H:%M:%S"),
    )
