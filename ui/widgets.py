"""Soft pastel-koyu animasyonlu PySide6 bileşenleri: SoftButton, AI Küresi, Aurora başlık ve sohbet kartları."""

from __future__ import annotations

import html
import math
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.styles import is_light_theme, render_markdown_html, theme_color


def animate_fade_in(widget: QWidget, duration_ms: int = 240) -> None:
    """Yeni eklenen sohbet balonları ve kartlar için akıcı görünme (fade-in) animasyonu uygular."""
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)

    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _cleanup() -> None:
        if widget.graphicsEffect() is effect:
            widget.setGraphicsEffect(None)

    anim.finished.connect(_cleanup)
    widget._fade_anim = anim
    anim.start()


class SoftButton(QPushButton):
    """Yumuşak hover ışık geçişi, inci parıltı süzülmesi (shimmer) ve tıklama dalgası (ripple) animasyonlu buton."""

    def __init__(
        self,
        text: str = "",
        parent=None,
        corner_radius: float = 12.0,
        shimmer_on_hover: bool = True,
    ) -> None:
        super().__init__(text, parent)
        self._corner_radius = float(corner_radius)
        self._shimmer_on_hover = shimmer_on_hover
        self._hover_val = 0.0
        self._shimmer_val = -0.35
        self._ripple_val = 0.0
        self._ripple_active = False
        self._ripple_center = QPointF(0.0, 0.0)
        self._pressed = False

        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(200)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_val)

        self._shimmer_anim = QVariantAnimation(self)
        self._shimmer_anim.setDuration(520)
        self._shimmer_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._shimmer_anim.valueChanged.connect(self._on_shimmer_val)

        self._ripple_anim = QVariantAnimation(self)
        self._ripple_anim.setDuration(400)
        self._ripple_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._ripple_anim.valueChanged.connect(self._on_ripple_val)
        self._ripple_anim.finished.connect(self._on_ripple_done)

    def _on_hover_val(self, val: Any) -> None:
        self._hover_val = float(val)
        self.update()

    def _on_shimmer_val(self, val: Any) -> None:
        self._shimmer_val = float(val)
        self.update()

    def _on_ripple_val(self, val: Any) -> None:
        self._ripple_val = float(val)
        self.update()

    def _on_ripple_done(self) -> None:
        self._ripple_active = False
        self._ripple_val = 0.0
        self.update()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        if not self.isEnabled():
            return
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_val)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()

        if self._shimmer_on_hover:
            self._shimmer_anim.stop()
            self._shimmer_anim.setStartValue(-0.35)
            self._shimmer_anim.setEndValue(1.35)
            self._shimmer_anim.start()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._pressed = False
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_val)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()

    def mousePressEvent(self, event) -> None:
        if self.isEnabled() and event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self._ripple_center = event.position()
            self._ripple_active = True
            self._ripple_anim.stop()
            self._ripple_anim.setStartValue(0.0)
            self._ripple_anim.setEndValue(1.0)
            self._ripple_anim.start()
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self.isEnabled():
            return
        if self._hover_val <= 0.005 and not self._ripple_active and not self._pressed:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(1.0, 1.0, max(0.0, self.width() - 2.0), max(0.0, self.height() - 2.0))
        r = min(self._corner_radius, rect.height() / 2.0)
        clip_path = QPainterPath()
        clip_path.addRoundedRect(rect, r, r)
        painter.setClipPath(clip_path)

        light = is_light_theme()

        # 1) Yumuşak üst cam parlama ve hafif pastel hover örtüsü
        if self._hover_val > 0.005:
            top_glow = QLinearGradient(0.0, 0.0, 0.0, rect.height())
            if light:
                top_glow.setColorAt(0.0, QColor(91, 124, 250, int(18 * self._hover_val)))
                top_glow.setColorAt(1.0, QColor(91, 124, 250, int(6 * self._hover_val)))
                border_col = QColor(91, 124, 250, int(95 * self._hover_val))
            else:
                top_glow.setColorAt(0.0, QColor(235, 242, 255, int(26 * self._hover_val)))
                top_glow.setColorAt(0.55, QColor(180, 198, 255, int(10 * self._hover_val)))
                top_glow.setColorAt(1.0, QColor(180, 198, 255, 0))
                border_col = QColor(196, 214, 255, int(92 * self._hover_val))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(top_glow)
            painter.drawRect(rect)

            border_pen = QPen(border_col, 1.2)
            painter.setPen(border_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect, r, r)

        # 2) İnce inci parıltısı süzülmesi (shimmer)
        if self._shimmer_on_hover and -0.30 < self._shimmer_val < 1.30:
            sx = rect.width() * self._shimmer_val
            band_w = max(36.0, rect.width() * 0.28)
            sheen = QLinearGradient(sx - band_w, 0.0, sx + band_w, rect.height())
            sheen_mid = QColor(91, 124, 250, 26) if light else QColor(240, 246, 255, 34)
            sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
            sheen.setColorAt(0.5, sheen_mid)
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(sheen)
            painter.drawRect(rect)

        # 3) Tıklama anında yumuşak basılma derinliği
        if self._pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(30, 41, 59, 24 if light else 34))
            painter.drawRect(rect)

        # 4) Tıklanan noktadan yayılan pastel dalga (ripple)
        if self._ripple_active and self._ripple_val > 0.0:
            max_rad = math.hypot(rect.width(), rect.height()) * 0.85
            cur_rad = max(8.0, max_rad * self._ripple_val)
            alpha = int((1.0 - self._ripple_val) * (58 if light else 72))
            rip_grad = QRadialGradient(self._ripple_center, cur_rad)
            if light:
                rip_grad.setColorAt(0.0, QColor(91, 124, 250, alpha))
                rip_grad.setColorAt(1.0, QColor(91, 124, 250, 0))
            else:
                rip_grad.setColorAt(0.0, QColor(214, 226, 255, alpha))
                rip_grad.setColorAt(0.7, QColor(175, 196, 255, int(alpha * 0.55)))
                rip_grad.setColorAt(1.0, QColor(175, 196, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(rip_grad)
            painter.drawEllipse(self._ripple_center, cur_rad, cur_rad)


class AuroraHeaderFrame(QFrame):
    """Üst çubukta yumuşak pastel aurora ışık şeridi çizen modern başlık çerçevesi."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("TopBar")
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._step)
        self._timer.start()

    def _step(self) -> None:
        self._phase = (self._phase + 0.013) % (2 * math.pi)
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        shift = 0.5 + 0.38 * math.sin(self._phase)

        # Üst kenarda yumuşak pastel aurora çizgisi
        line_grad = QLinearGradient(0.0, 0.0, w, 0.0)
        line_grad.setColorAt(0.0, QColor(136, 201, 249, 20))
        line_grad.setColorAt(max(0.05, min(0.95, shift - 0.18)), QColor(136, 201, 249, 135))
        line_grad.setColorAt(max(0.05, min(0.95, shift)), QColor(156, 163, 248, 165))
        line_grad.setColorAt(max(0.05, min(0.95, shift + 0.18)), QColor(196, 165, 247, 130))
        line_grad.setColorAt(1.0, QColor(196, 165, 247, 20))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(line_grad)
        painter.drawRect(QRectF(0.0, 0.0, w, 2.0))

        glow = QRadialGradient(w * shift, 0.0, max(160.0, w * 0.34))
        glow.setColorAt(0.0, QColor(156, 163, 248, 22))
        glow.setColorAt(1.0, QColor(156, 163, 248, 0))
        painter.setBrush(glow)
        painter.drawRect(QRectF(0.0, 0.0, w, h))


class AIOrbWidget(QWidget):
    """Duruma ve ses seviyesine duyarlı, yumuşak pastel parıltılı 60fps yapay zeka küresi."""

    def __init__(self, size: int = 112, parent=None) -> None:
        super().__init__(parent)
        self._orb_size = size
        self._mode = "idle"
        self._phase = 0.0
        self._target_level = 0.0
        self._smooth_level = 0.0

        self.setFixedSize(size, size)
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        if mode == "idle":
            self._target_level = 0.0
        self.update()

    def set_level(self, level: float) -> None:
        self._target_level = max(0.0, min(1.0, float(level)))

    def _tick(self) -> None:
        speed_map = {"idle": 0.048, "listening": 0.13, "thinking": 0.15, "speaking": 0.12}
        self._phase += speed_map.get(self._mode, 0.05)
        self._smooth_level += (self._target_level - self._smooth_level) * 0.28
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        cx, cy = w / 2.0, h / 2.0
        base_r = min(w, h) * 0.30

        # Yumuşak pastel renk paletleri
        palettes = {
            "idle": (QColor("#88C9F9"), QColor("#8D94F8"), QColor("#C4A5F7")),
            "listening": (QColor("#F7A8B6"), QColor("#E27B8E"), QColor("#F093A5")),
            "thinking": (QColor("#F4CF8E"), QColor("#9AA3F8"), QColor("#88C9F9")),
            "speaking": (QColor("#7EE0E8"), QColor("#83A4F8"), QColor("#C8A8F8")),
        }
        c1, c2, c3 = palettes.get(self._mode, palettes["idle"])

        breath = math.sin(self._phase) * 0.05
        audio_boost = self._smooth_level * 0.19 if self._mode == "listening" else (
            (0.05 + 0.055 * abs(math.sin(self._phase * 1.5))) if self._mode == "speaking" else 0.0
        )
        r = base_r * (1.0 + breath + audio_boost)

        # 1) Dış yumuşak atmosferik parıltı
        halo = QRadialGradient(cx, cy, min(w, h) * 0.49)
        halo_c = QColor(c2)
        halo_c.setAlpha(78 if self._mode != "idle" else 52)
        halo.setColorAt(0.0, halo_c)
        halo_mid = QColor(c3)
        halo_mid.setAlpha(32 if self._mode != "idle" else 18)
        halo.setColorAt(0.55, halo_mid)
        halo.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QRectF(0.0, 0.0, w, h))

        # 2) Dinleme veya konuşma sırasında genişleyen yumuşak nabız halkası
        if self._mode in ("listening", "speaking"):
            pulse_t = (self._phase * 0.24) % 1.0
            pulse_r = r + pulse_t * (min(w, h) * 0.20)
            ring_c = QColor(c1)
            ring_c.setAlpha(int((1.0 - pulse_t) * 125))
            pen = QPen(ring_c, max(1.3, w * 0.017))
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(cx - pulse_r, cy - pulse_r, pulse_r * 2, pulse_r * 2))

        # 3) Dönen iki yörünge ışık yayı
        arc_r1 = r * 1.24
        arc_rect1 = QRectF(cx - arc_r1, cy - arc_r1, arc_r1 * 2, arc_r1 * 2)
        pen1 = QPen(QColor(c1.red(), c1.green(), c1.blue(), 165), max(1.4, w * 0.020))
        pen1.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen1)
        start_deg1 = int((self._phase * 62.0) % 360) * 16
        painter.drawArc(arc_rect1, start_deg1, 115 * 16)

        arc_r2 = r * 1.38
        arc_rect2 = QRectF(cx - arc_r2, cy - arc_r2, arc_r2 * 2, arc_r2 * 2)
        pen2 = QPen(QColor(c3.red(), c3.green(), c3.blue(), 130), max(1.2, w * 0.016))
        pen2.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen2)
        start_deg2 = int((-self._phase * 48.0 + 140) % 360) * 16
        painter.drawArc(arc_rect2, start_deg2, 95 * 16)

        # 4) Ana parlayan pastel küre çekirdeği
        core_grad = QRadialGradient(cx - r * 0.28, cy - r * 0.30, r * 1.38)
        core_grad.setColorAt(0.0, QColor("#F8FBFF"))
        core_grad.setColorAt(0.30, c1)
        core_grad.setColorAt(0.74, c2)
        core_grad.setColorAt(1.0, c3)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(core_grad)
        painter.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))

        # 5) İnce cam yansıma vurgusu
        spec = QRadialGradient(cx - r * 0.32, cy - r * 0.34, r * 0.55)
        spec.setColorAt(0.0, QColor(255, 255, 255, 145))
        spec.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(spec)
        painter.drawEllipse(QRectF(cx - r * 0.72, cy - r * 0.72, r * 0.95, r * 0.75))


class AnimatedMicButton(SoftButton):
    """Yumuşak hover/ripple animasyonuna ek olarak kayıt sırasında canlı nabız halkası yayan mikrofon düğmesi."""

    def __init__(self, text: str = "🎤 Konuş", parent=None) -> None:
        super().__init__(text, parent=parent, corner_radius=22.0, shimmer_on_hover=True)
        self.setObjectName("MicButton")
        self.setProperty("recording", "false")
        self._recording = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._step)

    def set_recording_state(self, recording: bool) -> None:
        self._recording = recording
        self.setProperty("recording", "true" if recording else "false")
        self.setText("⏹ Bitir" if recording else "🎤 Konuş")
        if recording:
            self._phase = 0.0
            self._timer.start()
        else:
            self._timer.stop()
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def _step(self) -> None:
        self._phase = (self._phase + 0.08) % (2 * math.pi)
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self._recording:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        alpha = int(105 + 100 * (0.5 + 0.5 * math.sin(self._phase * 1.5)))
        pen = QPen(QColor(251, 196, 207, alpha), 2.2)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(2.0, 2.0, self.width() - 4.0, self.height() - 4.0), 20.0, 20.0)


class AnimatedMuteButton(SoftButton):
    """Emojisiz, vektör ikonlu, konuşurken canlı ses çubukları ve hover'da Durdur ikonuna dönüşen modern Sustur butonu."""

    def __init__(self, parent=None) -> None:
        super().__init__("", parent=parent, corner_radius=17.0, shimmer_on_hover=True)
        self.setObjectName("MutePillButton")
        self.setFixedSize(108, 34)
        self.setEnabled(False)
        self.setToolTip("Sesli yanıtı sustur")

        self._speaking = False
        self._active_val = 0.0  # 0.0 (bekleme) .. 1.0 (konuşuyor)
        self._phase = 0.0

        self._active_anim = QVariantAnimation(self)
        self._active_anim.setDuration(240)
        self._active_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._active_anim.valueChanged.connect(self._on_active_val)

        self._wave_timer = QTimer(self)
        self._wave_timer.setInterval(36)
        self._wave_timer.timeout.connect(self._on_wave_tick)

    def set_speaking_state(self, speaking: bool) -> None:
        if self._speaking == speaking and self.isEnabled() == speaking:
            return
        self._speaking = bool(speaking)
        self.setEnabled(self._speaking)

        self._active_anim.stop()
        self._active_anim.setStartValue(self._active_val)
        self._active_anim.setEndValue(1.0 if self._speaking else 0.0)
        self._active_anim.start()

        if self._speaking:
            self._wave_timer.start()
        else:
            self._wave_timer.stop()
        self.update()

    def _on_active_val(self, val: Any) -> None:
        self._active_val = float(val)
        self.update()

    def _on_wave_tick(self) -> None:
        self._phase = (self._phase + 0.16) % (2 * math.pi)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        rect = QRectF(1.5, 1.5, w - 3.0, h - 3.0)
        r = rect.height() / 2.0

        t = self._active_val  # 0 = sakin bekleme, 1 = konuşuyor (aktif)
        hov = self._hover_val if self.isEnabled() else 0.0
        pulse = 0.5 + 0.5 * math.sin(self._phase * 1.1) if self._speaking else 0.0
        light = is_light_theme()

        # 1) Soft cam kapsül arka planı (temaya uyumlu bekleme -> aktifte soft gül-mercan)
        bg = QLinearGradient(0.0, 0.0, w, h)
        base_r0, base_g0, base_b0 = (232, 238, 248) if light else (28, 35, 52)
        base_r1, base_g1, base_b1 = (224, 231, 244) if light else (24, 31, 46)

        r0 = int(base_r0 + (212 - base_r0) * t + 12 * hov * t)
        g0 = int(base_g0 + (98 - base_g0) * t + 8 * hov * t)
        b0 = int(base_b0 + (120 - base_b0) * t + 10 * hov * t)
        a0 = int((235 if light else 215) + 20 * t)

        r1 = int(base_r1 + (192 - base_r1) * t + 12 * hov * t)
        g1 = int(base_g1 + (88 - base_g1) * t + 8 * hov * t)
        b1 = int(base_b1 + (122 - base_b1) * t + 10 * hov * t)
        a1 = int((235 if light else 215) + 20 * t)

        bg.setColorAt(0.0, QColor(min(255, r0), min(255, g0), min(255, b0), min(255, a0)))
        bg.setColorAt(1.0, QColor(min(255, r1), min(255, g1), min(255, b1), min(255, a1)))

        clip_path = QPainterPath()
        clip_path.addRoundedRect(rect, r, r)
        painter.setClipPath(clip_path)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(rect, r, r)

        # Üst ince cam parlama
        top_sheen = QLinearGradient(0.0, rect.top(), 0.0, rect.top() + rect.height() * 0.55)
        top_sheen.setColorAt(0.0, QColor(255, 255, 255, int(18 + 26 * t + 18 * hov)))
        top_sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(top_sheen)
        painter.drawRect(rect)

        # Hover shimmer süzülmesi
        if self._shimmer_on_hover and self.isEnabled() and -0.30 < self._shimmer_val < 1.30:
            sx = rect.width() * self._shimmer_val
            band_w = max(28.0, rect.width() * 0.30)
            sheen = QLinearGradient(sx - band_w, 0.0, sx + band_w, rect.height())
            sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
            sheen.setColorAt(0.5, QColor(255, 240, 244, 42))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setBrush(sheen)
            painter.drawRect(rect)

        # Basılma derinliği ve tıklama dalgası (ripple)
        if self._pressed and self.isEnabled():
            painter.setBrush(QColor(12, 10, 18, 30))
            painter.drawRect(rect)
        if self._ripple_active and self._ripple_val > 0.0:
            max_rad = math.hypot(rect.width(), rect.height()) * 0.9
            cur_rad = max(8.0, max_rad * self._ripple_val)
            alpha = int((1.0 - self._ripple_val) * 85)
            rip = QRadialGradient(self._ripple_center, cur_rad)
            rip.setColorAt(0.0, QColor(255, 224, 232, alpha))
            rip.setColorAt(1.0, QColor(255, 224, 232, 0))
            painter.setBrush(rip)
            painter.drawEllipse(self._ripple_center, cur_rad, cur_rad)

        # 2) Çerçeve
        painter.setClipping(False)
        br_r = int((148 if not light else 148) + (248 - 148) * t)
        br_g = int((163 if not light else 163) + (185 - 163) * t)
        br_b = int((184 if not light else 184) + (200 - 184) * t)
        br_a = int((55 if light else 34) + (115 + 55 * pulse + 40 * hov) * t)
        border_pen = QPen(QColor(br_r, br_g, br_b, min(255, br_a)), 1.35 if t > 0.2 else 1.0)
        painter.setPen(border_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, r, r)

        # 3) Sol dairesel ikon yuvası
        well_d = 22.0
        well_x = 7.5
        well_y = (h - well_d) / 2.0
        well_rect = QRectF(well_x, well_y, well_d, well_d)
        well_bg = (
            QColor(100, 116, 139, int(28 * (1.0 - t)))
            if (light and t < 0.5)
            else QColor(255, 255, 255, int(16 + 34 * t + 20 * hov))
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(well_bg)
        painter.drawEllipse(well_rect)

        icx = well_rect.center().x()
        icy = well_rect.center().y()
        idle_rgb = (120, 134, 156) if light else (115, 130, 155)
        icon_color = QColor(
            int(idle_rgb[0] + (255 - idle_rgb[0]) * t),
            int(idle_rgb[1] + (248 - idle_rgb[1]) * t),
            int(idle_rgb[2] + (250 - idle_rgb[2]) * t),
            int(195 + 60 * t),
        )
        painter.setBrush(icon_color)

        if self._speaking and hov < 0.45:
            bar_w = 2.4
            gap = 2.2
            offsets = (-bar_w - gap, 0.0, bar_w + gap)
            phases = (0.0, 1.3, 2.5)
            for dx, ph in zip(offsets, phases):
                amp = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(self._phase * 1.6 + ph))
                bh = max(4.0, 11.0 * amp)
                painter.drawRoundedRect(
                    QRectF(icx + dx - bar_w / 2.0, icy - bh / 2.0, bar_w, bh),
                    1.2,
                    1.2,
                )
        else:
            sq = 8.4 + 0.8 * hov
            painter.drawRoundedRect(
                QRectF(icx - sq / 2.0, icy - sq / 2.0, sq, sq),
                2.2,
                2.2,
            )

        # 4) "Sustur" etiketi
        text_color = QColor(
            int(idle_rgb[0] + (255 - idle_rgb[0]) * t),
            int(idle_rgb[1] + (248 - idle_rgb[1]) * t),
            int(idle_rgb[2] + (250 - idle_rgb[2]) * t),
            int(210 + 45 * t),
        )
        font = self.font()
        font.setPointSizeF(9.6)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(text_color)
        text_rect = QRectF(well_x + well_d + 6.0, 0.0, w - (well_x + well_d + 14.0), h)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Sustur")


class ThemeIconButton(SoftButton):
    """Yalnızca vektör Güneş/Ay simgesi gösteren, yumuşak geçiş animasyonlu kompakt tema düğmesi."""

    def __init__(self, parent=None) -> None:
        super().__init__("", parent=parent, corner_radius=9.0, shimmer_on_hover=False)
        self.setObjectName("ThemeIconBtn")
        self.setFixedSize(28, 26)
        self._light_mode = is_light_theme()
        self._morph = 1.0 if self._light_mode else 0.0
        self._sync_tooltip()

        self._morph_anim = QVariantAnimation(self)
        self._morph_anim.setDuration(260)
        self._morph_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._morph_anim.valueChanged.connect(self._on_morph)

    def _sync_tooltip(self) -> None:
        self.setToolTip("Koyu temaya geç" if self._light_mode else "Aydınlık temaya geç")

    def _on_morph(self, val: Any) -> None:
        self._morph = float(val)
        self.update()

    def set_light_mode(self, light: bool, animate: bool = True) -> None:
        target = bool(light)
        self._light_mode = target
        self._sync_tooltip()
        end_val = 1.0 if target else 0.0
        if animate:
            self._morph_anim.stop()
            self._morph_anim.setStartValue(self._morph)
            self._morph_anim.setEndValue(end_val)
            self._morph_anim.start()
        else:
            self._morph = end_val
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        r = 9.0
        hov = self._hover_val
        t = self._morph  # 0.0 = koyu tema (Güneş ikonu), 1.0 = aydınlık tema (Ay ikonu)

        # Arka plan ve kenarlık (AI rozetine uyumlu soft squircle)
        if t < 0.5:
            bg = QColor(
                int(165 + 86 * hov),
                int(180 + 27 * hov),
                int(252 - 118 * hov),
                int(26 + 22 * hov),
            )
            border = QColor(
                int(165 + 87 * hov),
                int(180 + 31 * hov),
                int(252 - 102 * hov),
                int(68 + 80 * hov),
            )
        else:
            bg = QColor(99, 102, 241, int(22 + 24 * hov))
            border = QColor(99, 102, 241, int(68 + 75 * hov))

        painter.setPen(QPen(border, 1.0))
        painter.setBrush(bg)
        painter.drawRoundedRect(rect, r, r)

        # Tıklama dalgası (ripple)
        if self._ripple_active and self._ripple_val < 1.0:
            clip = QPainterPath()
            clip.addRoundedRect(rect, r, r)
            painter.save()
            painter.setClipPath(clip)
            rad = max(w, h) * 0.9 * self._ripple_val
            alpha = int(52 * (1.0 - self._ripple_val))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, alpha) if t < 0.5 else QColor(99, 102, 241, alpha))
            painter.drawEllipse(self._ripple_center, rad, rad)
            painter.restore()

        cx = w / 2.0
        cy = h / 2.0

        # 1) Güneş simgesi (Koyu temadayken görünür — aydınlığa geçiş)
        if t < 0.98:
            sun_alpha = max(0.0, 1.0 - t * 1.4)
            if sun_alpha > 0.01:
                painter.save()
                painter.translate(cx, cy)
                painter.rotate(hov * 24.0 + t * 90.0)
                sun_color = QColor(
                    253,
                    int(214 + 16 * hov),
                    int(132 + 20 * hov),
                    int(235 * sun_alpha),
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(sun_color)
                painter.drawEllipse(QPointF(0.0, 0.0), 3.3, 3.3)

                ray_pen = QPen(sun_color, 1.45)
                ray_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(ray_pen)
                for idx in range(8):
                    ang = idx * (math.pi / 4.0)
                    r_in = 5.2
                    r_out = 7.1 + 0.45 * hov
                    painter.drawLine(
                        QPointF(math.cos(ang) * r_in, math.sin(ang) * r_in),
                        QPointF(math.cos(ang) * r_out, math.sin(ang) * r_out),
                    )
                painter.restore()

        # 2) Hilal Ay + küçük yıldız simgesi (Aydınlık temadayken görünür — koyuya geçiş)
        if t > 0.02:
            moon_alpha = max(0.0, (t - 0.25) / 0.75)
            if moon_alpha > 0.01:
                painter.save()
                painter.translate(cx, cy)
                painter.rotate(-14.0 * hov - (1.0 - t) * 90.0)
                moon_color = QColor(79, 70, 229, int(235 * moon_alpha))

                outer = QPainterPath()
                outer.addEllipse(QPointF(-0.4, 0.2), 5.6, 5.6)
                cutout = QPainterPath()
                cutout.addEllipse(QPointF(2.5, -1.7), 4.7, 4.7)
                crescent = outer.subtracted(cutout)

                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(moon_color)
                painter.drawPath(crescent)

                # Sağ üstte zarif mini yıldız noktası
                painter.setBrush(QColor(99, 102, 241, int(215 * moon_alpha)))
                painter.drawEllipse(QPointF(4.2, -3.5), 1.15, 1.15)
                painter.restore()


class AudioLevelVisualizer(QWidget):
    """Mikrofon dinleme, düşünme ve sesli yanıtlama için yumuşak pastel dalga çubuğu."""

    def __init__(self, bar_count: int = 18, parent=None) -> None:
        super().__init__(parent)
        self.bar_count = bar_count
        self._mode = "idle"
        self._target_level = 0.0
        self._smooth_level = 0.0
        self._phase = 0.0

        self.setFixedSize(148, 32)
        self._timer = QTimer(self)
        self._timer.setInterval(38)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        if mode == "idle":
            self._target_level = 0.0
        self.update()

    def set_level(self, level: float) -> None:
        self._target_level = max(0.0, min(1.0, float(level)))

    def _tick(self) -> None:
        self._phase += 0.21
        self._smooth_level += (self._target_level - self._smooth_level) * 0.35
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        gap = 4
        bar_w = max(3, (w - gap * (self.bar_count - 1)) // self.bar_count)
        total_w = bar_w * self.bar_count + gap * (self.bar_count - 1)
        start_x = (w - total_w) // 2

        grad = QLinearGradient(float(start_x), 0.0, float(start_x + total_w), 0.0)
        if self._mode == "listening":
            grad.setColorAt(0.0, QColor("#F7A8B6"))
            grad.setColorAt(0.5, QColor("#E27B8E"))
            grad.setColorAt(1.0, QColor("#F093A5"))
        elif self._mode == "thinking":
            grad.setColorAt(0.0, QColor("#F4CF8E"))
            grad.setColorAt(0.5, QColor("#9AA3F8"))
            grad.setColorAt(1.0, QColor("#88C9F9"))
        elif self._mode == "speaking":
            grad.setColorAt(0.0, QColor("#7EE0E8"))
            grad.setColorAt(0.5, QColor("#8B94F8"))
            grad.setColorAt(1.0, QColor("#C8A8F8"))
        else:
            if is_light_theme():
                grad.setColorAt(0.0, QColor("#CBD5E1"))
                grad.setColorAt(0.5, QColor("#94A3B8"))
                grad.setColorAt(1.0, QColor("#CBD5E1"))
            else:
                grad.setColorAt(0.0, QColor("#3E4A61"))
                grad.setColorAt(0.5, QColor("#53627D"))
                grad.setColorAt(1.0, QColor("#3E4A61"))

        for i in range(self.bar_count):
            center_dist = abs(i - (self.bar_count - 1) / 2.0) / ((self.bar_count - 1) / 2.0)
            envelope = max(0.20, 1.0 - center_dist * 0.72)

            if self._mode == "idle":
                amp = 0.14 + 0.04 * math.sin(self._phase * 0.4 + i * 0.5)
            elif self._mode == "listening":
                wave_mod = 0.55 + 0.45 * math.sin(self._phase * 1.45 + i * 0.62)
                amp = max(0.16, min(1.0, (0.18 + self._smooth_level * 0.98) * envelope * wave_mod))
            elif self._mode == "thinking":
                wave_mod = 0.5 + 0.5 * math.sin(self._phase * 1.15 - i * 0.48)
                amp = 0.16 + 0.62 * wave_mod * envelope
            else:
                wave_mod = 0.5 + 0.5 * math.sin(self._phase * 1.55 + i * 0.68)
                amp = 0.20 + 0.80 * wave_mod * envelope

            bar_h = max(4, int(amp * (h - 4)))
            x = start_x + i * (bar_w + gap)
            y = (h - bar_h) // 2

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawRoundedRect(x, y, bar_w, bar_h, bar_w / 2.0, bar_w / 2.0)


class ThinkingBubbleWidget(QWidget):
    """Yapay zeka yanıt veya sistem aracı çalıştırırken sohbet içinde dönen canlı düşünme kartı."""

    def __init__(self, initial_status: str = "Yapay zeka sorunuzu analiz ediyor...", parent=None) -> None:
        super().__init__(parent)
        self._base_status = initial_status
        self._dot_count = 0

        outer = QHBoxLayout(self)
        outer.setContentsMargins(6, 4, 80, 4)

        card = QFrame()
        card.setObjectName("ThinkingBubble")
        card.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 10, 18, 10)
        row.setSpacing(12)

        self.mini_orb = AIOrbWidget(size=34, parent=card)
        self.mini_orb.set_mode("thinking")

        col = QVBoxLayout()
        col.setSpacing(2)
        title = QLabel("✦ AI Asistan çalışıyor")
        title.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {theme_color('accent_title')};")
        self.status_lbl = QLabel(initial_status)
        self.status_lbl.setStyleSheet(f"font-size: 12.5px; color: {theme_color('text_secondary')};")
        col.addWidget(title)
        col.addWidget(self.status_lbl)

        row.addWidget(self.mini_orb)
        row.addLayout(col)
        outer.addWidget(card)
        outer.addStretch()

        self._dot_timer = QTimer(self)
        self._dot_timer.setInterval(380)
        self._dot_timer.timeout.connect(self._animate_dots)
        self._dot_timer.start()

    def set_status_text(self, text: str) -> None:
        self._base_status = text.rstrip(".")
        self.status_lbl.setText(f"{self._base_status}...")

    def _animate_dots(self) -> None:
        self._dot_count = (self._dot_count + 1) % 4
        dots = "." * self._dot_count
        self.status_lbl.setText(f"{self._base_status}{dots}")


def _bar_style(percent: float, invert_good_high: bool = False) -> str:
    if invert_good_high:
        grad = (
            "qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #5CC8A1,stop:1 #7BE0B8)"
            if percent >= 50
            else (
                "qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #E7B873,stop:1 #F4CE90)"
                if percent >= 25
                else "qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #D97285,stop:1 #EB8F9F)"
            )
        )
    else:
        grad = (
            "qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #D97285,stop:1 #EB8F9F)"
            if percent >= 88
            else (
                "qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #E7B873,stop:1 #F4CE90)"
                if percent >= 72
                else "qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #7DD3FC,stop:1 #A5B4FC)"
            )
        )
    track_bg = "#E2E8F0" if is_light_theme() else "#232C40"
    return (
        f"QProgressBar {{ background-color: {track_bg}; border: none; border-radius: 4px; height: 7px; }}"
        f"QProgressBar::chunk {{ background: {grad}; border-radius: 4px; }}"
    )


class DiagnosticCard(QFrame):
    """Sistem araçlarından (pil, disk, genel sistem, masaüstü işlemleri) okunan canlı verileri kart olarak gösterir."""

    def __init__(self, data: dict[str, Any], parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DiagnosticCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        card_type = data.get("card_type", "")
        if card_type == "battery":
            self._build_battery(layout, data)
        elif card_type == "drive_analysis":
            self._build_drive_analysis(layout, data)
        elif card_type == "drives":
            self._build_drives(layout, data)
        elif card_type == "system_overview":
            self._build_system_overview(layout, data)
        elif card_type == "top_processes":
            self._build_top_processes(layout, data)
        elif card_type == "action_result":
            self._build_action_result(layout, data)
        elif card_type == "folder_list":
            self._build_folder_list(layout, data)
        elif card_type == "search_results":
            self._build_search_results(layout, data)

    def _build_battery(self, layout: QVBoxLayout, data: dict[str, Any]) -> None:
        header = QHBoxLayout()
        title = QLabel("🔋 Canlı Pil ve Şarj Raporu")
        title.setStyleSheet(f"font-weight: 700; font-size: 13px; color: {theme_color('accent_title')};")
        header.addWidget(title)
        header.addStretch()

        if not data.get("has_battery"):
            layout.addLayout(header)
            msg = QLabel(data.get("summary", "Dahili pil bulunamadı."))
            msg.setWordWrap(True)
            msg.setObjectName("MutedText")
            layout.addWidget(msg)
            return

        state_badge = QLabel(data.get("detailed_status") or data.get("charging_state", ""))
        state_badge.setObjectName("BadgeOk" if data.get("power_plugged") else "BadgeWarn")
        header.addWidget(state_badge)
        layout.addLayout(header)

        pct = float(data.get("percent", 0.0))
        bar_row = QHBoxLayout()
        pct_lbl = QLabel(f"%{pct:.0f}")
        pct_lbl.setStyleSheet(f"font-size: 20px; font-weight: 700; color: {theme_color('text_primary')};")
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(int(pct))
        bar.setTextVisible(False)
        bar.setStyleSheet(_bar_style(pct, invert_good_high=True))
        bar_row.addWidget(pct_lbl)
        bar_row.addWidget(bar, 1)
        layout.addLayout(bar_row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(5)
        metrics: list[tuple[str, str]] = [
            ("Kalan Süre", str(data.get("estimated_time_remaining", "Bilinmiyor"))),
        ]
        if "battery_health_percent" in data:
            metrics.append(
                (
                    "Pil Sağlığı",
                    f"%{data['battery_health_percent']} ({data.get('health_comment', '')})",
                )
            )
        if "design_capacity_mwh" in data and "full_charged_capacity_mwh" in data:
            metrics.append(
                (
                    "Kapasite (Tam / Tasarım)",
                    f"{data['full_charged_capacity_mwh']:,} / {data['design_capacity_mwh']:,} mWh".replace(",", "."),
                )
            )
        if "cycle_count" in data:
            metrics.append(("Şarj Döngüsü", str(data["cycle_count"])))
        if "voltage_v" in data:
            metrics.append(("Voltaj", f"{data['voltage_v']} V"))
        if "charge_rate_w" in data:
            metrics.append(("Şarj Hızı", f"{data['charge_rate_w']} W"))
        elif "discharge_rate_w" in data:
            metrics.append(("Tüketim Hızı", f"{data['discharge_rate_w']} W"))

        for idx, (label_text, val_text) in enumerate(metrics):
            r, c = divmod(idx, 2)
            cell = QLabel(f"<span style='color:#97A6BC;'>{label_text}:</span> <b>{val_text}</b>")
            cell.setWordWrap(True)
            grid.addWidget(cell, r, c)
        layout.addLayout(grid)

    def _build_drive_analysis(self, layout: QVBoxLayout, data: dict[str, Any]) -> None:
        drive_name = data.get("drive") or data.get("requested_drive", "Disk")
        header = QHBoxLayout()
        title = QLabel(f"💾 {drive_name} Sürücüsü Analizi")
        title.setStyleSheet(f"font-weight: 700; font-size: 13px; color: {theme_color('accent_title')};")
        header.addWidget(title)
        header.addStretch()

        if not data.get("found"):
            layout.addLayout(header)
            msg = QLabel(data.get("message") or data.get("error", "Sürücü bulunamadı."))
            msg.setWordWrap(True)
            msg.setObjectName("MutedText")
            layout.addWidget(msg)
            return

        pct = float(data.get("percent_used", 0.0))
        badge = QLabel(f"%{pct:.1f} Dolu • {data.get('free_gb', 0)} GB Boş")
        badge.setObjectName("BadgeErr" if pct >= 88 else ("BadgeWarn" if pct >= 72 else "BadgeOk"))
        header.addWidget(badge)
        layout.addLayout(header)

        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(int(pct))
        bar.setTextVisible(False)
        bar.setStyleSheet(_bar_style(pct))
        layout.addWidget(bar)

        cap = QLabel(
            f"Kullanılan: <b>{data.get('used_gb')} GB</b> / Toplam: <b>{data.get('total_gb')} GB</b> "
            f"(Boş: <b>{data.get('free_gb')} GB</b>)"
        )
        cap.setStyleSheet(f"font-size: 12px; color: {theme_color('text_secondary')};")
        layout.addWidget(cap)

        top_items = data.get("top_items") or []
        if top_items:
            sub = QLabel("En Çok Yer Kaplayan Öğeler (Kök Dizin):")
            sub.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {theme_color('text_muted')}; margin-top: 4px;")
            layout.addWidget(sub)
            for item in top_items[:6]:
                row = QHBoxLayout()
                icon = "📁" if item.get("type") == "Klasör" else "📄"
                name_lbl = QLabel(f"{icon} {item.get('name', '')}")
                name_lbl.setStyleSheet(f"color: {theme_color('text_body')}; font-size: 12px;")
                size_lbl = QLabel(str(item.get("size_human", "")))
                size_lbl.setStyleSheet(f"color: {theme_color('accent_code')}; font-weight: 600; font-size: 12px;")
                row.addWidget(name_lbl, 1)
                row.addWidget(size_lbl)
                layout.addLayout(row)

    def _build_drives(self, layout: QVBoxLayout, data: dict[str, Any]) -> None:
        title = QLabel("💽 Disk Bölümleri")
        title.setStyleSheet(f"font-weight: 700; font-size: 13px; color: {theme_color('accent_title')};")
        layout.addWidget(title)
        for drv in data.get("drives", []):
            pct = float(drv.get("percent_used", 0))
            lbl = QLabel(
                f"<b>{drv['drive']}</b> ({drv.get('fstype', '')}) — "
                f"{drv['used_gb']} / {drv['total_gb']} GB (Boş: {drv['free_gb']} GB, %{pct:.0f})"
            )
            lbl.setStyleSheet("font-size: 12px;")
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(int(pct))
            bar.setTextVisible(False)
            bar.setStyleSheet(_bar_style(pct))
            layout.addWidget(lbl)
            layout.addWidget(bar)

    def _build_system_overview(self, layout: QVBoxLayout, data: dict[str, Any]) -> None:
        title = QLabel("🖥 Sistem Özeti")
        title.setStyleSheet(f"font-weight: 700; font-size: 13px; color: {theme_color('accent_title')};")
        layout.addWidget(title)
        info = QLabel(
            f"<b>İşletim Sistemi:</b> {data.get('os', '')}<br>"
            f"<b>CPU:</b> %{data.get('cpu_percent', 0)} ({data.get('cpu_cores_physical', 0)} Fiziksel / {data.get('cpu_cores_logical', 0)} Mantıksal)<br>"
            f"<b>RAM:</b> {data.get('ram_used_gb', 0)} / {data.get('ram_total_gb', 0)} GB (%{data.get('ram_percent', 0)})<br>"
            f"<b>Çalışma Süresi:</b> {data.get('uptime', '')}"
        )
        info.setWordWrap(True)
        info.setStyleSheet(f"font-size: 12px; color: {theme_color('text_secondary')};")
        layout.addWidget(info)

    def _build_top_processes(self, layout: QVBoxLayout, data: dict[str, Any]) -> None:
        title = QLabel("⚡ En Çok Bellek Kullanan Uygulamalar")
        title.setStyleSheet(f"font-weight: 700; font-size: 13px; color: {theme_color('accent_title')};")
        layout.addWidget(title)
        for proc in (data.get("processes") or [])[:6]:
            row = QHBoxLayout()
            name_lbl = QLabel(str(proc.get("name", "")))
            name_lbl.setStyleSheet(f"font-size: 12px; color: {theme_color('text_body')};")
            val_lbl = QLabel(f"{proc.get('ram_mb', 0):.0f} MB RAM")
            val_lbl.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {theme_color('warn_text')};")
            row.addWidget(name_lbl, 1)
            row.addWidget(val_lbl)
            layout.addLayout(row)

    def _build_action_result(self, layout: QVBoxLayout, data: dict[str, Any]) -> None:
        success = bool(data.get("success"))
        perm_denied = bool(data.get("permission_denied"))
        action_title = str(data.get("action_title") or "Masaüstü İşlemi")
        target_path = str(data.get("path") or "")

        header = QHBoxLayout()
        icon = "✅" if success else ("🔒" if perm_denied else "⚠️")
        title = QLabel(f"{icon} {action_title}")
        title.setStyleSheet(f"font-weight: 700; font-size: 13px; color: {theme_color('accent_title')};")
        header.addWidget(title)
        header.addStretch()

        badge = QLabel("Tamamlandı" if success else ("İzin Kapalı" if perm_denied else "Yapılamadı"))
        badge.setObjectName("BadgeOk" if success else ("BadgeWarn" if perm_denied else "BadgeErr"))
        header.addWidget(badge)
        layout.addLayout(header)

        msg = QLabel(str(data.get("message") or ""))
        msg.setWordWrap(True)
        msg.setStyleSheet(f"font-size: 12px; color: {theme_color('text_body')};")
        layout.addWidget(msg)

        if target_path:
            path_row = QHBoxLayout()
            path_lbl = QLabel(f"<code>{html.escape(target_path)}</code>")
            path_lbl.setTextFormat(Qt.TextFormat.RichText)
            path_lbl.setWordWrap(True)
            path_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            path_lbl.setStyleSheet(f"font-size: 11.5px; color: {theme_color('accent_code')};")
            path_row.addWidget(path_lbl, 1)

            if success and Path(target_path).exists() and os.name == "nt":
                open_btn = SoftButton("📂 Klasörde Göster", corner_radius=10.0)
                open_btn.setObjectName("SmallActionBtn")
                open_btn.clicked.connect(lambda _c=False, p=target_path: self._reveal_in_explorer(p))
                path_row.addWidget(open_btn)

            layout.addLayout(path_row)

    @staticmethod
    def _reveal_in_explorer(path_str: str) -> None:
        p = Path(path_str)
        if not p.exists():
            return
        try:
            subprocess.Popen(["explorer.exe", f"/select,{p}"])
        except Exception:
            pass

    @staticmethod
    def _open_path_directly(path_str: str) -> None:
        p = Path(path_str)
        if not p.exists():
            return
        try:
            if os.name == "nt":
                os.startfile(str(p))
        except Exception:
            pass

    def _build_search_results(self, layout: QVBoxLayout, data: dict[str, Any]) -> None:
        query = str(data.get("query") or "")
        count = int(data.get("count") or 0)
        elapsed_ms = data.get("elapsed_ms")

        header = QHBoxLayout()
        title = QLabel(f"🔍 Arama Sonuçları: \"{query}\"")
        title.setStyleSheet(f"font-weight: 700; font-size: 13px; color: {theme_color('accent_title')};")
        header.addWidget(title)
        header.addStretch()

        badge_text = f"{count} Sonuç" + (f" • {elapsed_ms} ms" if elapsed_ms is not None else "")
        badge = QLabel(badge_text if count > 0 else "Bulunamadı")
        badge.setObjectName("BadgeOk" if count > 0 else "BadgeWarn")
        header.addWidget(badge)
        layout.addLayout(header)

        if data.get("opened_in_explorer") and data.get("opened_path"):
            opened_lbl = QLabel(f"📂 Dosya Gezgini'nde açıldı: <code>{html.escape(str(data['opened_path']))}</code>")
            opened_lbl.setTextFormat(Qt.TextFormat.RichText)
            opened_lbl.setWordWrap(True)
            opened_lbl.setStyleSheet(f"font-size: 11.5px; color: {theme_color('ok_text')};")
            layout.addWidget(opened_lbl)

        results = data.get("results") or []
        if not results:
            msg = QLabel(str(data.get("message") or "Eşleşen dosya veya klasör bulunamadı."))
            msg.setWordWrap(True)
            msg.setObjectName("MutedText")
            layout.addWidget(msg)
            return

        for item in results[:8]:
            item_path = str(item.get("path") or "")
            item_name = str(item.get("name") or "")
            item_type = str(item.get("type") or "Dosya")
            size_txt = str(item.get("size_human") or "")
            icon = "📁" if item_type == "Klasör" else "📄"

            row_frame = QFrame()
            row_frame.setStyleSheet(
                f"QFrame {{ background-color: {theme_color('search_row_bg')}; "
                f"border: 1px solid {theme_color('search_row_border')}; border-radius: 10px; }}"
            )
            row_l = QHBoxLayout(row_frame)
            row_l.setContentsMargins(10, 7, 8, 7)
            row_l.setSpacing(8)

            info_col = QVBoxLayout()
            info_col.setSpacing(2)
            name_suffix = (
                f"  <span style='color:{theme_color('text_muted')}; font-weight:400;'>({size_txt})</span>"
                if size_txt
                else ""
            )
            name_lbl = QLabel(f"{icon} <b>{html.escape(item_name)}</b>{name_suffix}")
            name_lbl.setTextFormat(Qt.TextFormat.RichText)
            name_lbl.setWordWrap(True)
            name_lbl.setStyleSheet(f"font-size: 12px; color: {theme_color('text_primary')};")

            path_lbl = QLabel(html.escape(item_path))
            path_lbl.setWordWrap(True)
            path_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            path_lbl.setStyleSheet(f"font-size: 11px; color: {theme_color('accent_link')};")

            info_col.addWidget(name_lbl)
            info_col.addWidget(path_lbl)
            row_l.addLayout(info_col, 1)

            if item_path and os.name == "nt":
                show_btn = SoftButton("📂 Göster", corner_radius=9.0)
                show_btn.setObjectName("SmallActionBtn")
                show_btn.setToolTip("Dosya Gezgini'nde klasörü aç ve dosyayı seç")
                show_btn.clicked.connect(lambda _c=False, p=item_path: self._reveal_in_explorer(p))
                row_l.addWidget(show_btn)

                open_btn = SoftButton("▶ Aç", corner_radius=9.0)
                open_btn.setObjectName("SmallActionBtn")
                open_btn.setToolTip("Dosyayı veya klasörü doğrudan aç")
                open_btn.clicked.connect(lambda _c=False, p=item_path: self._open_path_directly(p))
                row_l.addWidget(open_btn)

            layout.addWidget(row_frame)

    def _build_folder_list(self, layout: QVBoxLayout, data: dict[str, Any]) -> None:
        path_str = str(data.get("path") or "Klasör")
        title = QLabel(f"📂 Klasör İçeriği: {path_str}")
        title.setWordWrap(True)
        title.setStyleSheet(f"font-weight: 700; font-size: 12.5px; color: {theme_color('accent_title')};")
        layout.addWidget(title)

        if not data.get("found"):
            lbl = QLabel(str(data.get("message") or "Klasör bulunamadı."))
            lbl.setObjectName("MutedText")
            layout.addWidget(lbl)
            return

        folders = data.get("folders") or []
        files = data.get("files") or []
        summary = QLabel(
            f"<b>{data.get('folder_count', len(folders))}</b> klasör, "
            f"<b>{data.get('file_count', len(files))}</b> dosya"
        )
        summary.setStyleSheet(f"font-size: 12px; color: {theme_color('text_secondary')};")
        layout.addWidget(summary)

        preview_items = [f"📁 {f}" for f in folders[:6]] + [f"📄 {f}" for f in files[:6]]
        if preview_items:
            items_lbl = QLabel("  •  ".join(preview_items))
            items_lbl.setWordWrap(True)
            items_lbl.setStyleSheet(f"font-size: 11.5px; color: {theme_color('text_muted')};")
            layout.addWidget(items_lbl)


class UserMessageWidget(QWidget):
    """Sağa hizalı yumuşak lavanta-indigo kullanıcı mesaj balonu."""

    def __init__(
        self,
        text: str,
        via_voice: bool = False,
        thumbnail_bytes: Optional[bytes] = None,
        used_screen_badge: bool = False,
        timestamp: Optional[str] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(64, 4, 6, 4)
        outer.addStretch()

        bubble = QFrame()
        bubble.setObjectName("UserBubble")
        bubble.setMaximumWidth(640)
        bubble.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(bubble)
        layout.setContentsMargins(16, 11, 16, 11)
        layout.setSpacing(6)

        meta = QHBoxLayout()
        mode_lbl = QLabel("🎤 Sesli Soru" if via_voice else "⌨️ Yazılı Soru")
        mode_lbl.setStyleSheet("font-size: 11px; font-weight: 600; color: #D8E0FF;")
        time_lbl = QLabel(timestamp or datetime.now().strftime("%H:%M"))
        time_lbl.setStyleSheet("font-size: 11px; color: #BCC8FA;")
        meta.addWidget(mode_lbl)
        meta.addStretch()
        meta.addWidget(time_lbl)
        layout.addLayout(meta)

        body = QLabel(text)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setStyleSheet("font-size: 13.5px; color: #F8FAFC;")
        layout.addWidget(body)

        if thumbnail_bytes:
            pix = QPixmap()
            if pix.loadFromData(thumbnail_bytes):
                img_lbl = QLabel()
                img_lbl.setPixmap(
                    pix.scaledToWidth(
                        min(240, pix.width()),
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
                img_lbl.setStyleSheet(
                    "border: 1px solid rgba(199, 210, 254, 0.35); border-radius: 10px; margin-top: 4px;"
                )
                layout.addWidget(img_lbl)
                cap = QLabel("📸 Ekran görüntüsü eklendi")
                cap.setStyleSheet("font-size: 11px; color: #D8E0FF;")
                layout.addWidget(cap)
        elif used_screen_badge:
            cap = QLabel("📸 Ekran görüntüsü ile soruldu")
            cap.setStyleSheet("font-size: 11px; color: #D8E0FF;")
            layout.addWidget(cap)

        outer.addWidget(bubble)


def _format_step_html(step_text: str) -> str:
    """Adım satırındaki **kalın**, *italik* ve `kod` Markdown işaretlerini aktif temaya uygun HTML'e çevirir."""
    safe = html.escape(step_text or "")
    safe = re.sub(
        r"`([^`]+)`",
        rf"<code style='background-color:{theme_color('code_bg')};color:{theme_color('accent_code')};padding:1px 5px;border-radius:4px;'>\1</code>",
        safe,
    )
    safe = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", safe)
    safe = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", safe)
    return safe


class AssistantMessageWidget(QWidget):
    """Sola hizalı soft cam-dokulu yapay zeka yanıt kartı."""

    replay_requested = Signal(str)

    def __init__(
        self,
        spoken_text: str,
        display_markdown: str,
        steps: list[str],
        diagnostics: list[dict[str, Any]],
        used_screen: bool = False,
        timestamp: Optional[str] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._spoken_text = spoken_text
        self._plain_copy_text = display_markdown
        if steps:
            self._plain_copy_text += "\n\nAdım Adım Rehber:\n" + "\n".join(
                f"{idx}. {step}" for idx, step in enumerate(steps, 1)
            )

        outer = QHBoxLayout(self)
        outer.setContentsMargins(6, 4, 44, 4)

        bubble = QFrame()
        bubble.setObjectName("AssistantBubble")
        bubble.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(bubble)
        layout.setContentsMargins(18, 14, 18, 15)
        layout.setSpacing(10)

        header = QHBoxLayout()
        name_lbl = QLabel("✦ AI Asistan")
        name_lbl.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {theme_color('accent_link')};")
        header.addWidget(name_lbl)

        if used_screen:
            scr_badge = QLabel("👁 Ekran Analiz Edildi")
            scr_badge.setObjectName("BadgeOk")
            header.addWidget(scr_badge)

        time_lbl = QLabel(timestamp or datetime.now().strftime("%H:%M"))
        time_lbl.setStyleSheet(f"font-size: 11px; color: {theme_color('text_muted')};")
        header.addWidget(time_lbl)
        header.addStretch()

        replay_btn = SoftButton("🔊 Tekrar Oku", corner_radius=10.0)
        replay_btn.setObjectName("SmallActionBtn")
        replay_btn.clicked.connect(lambda: self.replay_requested.emit(self._spoken_text))
        header.addWidget(replay_btn)

        copy_btn = SoftButton("📋 Kopyala", corner_radius=10.0)
        copy_btn.setObjectName("SmallActionBtn")
        copy_btn.clicked.connect(lambda: self._copy_text(copy_btn))
        header.addWidget(copy_btn)

        layout.addLayout(header)

        for diag in diagnostics:
            if isinstance(diag, dict) and diag.get("card_type"):
                layout.addWidget(DiagnosticCard(diag))

        content_lbl = QLabel()
        content_lbl.setTextFormat(Qt.TextFormat.RichText)
        content_lbl.setText(render_markdown_html(display_markdown))
        content_lbl.setWordWrap(True)
        content_lbl.setOpenExternalLinks(True)
        content_lbl.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        layout.addWidget(content_lbl)

        if steps:
            steps_box = QFrame()
            steps_box.setObjectName("StepsBox")
            steps_layout = QVBoxLayout(steps_box)
            steps_layout.setContentsMargins(14, 11, 14, 12)
            steps_layout.setSpacing(7)

            steps_title = QLabel("📋 Adım Adım Yönlendirme (Yaptıkça İşaretleyebilirsiniz)")
            steps_title.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {theme_color('accent_title')};")
            steps_layout.addWidget(steps_title)

            for idx, step_text in enumerate(steps, 1):
                row_w = QWidget()
                row_l = QHBoxLayout(row_w)
                row_l.setContentsMargins(0, 2, 0, 2)
                row_l.setSpacing(10)

                cb = QCheckBox()
                cb.setCursor(Qt.CursorShape.PointingHandCursor)

                step_lbl = QLabel(f"<b>{idx}.</b> {_format_step_html(step_text)}")
                step_lbl.setWordWrap(True)
                step_lbl.setTextFormat(Qt.TextFormat.RichText)
                step_lbl.setStyleSheet(f"font-size: 13px; color: {theme_color('text_body')};")
                step_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

                def _on_toggle(checked: bool, lbl: QLabel = step_lbl) -> None:
                    if checked:
                        lbl.setStyleSheet(
                            f"font-size: 13px; color: {theme_color('text_muted')}; text-decoration: line-through;"
                        )
                    else:
                        lbl.setStyleSheet(f"font-size: 13px; color: {theme_color('text_body')};")

                cb.toggled.connect(_on_toggle)
                row_l.addWidget(cb, 0, Qt.AlignmentFlag.AlignTop)
                row_l.addWidget(step_lbl, 1)
                steps_layout.addWidget(row_w)

            layout.addWidget(steps_box)

        outer.addWidget(bubble)

    def _copy_text(self, btn: QPushButton) -> None:
        QApplication.clipboard().setText(self._plain_copy_text)
        btn.setText("✓ Kopyalandı")
        QTimer.singleShot(1800, lambda: btn.setText("📋 Kopyala"))


class MiniRingGauge(QWidget):
    """Tıklanabilir, yumuşak 450ms geçişli dairesel halka gösterge (Pil, CPU, RAM)."""

    clicked = Signal()

    def __init__(
        self,
        label: str,
        color_start: str,
        color_end: str,
        tooltip: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._label = label
        self._sub = ""
        self._color_start = QColor(color_start)
        self._color_end = QColor(color_end)
        self._value = 0.0
        self._target_value = 0.0
        self._hover = 0.0
        self._ripple = 0.0
        self._ripple_active = False
        self._ripple_pos = QPointF(0.0, 0.0)
        self._unavailable = False

        self.setMinimumSize(68, 80)
        self.setFixedHeight(82)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            self.setToolTip(tooltip)

        self._val_anim = QVariantAnimation(self)
        self._val_anim.setDuration(460)
        self._val_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._val_anim.valueChanged.connect(self._on_val)

        self._hov_anim = QVariantAnimation(self)
        self._hov_anim.setDuration(190)
        self._hov_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hov_anim.valueChanged.connect(self._on_hov)

        self._rip_anim = QVariantAnimation(self)
        self._rip_anim.setDuration(360)
        self._rip_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._rip_anim.valueChanged.connect(self._on_rip)
        self._rip_anim.finished.connect(self._on_rip_done)

    def set_metric(
        self,
        percent: float,
        subtitle: str = "",
        color_start: Optional[str] = None,
        color_end: Optional[str] = None,
        unavailable: bool = False,
    ) -> None:
        self._sub = subtitle
        self._unavailable = unavailable
        if color_start:
            self._color_start = QColor(color_start)
        if color_end:
            self._color_end = QColor(color_end)

        clamped = max(0.0, min(100.0, float(percent)))
        if abs(clamped - self._target_value) > 0.2:
            self._target_value = clamped
            self._val_anim.stop()
            self._val_anim.setStartValue(self._value)
            self._val_anim.setEndValue(clamped)
            self._val_anim.start()
        else:
            self._value = clamped
            self.update()

    def _on_val(self, v: Any) -> None:
        self._value = float(v)
        self.update()

    def _on_hov(self, v: Any) -> None:
        self._hover = float(v)
        self.update()

    def _on_rip(self, v: Any) -> None:
        self._ripple = float(v)
        self.update()

    def _on_rip_done(self) -> None:
        self._ripple_active = False
        self._ripple = 0.0
        self.update()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hov_anim.stop()
        self._hov_anim.setStartValue(self._hover)
        self._hov_anim.setEndValue(1.0)
        self._hov_anim.start()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hov_anim.stop()
        self._hov_anim.setStartValue(self._hover)
        self._hov_anim.setEndValue(0.0)
        self._hov_anim.start()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._ripple_pos = event.position()
            self._ripple_active = True
            self._rip_anim.stop()
            self._rip_anim.setStartValue(0.0)
            self._rip_anim.setEndValue(1.0)
            self._rip_anim.start()
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 11.0, 11.0)
        painter.setClipPath(clip)

        light = is_light_theme()

        # Hover yumuşak arka plan kartı
        painter.setPen(Qt.PenStyle.NoPen)
        if light:
            painter.setBrush(QColor(91, 124, 250, int(10 + 22 * self._hover)))
        else:
            painter.setBrush(QColor(180, 198, 255, int(12 + 26 * self._hover)))
        painter.drawRoundedRect(rect, 11.0, 11.0)

        # Tıklama dalgası
        if self._ripple_active and self._ripple > 0.0:
            rad = max(8.0, math.hypot(w, h) * 0.85 * self._ripple)
            alpha = int((1.0 - self._ripple) * (52 if light else 65))
            rip_rgb = (91, 124, 250) if light else (200, 218, 255)
            rg = QRadialGradient(self._ripple_pos, rad)
            rg.setColorAt(0.0, QColor(*rip_rgb, alpha))
            rg.setColorAt(1.0, QColor(*rip_rgb, 0))
            painter.setBrush(rg)
            painter.drawEllipse(self._ripple_pos, rad, rad)

        # İnce hover çerçeve
        border_a = int((26 if light else 16) + 75 * self._hover)
        border_rgb = (91, 124, 250) if light else (175, 198, 255)
        painter.setPen(QPen(QColor(*border_rgb, border_a), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 11.0, 11.0)

        # Dairesel halka
        ring_d = 42.0
        cx = w / 2.0
        cy = 27.0
        ring_rect = QRectF(cx - ring_d / 2.0, cy - ring_d / 2.0, ring_d, ring_d)

        track_col = QColor(220, 228, 240, 220) if light else QColor(42, 52, 74, 190)
        track_pen = QPen(track_col, 4.0)
        track_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.drawEllipse(ring_rect)

        if not self._unavailable:
            arc_grad = QLinearGradient(ring_rect.left(), ring_rect.top(), ring_rect.right(), ring_rect.bottom())
            arc_grad.setColorAt(0.0, self._color_start)
            arc_grad.setColorAt(1.0, self._color_end)
            arc_pen = QPen(arc_grad, 4.2 + 0.5 * self._hover)
            arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(arc_pen)
            span = int(-360.0 * (self._value / 100.0) * 16.0)
            painter.drawArc(ring_rect, 90 * 16, span)

        # Halka içi yüzde metni
        val_font = self.font()
        val_font.setPointSizeF(8.8)
        val_font.setBold(True)
        painter.setFont(val_font)
        val_col = QColor("#1E293B") if light else QColor("#EFF4FC")
        painter.setPen(val_col if not self._unavailable else QColor("#7B8BA6"))
        val_txt = "—" if self._unavailable else f"%{self._value:.0f}"
        painter.drawText(ring_rect, Qt.AlignmentFlag.AlignCenter, val_txt)

        # Alt etiket ve kısa durum
        lbl_font = self.font()
        lbl_font.setPointSizeF(8.4)
        lbl_font.setBold(True)
        painter.setFont(lbl_font)
        painter.setPen(QColor("#334155") if light else QColor("#DCE5F2"))
        painter.drawText(QRectF(2.0, 50.0, w - 4.0, 15.0), Qt.AlignmentFlag.AlignCenter, self._label)

        if self._sub:
            sub_font = self.font()
            sub_font.setPointSizeF(7.4)
            sub_font.setBold(False)
            painter.setFont(sub_font)
            painter.setPen(QColor("#64748B") if light else QColor("#8A9AB5"))
            painter.drawText(QRectF(2.0, 64.0, w - 4.0, 14.0), Qt.AlignmentFlag.AlignCenter, self._sub)


class AnimatedDriveRow(QWidget):
    """Tıklanabilir, yumuşak geçişli disk kullanım çubuğu satırı (C:, D: vb.)."""

    clicked = Signal(str)

    def __init__(self, drive_letter: str, parent=None) -> None:
        super().__init__(parent)
        self.drive_letter = drive_letter
        self._free_gb = 0.0
        self._total_gb = 0.0
        self._percent = 0.0
        self._target_percent = 0.0
        self._hover = 0.0
        self._ripple = 0.0
        self._ripple_active = False
        self._ripple_pos = QPointF(0.0, 0.0)

        self.setFixedHeight(38)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{drive_letter} sürücüsünü analiz etmek ve temizlik önerisi almak için tıklayın")

        self._val_anim = QVariantAnimation(self)
        self._val_anim.setDuration(460)
        self._val_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._val_anim.valueChanged.connect(self._on_val)

        self._hov_anim = QVariantAnimation(self)
        self._hov_anim.setDuration(190)
        self._hov_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hov_anim.valueChanged.connect(self._on_hov)

        self._rip_anim = QVariantAnimation(self)
        self._rip_anim.setDuration(360)
        self._rip_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._rip_anim.valueChanged.connect(self._on_rip)
        self._rip_anim.finished.connect(self._on_rip_done)

    def update_drive(self, free_gb: float, total_gb: float, percent_used: float) -> None:
        self._free_gb = float(free_gb)
        self._total_gb = float(total_gb)
        clamped = max(0.0, min(100.0, float(percent_used)))
        if abs(clamped - self._target_percent) > 0.2:
            self._target_percent = clamped
            self._val_anim.stop()
            self._val_anim.setStartValue(self._percent)
            self._val_anim.setEndValue(clamped)
            self._val_anim.start()
        else:
            self._percent = clamped
            self.update()

    def _on_val(self, v: Any) -> None:
        self._percent = float(v)
        self.update()

    def _on_hov(self, v: Any) -> None:
        self._hover = float(v)
        self.update()

    def _on_rip(self, v: Any) -> None:
        self._ripple = float(v)
        self.update()

    def _on_rip_done(self) -> None:
        self._ripple_active = False
        self._ripple = 0.0
        self.update()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hov_anim.stop()
        self._hov_anim.setStartValue(self._hover)
        self._hov_anim.setEndValue(1.0)
        self._hov_anim.start()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hov_anim.stop()
        self._hov_anim.setStartValue(self._hover)
        self._hov_anim.setEndValue(0.0)
        self._hov_anim.start()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._ripple_pos = event.position()
            self._ripple_active = True
            self._rip_anim.stop()
            self._rip_anim.setStartValue(0.0)
            self._rip_anim.setEndValue(1.0)
            self._rip_anim.start()
            self.clicked.emit(self.drive_letter)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 9.0, 9.0)
        painter.setClipPath(clip)

        light = is_light_theme()

        # Hover yumuşak parlama
        if self._hover > 0.005:
            painter.setPen(Qt.PenStyle.NoPen)
            h_rgb = (91, 124, 250) if light else (175, 198, 255)
            painter.setBrush(QColor(*h_rgb, int((18 if light else 24) * self._hover)))
            painter.drawRoundedRect(rect, 9.0, 9.0)

        if self._ripple_active and self._ripple > 0.0:
            rad = max(8.0, math.hypot(w, h) * 0.8 * self._ripple)
            alpha = int((1.0 - self._ripple) * (50 if light else 60))
            r_rgb = (91, 124, 250) if light else (200, 218, 255)
            rg = QRadialGradient(self._ripple_pos, rad)
            rg.setColorAt(0.0, QColor(*r_rgb, alpha))
            rg.setColorAt(1.0, QColor(*r_rgb, 0))
            painter.setBrush(rg)
            painter.drawEllipse(self._ripple_pos, rad, rad)

        # Üst satır: Disk rozeti + Boş alan + Yüzde
        badge_rect = QRectF(6.0, 5.0, 24.0, 16.0)
        painter.setPen(Qt.PenStyle.NoPen)
        badge_bg = QColor(91, 124, 250, int(28 + 20 * self._hover)) if light else QColor(147, 197, 253, int(34 + 26 * self._hover))
        painter.setBrush(badge_bg)
        painter.drawRoundedRect(badge_rect, 5.0, 5.0)

        b_font = self.font()
        b_font.setPointSizeF(8.0)
        b_font.setBold(True)
        painter.setFont(b_font)
        painter.setPen(QColor("#3B5BDB") if light else QColor("#A5C8FA"))
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, self.drive_letter)

        info_font = self.font()
        info_font.setPointSizeF(8.5)
        info_font.setBold(False)
        painter.setFont(info_font)
        painter.setPen(QColor("#334155") if light else QColor("#CBD5E1"))
        painter.drawText(
            QRectF(36.0, 4.0, w - 82.0, 18.0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            f"{self._free_gb:.1f} GB boş",
        )

        pct_font = self.font()
        pct_font.setPointSizeF(8.2)
        pct_font.setBold(True)
        painter.setFont(pct_font)
        if light:
            pct_color = (
                QColor("#BE123C")
                if self._percent >= 88
                else (QColor("#B45309") if self._percent >= 72 else QColor("#64748B"))
            )
        else:
            pct_color = (
                QColor("#F7A8B6")
                if self._percent >= 88
                else (QColor("#FCD396") if self._percent >= 72 else QColor("#97A6BC"))
            )
        painter.setPen(pct_color)
        painter.drawText(
            QRectF(w - 44.0, 4.0, 38.0, 18.0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            f"%{self._percent:.0f}",
        )

        # Alt pürüzsüz çubuk
        bar_rect = QRectF(6.0, 26.0, w - 12.0, 6.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(220, 228, 240) if light else QColor(35, 44, 64))
        painter.drawRoundedRect(bar_rect, 3.0, 3.0)

        fill_w = max(6.0, bar_rect.width() * (self._percent / 100.0)) if self._percent > 0 else 0.0
        if fill_w > 0:
            fill_rect = QRectF(bar_rect.left(), bar_rect.top(), fill_w, bar_rect.height())
            grad = QLinearGradient(fill_rect.left(), 0.0, fill_rect.right(), 0.0)
            if self._percent >= 88:
                grad.setColorAt(0.0, QColor("#D97285"))
                grad.setColorAt(1.0, QColor("#F093A5"))
            elif self._percent >= 72:
                grad.setColorAt(0.0, QColor("#E7B873"))
                grad.setColorAt(1.0, QColor("#F4CE90"))
            else:
                grad.setColorAt(0.0, QColor("#7DD3FC"))
                grad.setColorAt(1.0, QColor("#A5B4FC"))
            painter.setBrush(grad)
            painter.drawRoundedRect(fill_rect, 3.0, 3.0)


class LiveTelemetryWidget(QFrame):
    """Üç dairesel halka (Pil, CPU, RAM) + tıklanabilir disk çubuklarıyla modern canlı sistem kartı."""

    prompt_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._drive_rows: dict[str, AnimatedDriveRow] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 9)
        layout.setSpacing(8)

        rings_row = QHBoxLayout()
        rings_row.setSpacing(5)

        self.bat_ring = MiniRingGauge(
            "Pil",
            "#5CC8A1",
            "#86EFAC",
            tooltip="Detaylı pil ve şarj raporu için tıklayın",
            parent=self,
        )
        self.cpu_ring = MiniRingGauge(
            "CPU",
            "#7DD3FC",
            "#93C5FD",
            tooltip="İşlemci ve genel performans analizi için tıklayın",
            parent=self,
        )
        self.ram_ring = MiniRingGauge(
            "RAM",
            "#9AA3F8",
            "#C4A5F7",
            tooltip="En çok bellek kullanan uygulamaları görmek için tıklayın",
            parent=self,
        )

        self.bat_ring.clicked.connect(
            lambda: self.prompt_requested.emit(
                "Bilgisayarımda detaylı şarj ve pil bilgilerimi göster, pil sağlığım nasıl?"
            )
        )
        self.cpu_ring.clicked.connect(
            lambda: self.prompt_requested.emit(
                "Bilgisayarımın genel performansını, işlemci ve RAM durumunu analiz eder misin?"
            )
        )
        self.ram_ring.clicked.connect(
            lambda: self.prompt_requested.emit(
                "Bilgisayarımda şu an en çok RAM kullanan uygulamalar hangileri, özetler misin?"
            )
        )

        rings_row.addWidget(self.bat_ring, 1)
        rings_row.addWidget(self.cpu_ring, 1)
        rings_row.addWidget(self.ram_ring, 1)
        layout.addLayout(rings_row)

        # İnce ayırıcı çizgi
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: rgba(203, 213, 225, 0.08); border: none;")
        layout.addWidget(divider)

        self.drives_layout = QVBoxLayout()
        self.drives_layout.setContentsMargins(0, 0, 0, 0)
        self.drives_layout.setSpacing(4)
        layout.addLayout(self.drives_layout)

    def update_snapshot(self, snap: dict[str, Any]) -> None:
        bat = snap.get("battery")
        if bat:
            pct = float(bat["percent"])
            sub = "Prizde" if bat["power_plugged"] else "Pilde"
            if pct >= 50:
                c0, c1 = "#5CC8A1", "#86EFAC"
            elif pct >= 25:
                c0, c1 = "#E7B873", "#F4CE90"
            else:
                c0, c1 = "#D97285", "#F093A5"
            self.bat_ring.set_metric(pct, subtitle=sub, color_start=c0, color_end=c1, unavailable=False)
        else:
            self.bat_ring.set_metric(0.0, subtitle="AC Güç", unavailable=True)

        cpu_pct = float(snap.get("cpu_percent", 0.0))
        cpu_c0, cpu_c1 = ("#D97285", "#F093A5") if cpu_pct >= 85 else ("#7DD3FC", "#93C5FD")
        self.cpu_ring.set_metric(cpu_pct, subtitle="İşlemci", color_start=cpu_c0, color_end=cpu_c1)

        ram_pct = float(snap.get("ram_percent", 0.0))
        ram_sub = f"{snap.get('ram_used_gb', 0):.0f}/{snap.get('ram_total_gb', 0):.0f} GB"
        ram_c0, ram_c1 = ("#E7B873", "#F4CE90") if ram_pct >= 85 else ("#9AA3F8", "#C4A5F7")
        self.ram_ring.set_metric(ram_pct, subtitle=ram_sub, color_start=ram_c0, color_end=ram_c1)

        drives = (snap.get("drives") or [])[:4]
        active_letters = [str(d["drive"]) for d in drives]

        # Artık olmayan sürücüleri kaldır
        for old_letter in list(self._drive_rows.keys()):
            if old_letter not in active_letters:
                row_w = self._drive_rows.pop(old_letter)
                self.drives_layout.removeWidget(row_w)
                row_w.deleteLater()

        # Mevcut sürücüleri titremeden yumuşak animasyonla güncelle
        for drv in drives:
            letter = str(drv["drive"])
            if letter not in self._drive_rows:
                row_w = AnimatedDriveRow(letter, parent=self)
                row_w.clicked.connect(
                    lambda d_letter: self.prompt_requested.emit(
                        f"{d_letter} diskimi analiz et, en çok yer kaplayan klasörler neler ve nasıl güvenli temizleyebilirim?"
                    )
                )
                self._drive_rows[letter] = row_w
                self.drives_layout.addWidget(row_w)
            self._drive_rows[letter].update_drive(
                free_gb=float(drv.get("free_gb", 0.0)),
                total_gb=float(drv.get("total_gb", 0.0)),
                percent_used=float(drv.get("percent_used", 0.0)),
            )


class HistorySessionItemWidget(QFrame):
    """Sol kenar çubuğunda yumuşak 200ms hover/ripple animasyonlu ve parlayan aksan çubuklu geçmiş sohbet kartı."""

    selected = Signal(str)
    delete_requested = Signal(str)

    def __init__(
        self,
        session_id: str,
        title: str,
        time_label: str,
        message_count: int,
        active: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.session_id = session_id
        self._active = bool(active)
        self._hover = 0.0
        self._ripple = 0.0
        self._ripple_active = False
        self._ripple_pos = QPointF(0.0, 0.0)

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(52)

        self._hov_anim = QVariantAnimation(self)
        self._hov_anim.setDuration(190)
        self._hov_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hov_anim.valueChanged.connect(self._on_hov)

        self._rip_anim = QVariantAnimation(self)
        self._rip_anim.setDuration(360)
        self._rip_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._rip_anim.valueChanged.connect(self._on_rip)
        self._rip_anim.finished.connect(self._on_rip_done)

        row = QHBoxLayout(self)
        row.setContentsMargins(14 if active else 12, 7, 7, 7)
        row.setSpacing(6)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        self._title_lbl = QLabel()
        self._title_lbl.setToolTip(title)
        self._title_lbl.setStyleSheet(
            f"background: transparent; font-size: 12px; font-weight: 600; color: {theme_color('text_primary')};"
            if active
            else f"background: transparent; font-size: 12px; font-weight: 500; color: {theme_color('text_body')};"
        )
        elided = self._title_lbl.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, 178)
        self._title_lbl.setText(elided)
        self._title_lbl.setWordWrap(False)
        self._title_lbl.setMinimumWidth(0)

        meta_parts = [p for p in (time_label, f"{message_count} mesaj" if message_count else "") if p]
        meta_lbl = QLabel(" • ".join(meta_parts))
        meta_lbl.setStyleSheet(f"background: transparent; font-size: 10.5px; color: {theme_color('text_muted')};")

        text_col.addWidget(self._title_lbl)
        text_col.addWidget(meta_lbl)
        row.addLayout(text_col, 1)

        self._del_btn = SoftButton("×", corner_radius=7.0, shimmer_on_hover=False)
        self._del_btn.setObjectName("HistoryDeleteBtn")
        self._del_btn.setToolTip("Bu sohbeti sil")
        self._del_btn.setFixedSize(22, 22)
        self._del_btn.clicked.connect(lambda: self.delete_requested.emit(self.session_id))
        row.addWidget(self._del_btn, 0, Qt.AlignmentFlag.AlignVCenter)

    def _on_hov(self, v: Any) -> None:
        self._hover = float(v)
        self.update()

    def _on_rip(self, v: Any) -> None:
        self._ripple = float(v)
        self.update()

    def _on_rip_done(self) -> None:
        self._ripple_active = False
        self._ripple = 0.0
        self.update()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hov_anim.stop()
        self._hov_anim.setStartValue(self._hover)
        self._hov_anim.setEndValue(1.0)
        self._hov_anim.start()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hov_anim.stop()
        self._hov_anim.setStartValue(self._hover)
        self._hov_anim.setEndValue(0.0)
        self._hov_anim.start()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._ripple_pos = event.position()
            self._ripple_active = True
            self._rip_anim.stop()
            self._rip_anim.setStartValue(0.0)
            self._rip_anim.setEndValue(1.0)
            self._rip_anim.start()
            self.selected.emit(self.session_id)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        r = 12.0

        clip = QPainterPath()
        clip.addRoundedRect(rect, r, r)
        painter.setClipPath(clip)

        light = is_light_theme()

        # Arka plan (aktifte yumuşak gök-lavanta, pasifte temiz kart + akıcı hover parlaması)
        painter.setPen(Qt.PenStyle.NoPen)
        if light:
            if self._active:
                bg = QLinearGradient(0.0, 0.0, w, h)
                bg.setColorAt(0.0, QColor(235, 241, 255))
                bg.setColorAt(1.0, QColor(239, 236, 255))
                painter.setBrush(bg)
            else:
                v = int(255 - 8 * self._hover)
                painter.setBrush(QColor(v, min(255, v + 2), 255))
            painter.drawRoundedRect(rect, r, r)
        else:
            if self._active:
                bg = QLinearGradient(0.0, 0.0, w, h)
                bg.setColorAt(0.0, QColor(42, 57, 86, int(215 + 25 * self._hover)))
                bg.setColorAt(1.0, QColor(49, 53, 89, int(215 + 25 * self._hover)))
                painter.setBrush(bg)
            else:
                r_c = int(26 + 10 * self._hover)
                g_c = int(33 + 12 * self._hover)
                b_c = int(48 + 18 * self._hover)
                painter.setBrush(QColor(r_c, g_c, b_c, 235))
            painter.drawRoundedRect(rect, r, r)

        # Hover üst cam parlama
        if self._hover > 0.005:
            sheen = QLinearGradient(0.0, 0.0, 0.0, h * 0.6)
            s_col = QColor(91, 124, 250, int(14 * self._hover)) if light else QColor(225, 236, 255, int(18 * self._hover))
            sheen.setColorAt(0.0, s_col)
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setBrush(sheen)
            painter.drawRect(rect)

        # Tıklama dalgası
        if self._ripple_active and self._ripple > 0.0:
            rad = max(10.0, math.hypot(w, h) * 0.85 * self._ripple)
            alpha = int((1.0 - self._ripple) * (50 if light else 65))
            r_rgb = (91, 124, 250) if light else (196, 214, 255)
            rg = QRadialGradient(self._ripple_pos, rad)
            rg.setColorAt(0.0, QColor(*r_rgb, alpha))
            rg.setColorAt(1.0, QColor(*r_rgb, 0))
            painter.setBrush(rg)
            painter.drawEllipse(self._ripple_pos, rad, rad)

        # Çerçeve
        if light:
            pen_col = (
                QColor(91, 124, 250, int(105 + 45 * self._hover))
                if self._active
                else QColor(100, 116, 139, int(38 + 55 * self._hover))
            )
        else:
            pen_col = (
                QColor(147, 197, 253, int(95 + 45 * self._hover))
                if self._active
                else QColor(180, 198, 255, int(20 + 62 * self._hover))
            )
        painter.setPen(QPen(pen_col, 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, r, r)

        # Aktif sohbet veya hover için temiz yüzen sol dikey aksan çubuğu
        accent_strength = 1.0 if self._active else self._hover * 0.55
        if accent_strength > 0.02:
            bar_h = 22.0 if self._active else (14.0 + 6.0 * self._hover)
            bar_rect = QRectF(5.0, (h - bar_h) / 2.0, 3.2, bar_h)
            ag = QLinearGradient(0.0, bar_rect.top(), 0.0, bar_rect.bottom())
            if light:
                ag.setColorAt(0.0, QColor(85, 116, 238, int(235 * accent_strength)))
                ag.setColorAt(1.0, QColor(139, 117, 235, int(235 * accent_strength)))
            else:
                ag.setColorAt(0.0, QColor(136, 201, 249, int(235 * accent_strength)))
                ag.setColorAt(1.0, QColor(165, 180, 252, int(235 * accent_strength)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ag)
            painter.drawRoundedRect(bar_rect, 1.6, 1.6)
