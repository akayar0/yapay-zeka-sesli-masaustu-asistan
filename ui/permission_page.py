"""Uygulama açılışında mikrofon, ekran erişimi ve Gemini API anahtarı izin/kurulum sayfası."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.audio_input import list_microphones, test_microphone
from core.config import AppConfig
from core.desktop_actions import get_desktop_path
from core.screen_capture import capture_screen, list_monitors
from ui.widgets import SoftButton


class PermissionPage(QWidget):
    """Açılışta mikrofon, ekran ve dosya/işlem izni isteyen kurulum ekranı."""

    continue_requested = Signal(bool, bool, bool)  # (mic_granted, screen_granted, action_granted)

    def __init__(self, config: AppConfig, parent=None) -> None:
        super().__init__(parent)
        self.config = config
        self._mic_granted = config.mic_permission_granted
        self._screen_granted = config.screen_permission_granted
        self._action_granted = config.action_permission_granted
        self._build_ui()
        self.refresh_state()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.viewport().setObjectName("PermissionViewport")
        outer.addWidget(scroll)

        wrapper = QWidget()
        wrapper.setObjectName("PermissionCanvas")
        scroll.setWidget(wrapper)
        wrapper_layout = QVBoxLayout(wrapper)
        wrapper_layout.setContentsMargins(36, 28, 36, 28)
        wrapper_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        container = QWidget()
        container.setMaximumWidth(860)
        root = QVBoxLayout(container)
        root.setSpacing(18)
        wrapper_layout.addWidget(container)

        # Başlık
        header = QVBoxLayout()
        header.setSpacing(6)
        badge = QLabel("⚡ MASAÜSTÜ YAPAY ZEKA SESLİ ASİSTAN")
        badge.setStyleSheet("color: #60A5FA; font-size: 11px; font-weight: 700; letter-spacing: 1px;")
        title = QLabel("Başlamadan Önce İzinleri Ayarlayın")
        title.setObjectName("TitleLarge")
        subtitle = QLabel(
            "Asistanın sizi sesli dinleyebilmesi ve ekranınızı görerek adım adım rehberlik edebilmesi için "
            "aşağıdaki izinleri verebilirsiniz. İsterseniz izin vermeden sadece yazarak da devam edebilirsiniz."
        )
        subtitle.setWordWrap(True)
        subtitle.setObjectName("MutedText")
        header.addWidget(badge)
        header.addWidget(title)
        header.addWidget(subtitle)
        root.addLayout(header)

        # İki izin kartı yan yana
        cards_row = QHBoxLayout()
        cards_row.setSpacing(16)

        # 1) Mikrofon İzin Kartı
        self.mic_card = QFrame()
        self.mic_card.setObjectName("PermissionCard")
        self.mic_card.setProperty("granted", "false")
        mic_layout = QVBoxLayout(self.mic_card)
        mic_layout.setContentsMargins(18, 16, 18, 16)
        mic_layout.setSpacing(10)

        mic_top = QHBoxLayout()
        mic_title = QLabel("🎤 Mikrofon İzni")
        mic_title.setObjectName("TitleMedium")
        self.mic_badge = QLabel("İzin Bekleniyor")
        self.mic_badge.setObjectName("BadgeNeutral")
        mic_top.addWidget(mic_title)
        mic_top.addStretch()
        mic_top.addWidget(self.mic_badge)
        mic_layout.addLayout(mic_top)

        mic_desc = QLabel(
            "Sorularınızı sesli olarak sorabilmeniz için mikrofonunuz yalnızca siz 'Konuş' butonuna bastığınızda dinlenir."
        )
        mic_desc.setWordWrap(True)
        mic_desc.setObjectName("MutedText")
        mic_layout.addWidget(mic_desc)

        mic_lbl = QLabel("Mikrofon Aygıtı:")
        mic_lbl.setStyleSheet("font-size: 12px; color: #CBD5E1; font-weight: 600;")
        self.mic_combo = QComboBox()
        mic_layout.addWidget(mic_lbl)
        mic_layout.addWidget(self.mic_combo)

        self.mic_feedback = QLabel("Henüz test edilmedi.")
        self.mic_feedback.setWordWrap(True)
        self.mic_feedback.setObjectName("MutedText")
        mic_layout.addWidget(self.mic_feedback)

        mic_layout.addStretch()

        mic_btn_row = QHBoxLayout()
        self.mic_grant_btn = SoftButton("Mikrofon İznini Ver ve Test Et", corner_radius=13.0)
        self.mic_grant_btn.setObjectName("PrimaryButton")
        self.mic_grant_btn.clicked.connect(self._toggle_mic_permission)
        mic_btn_row.addWidget(self.mic_grant_btn)
        mic_layout.addLayout(mic_btn_row)

        cards_row.addWidget(self.mic_card, 1)

        # 2) Ekran Erişim İzin Kartı
        self.screen_card = QFrame()
        self.screen_card.setObjectName("PermissionCard")
        self.screen_card.setProperty("granted", "false")
        screen_layout = QVBoxLayout(self.screen_card)
        screen_layout.setContentsMargins(18, 16, 18, 16)
        screen_layout.setSpacing(10)

        scr_top = QHBoxLayout()
        scr_title = QLabel("🖥 Ekran Erişim İzni")
        scr_title.setObjectName("TitleMedium")
        self.screen_badge = QLabel("İzin Bekleniyor")
        self.screen_badge.setObjectName("BadgeNeutral")
        scr_top.addWidget(scr_title)
        scr_top.addStretch()
        scr_top.addWidget(self.screen_badge)
        screen_layout.addLayout(scr_top)

        scr_desc = QLabel(
            "Ekrandaki pencere ve ayarları görüp doğru adımları gösterebilmesi için yalnızca soru sorduğunuz anda ekran görüntüsü alınır."
        )
        scr_desc.setWordWrap(True)
        scr_desc.setObjectName("MutedText")
        screen_layout.addWidget(scr_desc)

        mon_lbl = QLabel("Yakalanacak Ekran:")
        mon_lbl.setStyleSheet("font-size: 12px; color: #CBD5E1; font-weight: 600;")
        self.monitor_combo = QComboBox()
        screen_layout.addWidget(mon_lbl)
        screen_layout.addWidget(self.monitor_combo)

        self.screen_preview = QLabel("İzin verildiğinde küçük ekran önizlemesi burada görünür.")
        self.screen_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.screen_preview.setMinimumHeight(105)
        self.screen_preview.setMaximumHeight(125)
        self.screen_preview.setWordWrap(True)
        self.screen_preview.setStyleSheet(
            "background-color: #0B1018; border: 1px dashed #2A3950; border-radius: 10px; color: #64748B; font-size: 11px; padding: 8px;"
        )
        screen_layout.addWidget(self.screen_preview)

        self.screen_feedback = QLabel("İzin verilmediğinde ekran görüntüsü asla yakalanmaz.")
        self.screen_feedback.setWordWrap(True)
        self.screen_feedback.setObjectName("MutedText")
        screen_layout.addWidget(self.screen_feedback)

        scr_btn_row = QHBoxLayout()
        self.screen_grant_btn = SoftButton("Ekran İznini Ver ve Önizle", corner_radius=13.0)
        self.screen_grant_btn.setObjectName("PrimaryButton")
        self.screen_grant_btn.clicked.connect(self._toggle_screen_permission)
        scr_btn_row.addWidget(self.screen_grant_btn)
        screen_layout.addLayout(scr_btn_row)

        cards_row.addWidget(self.screen_card, 1)
        root.addLayout(cards_row)

        # 3) Dosya ve Klasör İşlem İzni Kartı
        self.action_card = QFrame()
        self.action_card.setObjectName("PermissionCard")
        self.action_card.setProperty("granted", "false")
        action_layout = QVBoxLayout(self.action_card)
        action_layout.setContentsMargins(18, 14, 18, 14)
        action_layout.setSpacing(8)

        act_top = QHBoxLayout()
        act_title = QLabel("🗂 Dosya ve Klasör İşlem İzni (Otomatik Görevler)")
        act_title.setStyleSheet("font-size: 14.5px; font-weight: 700; color: #FFFFFF;")
        self.action_badge = QLabel("İzin Bekleniyor")
        self.action_badge.setObjectName("BadgeNeutral")
        act_top.addWidget(act_title)
        act_top.addStretch()
        act_top.addWidget(self.action_badge)
        action_layout.addLayout(act_top)

        act_row = QHBoxLayout()
        act_row.setSpacing(16)
        act_desc = QLabel(
            f"Sizin isteğinizle Masaüstü (<code>{get_desktop_path()}</code>), Belgeler, İndirilenler veya "
            "D: gibi güvenli konumlarda otomatik klasör/dosya oluşturabilir, ad değiştirebilir ve "
            "Disk Temizleme / Pil Raporu araçlarını açabilir. Kalıcı silme yapmaz ve Windows sistem dosyalarına dokunmaz."
        )
        act_desc.setWordWrap(True)
        act_desc.setTextFormat(Qt.TextFormat.RichText)
        act_desc.setObjectName("MutedText")

        self.action_grant_btn = SoftButton("İşlem İznini Ver", corner_radius=13.0)
        self.action_grant_btn.setObjectName("PrimaryButton")
        self.action_grant_btn.setMinimumWidth(170)
        self.action_grant_btn.clicked.connect(self._toggle_action_permission)

        act_row.addWidget(act_desc, 1)
        act_row.addWidget(self.action_grant_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        action_layout.addLayout(act_row)
        root.addWidget(self.action_card)

        # 4) Gemini API Anahtarı Kartı
        api_card = QFrame()
        api_card.setObjectName("Card")
        api_layout = QVBoxLayout(api_card)
        api_layout.setContentsMargins(18, 14, 18, 14)
        api_layout.setSpacing(8)

        api_top = QHBoxLayout()
        api_title = QLabel("🔑 Google Gemini API Anahtarı")
        api_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #FFFFFF;")
        self.api_status_badge = QLabel("Gerekli")
        self.api_status_badge.setObjectName("BadgeWarn")
        api_top.addWidget(api_title)
        api_top.addStretch()
        api_top.addWidget(self.api_status_badge)
        api_layout.addLayout(api_top)

        api_help = QLabel(
            "Ücretsiz Gemini API anahtarınızı "
            "<a style='color:#60A5FA;' href='https://aistudio.google.com/apikey'>Google AI Studio</a> "
            "üzerinden alıp buraya yapıştırabilirsiniz. Anahtar yerel <code>.env</code> dosyasına kaydedilir."
        )
        api_help.setOpenExternalLinks(True)
        api_help.setWordWrap(True)
        api_help.setObjectName("MutedText")
        api_layout.addWidget(api_help)

        api_input_row = QHBoxLayout()
        self.api_key_input = QLineEdit()
        self.api_key_input.setPlaceholderText("AIzaSy... veya AQ.... (Gemini / Vertex Express API anahtarı)")
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_toggle_vis_btn = SoftButton("Göster", corner_radius=11.0)
        self.api_toggle_vis_btn.setFixedWidth(74)
        self.api_toggle_vis_btn.clicked.connect(self._toggle_api_visibility)
        self.api_save_btn = SoftButton("Kaydet", corner_radius=12.0)
        self.api_save_btn.setObjectName("SuccessButton")
        self.api_save_btn.setFixedWidth(92)
        self.api_save_btn.clicked.connect(self._save_api_key)
        api_input_row.addWidget(self.api_key_input, 1)
        api_input_row.addWidget(self.api_toggle_vis_btn)
        api_input_row.addWidget(self.api_save_btn)
        api_layout.addLayout(api_input_row)
        root.addWidget(api_card)

        # Alt kontrol satırı
        footer = QHBoxLayout()
        self.show_startup_cb = QCheckBox("Her açılışta izin ekranını göster")
        self.show_startup_cb.setChecked(self.config.show_permission_page_on_startup)
        footer.addWidget(self.show_startup_cb)
        footer.addStretch()

        self.skip_btn = SoftButton("İzinsiz (Sadece Yazarak) Devam Et", corner_radius=12.0)
        self.skip_btn.clicked.connect(self._continue_text_only)

        self.start_btn = SoftButton("Asistanı Başlat  →", corner_radius=13.0)
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.setMinimumWidth(180)
        self.start_btn.clicked.connect(self._continue_with_selected)

        footer.addWidget(self.skip_btn)
        footer.addWidget(self.start_btn)
        root.addLayout(footer)

    def refresh_state(self) -> None:
        """Cihaz listelerini, kayıtlı API anahtarını ve izin rozetlerini günceller."""
        # Mikrofonlar
        self.mic_combo.clear()
        self.mic_combo.addItem("Sistem Varsayılan Mikrofonu", None)
        for mic in list_microphones():
            suffix = " (Varsayılan)" if mic["is_default"] else ""
            self.mic_combo.addItem(f"{mic['name']}{suffix}", mic["index"])
        if self.config.mic_device_index is not None:
            idx = self.mic_combo.findData(self.config.mic_device_index)
            if idx >= 0:
                self.mic_combo.setCurrentIndex(idx)

        # Monitörler
        self.monitor_combo.clear()
        monitors = list_monitors()
        for mon in monitors:
            self.monitor_combo.addItem(mon["label"], mon["index"])
        mon_idx = self.monitor_combo.findData(self.config.monitor_index)
        if mon_idx >= 0:
            self.monitor_combo.setCurrentIndex(mon_idx)

        # API Anahtarı
        saved_key = self.config.get_api_key()
        if saved_key:
            self.api_key_input.setText(saved_key)
            self.api_status_badge.setText("✓ Kayıtlı")
            self.api_status_badge.setObjectName("BadgeOk")
        else:
            self.api_status_badge.setText("Anahtar Girilmedi")
            self.api_status_badge.setObjectName("BadgeWarn")
        self._repolish(self.api_status_badge)

        self._mic_granted = self.config.mic_permission_granted
        self._screen_granted = self.config.screen_permission_granted
        self._action_granted = self.config.action_permission_granted
        self._update_card_styles()

    def _toggle_mic_permission(self) -> None:
        if self._mic_granted:
            self._mic_granted = False
            self.mic_feedback.setText("Mikrofon izni kapatıldı. İstediğiniz zaman tekrar açabilirsiniz.")
            self._update_card_styles()
            return

        selected_idx = self.mic_combo.currentData()
        ok, message = test_microphone(selected_idx)
        self.mic_feedback.setText(message)
        if ok:
            self._mic_granted = True
            self.config.mic_device_index = selected_idx
        else:
            self._mic_granted = False
        self._update_card_styles()

    def _toggle_screen_permission(self) -> None:
        if self._screen_granted:
            self._screen_granted = False
            self.screen_preview.setPixmap(QPixmap())
            self.screen_preview.setText("Ekran izni kapatıldı.")
            self.screen_feedback.setText("Ekran görüntüsü paylaşımı devre dışı.")
            self._update_card_styles()
            return

        mon_index = self.monitor_combo.currentData()
        if mon_index is None:
            mon_index = 1
        try:
            captured = capture_screen(permission_granted=True, monitor_index=mon_index)
            pix = QPixmap()
            if pix.loadFromData(captured.thumbnail_bytes):
                self.screen_preview.setPixmap(
                    pix.scaled(
                        320,
                        115,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            self._screen_granted = True
            self.config.monitor_index = mon_index
            self.screen_feedback.setText(
                f"Ekran yakalama doğrulandı ({captured.width}x{captured.height} — {captured.captured_at})."
            )
        except Exception as exc:
            self._screen_granted = False
            self.screen_feedback.setText(f"Ekran yakalanamadı: {exc}")

        self._update_card_styles()

    def _toggle_action_permission(self) -> None:
        self._action_granted = not self._action_granted
        self._update_card_styles()

    def _toggle_api_visibility(self) -> None:
        if self.api_key_input.echoMode() == QLineEdit.EchoMode.Password:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.api_toggle_vis_btn.setText("Gizle")
        else:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.api_toggle_vis_btn.setText("Göster")

    def _save_api_key(self) -> None:
        key = self.api_key_input.text().strip()
        if not key:
            self.api_status_badge.setText("Boş Olamaz")
            self.api_status_badge.setObjectName("BadgeErr")
            self._repolish(self.api_status_badge)
            return
        self.config.save_api_key(key)
        self.api_status_badge.setText("✓ Kaydedildi")
        self.api_status_badge.setObjectName("BadgeOk")
        self._repolish(self.api_status_badge)

    def _persist_inputs(self) -> None:
        key = self.api_key_input.text().strip()
        if key:
            self.config.save_api_key(key)
        self.config.mic_device_index = self.mic_combo.currentData()
        mon_idx = self.monitor_combo.currentData()
        if mon_idx is not None:
            self.config.monitor_index = mon_idx
        self.config.show_permission_page_on_startup = self.show_startup_cb.isChecked()
        self.config.save()

    def _continue_text_only(self) -> None:
        self._mic_granted = False
        self._screen_granted = False
        self._action_granted = False
        self._persist_inputs()
        self.continue_requested.emit(False, False, False)

    def _continue_with_selected(self) -> None:
        self._persist_inputs()
        self.continue_requested.emit(self._mic_granted, self._screen_granted, self._action_granted)

    def _update_card_styles(self) -> None:
        self.mic_card.setProperty("granted", "true" if self._mic_granted else "false")
        self.mic_badge.setText("İzin Verildi ✓" if self._mic_granted else "İzin Bekleniyor")
        self.mic_badge.setObjectName("BadgeOk" if self._mic_granted else "BadgeNeutral")
        self.mic_grant_btn.setText(
            "Mikrofon İznini Kaldır" if self._mic_granted else "Mikrofon İznini Ver ve Test Et"
        )
        self.mic_grant_btn.setObjectName("" if self._mic_granted else "PrimaryButton")

        self.screen_card.setProperty("granted", "true" if self._screen_granted else "false")
        self.screen_badge.setText("İzin Verildi ✓" if self._screen_granted else "İzin Bekleniyor")
        self.screen_badge.setObjectName("BadgeOk" if self._screen_granted else "BadgeNeutral")
        self.screen_grant_btn.setText(
            "Ekran İznini Kaldır" if self._screen_granted else "Ekran İznini Ver ve Önizle"
        )
        self.screen_grant_btn.setObjectName("" if self._screen_granted else "PrimaryButton")

        self.action_card.setProperty("granted", "true" if self._action_granted else "false")
        self.action_badge.setText("İzin Verildi ✓" if self._action_granted else "İzin Bekleniyor")
        self.action_badge.setObjectName("BadgeOk" if self._action_granted else "BadgeNeutral")
        self.action_grant_btn.setText(
            "İşlem İznini Kaldır" if self._action_granted else "İşlem İznini Ver"
        )
        self.action_grant_btn.setObjectName("" if self._action_granted else "PrimaryButton")

        for w in (
            self.mic_card,
            self.mic_badge,
            self.mic_grant_btn,
            self.screen_card,
            self.screen_badge,
            self.screen_grant_btn,
            self.action_card,
            self.action_badge,
            self.action_grant_btn,
        ):
            self._repolish(w)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()
