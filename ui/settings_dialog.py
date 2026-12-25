"""Ayarlar penceresi (API anahtarları gizli, tema seçimi, ElevenLabs/Edge TTS) ve başlangıç API kurtarma penceresi."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from core.ai_engine import GeminiAssistantEngine
from core.audio_input import list_microphones
from core.config import (
    APP_VERSION,
    AVAILABLE_MODELS,
    AVAILABLE_VOICES,
    DEFAULT_ELEVENLABS_VOICES,
    DEFAULT_MODEL,
    ELEVENLABS_MODELS,
    SPEECH_RATES,
    THEME_MODES,
    TTS_PROVIDERS,
    AppConfig,
)
from core.screen_capture import list_monitors
from core.tts_engine import TTSSynthesizerThread, fetch_elevenlabs_voices
from ui.styles import apply_windows_titlebar_theme, theme_color
from ui.widgets import SoftButton


class _ApiTestThread(QThread):
    finished_result = Signal(bool, str)

    def __init__(self, api_key: str, model: str, parent=None) -> None:
        super().__init__(parent)
        self.api_key = api_key
        self.model = model

    def run(self) -> None:
        engine = GeminiAssistantEngine(self.api_key, self.model)
        ok, msg = engine.test_connection()
        self.finished_result.emit(ok, msg)


class _ElevenLabsVoicesThread(QThread):
    finished_result = Signal(bool, list, str)

    def __init__(self, api_key: str, parent=None) -> None:
        super().__init__(parent)
        self.api_key = api_key

    def run(self) -> None:
        ok, voices, msg = fetch_elevenlabs_voices(self.api_key)
        self.finished_result.emit(ok, voices, msg)


class ApiKeyRecoveryDialog(QDialog):
    """Yalnızca başlangıçta veya çalışma anında API anahtarı hatası oluştuğunda açılan kurtarma penceresi."""

    def __init__(
        self,
        config: AppConfig,
        issue_message: str,
        require_gemini: bool = True,
        require_elevenlabs: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.require_gemini = require_gemini
        self.require_elevenlabs = require_elevenlabs
        self.setWindowTitle("API Anahtarı Güncelleme Gerekli")
        self.setMinimumWidth(520)
        self._build_ui(issue_message)

    def _build_ui(self, issue_message: str) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)

        title = QLabel("🔑 API Anahtarınızı Güncelleyin")
        title.setObjectName("TitleMedium")
        layout.addWidget(title)

        warn_box = QFrame()
        warn_box.setObjectName("DiagnosticCard")
        w_l = QVBoxLayout(warn_box)
        w_l.setContentsMargins(14, 10, 14, 10)
        warn_lbl = QLabel(issue_message)
        warn_lbl.setWordWrap(True)
        warn_lbl.setStyleSheet(f"color: {theme_color('warn_text')}; font-size: 12.5px;")
        w_l.addWidget(warn_lbl)
        layout.addWidget(warn_box)

        form = QFormLayout()
        form.setSpacing(10)

        self.gemini_input: QLineEdit | None = None
        if self.require_gemini:
            g_row = QHBoxLayout()
            self.gemini_input = QLineEdit()
            self.gemini_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.gemini_input.setPlaceholderText("Yeni Google Gemini API anahtarınız (AIza... veya AQ....)")
            g_vis = SoftButton("Göster", corner_radius=10.0)
            g_vis.setFixedWidth(68)
            g_vis.clicked.connect(lambda: self._toggle_vis(self.gemini_input, g_vis))
            g_row.addWidget(self.gemini_input, 1)
            g_row.addWidget(g_vis)
            form.addRow("Gemini API Anahtarı:", g_row)

            g_link = QLabel(
                "<a style='color:" + theme_color("accent_link") + ";' href='https://aistudio.google.com/apikey'>"
                "Google AI Studio'dan yeni Gemini anahtarı al</a>"
            )
            g_link.setOpenExternalLinks(True)
            form.addRow("", g_link)

        self.el_input: QLineEdit | None = None
        if self.require_elevenlabs:
            e_row = QHBoxLayout()
            self.el_input = QLineEdit()
            self.el_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.el_input.setPlaceholderText("Yeni ElevenLabs API anahtarınız (sk_...)")
            e_vis = SoftButton("Göster", corner_radius=10.0)
            e_vis.setFixedWidth(68)
            e_vis.clicked.connect(lambda: self._toggle_vis(self.el_input, e_vis))
            e_row.addWidget(self.el_input, 1)
            e_row.addWidget(e_vis)
            form.addRow("ElevenLabs API Key:", e_row)

            e_link = QLabel(
                "<a style='color:" + theme_color("accent_link") + ";' href='https://elevenlabs.io/app/settings/api-keys'>"
                "ElevenLabs Panelinden yeni anahtar al</a>"
            )
            e_link.setOpenExternalLinks(True)
            form.addRow("", e_link)

        layout.addLayout(form)

        self.status_lbl = QLabel("Yeni anahtarınız yerel .env dosyasına güvenli olarak kaydedilir.")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setObjectName("MutedText")
        layout.addWidget(self.status_lbl)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        later_btn = SoftButton("Şimdilik Geç", corner_radius=12.0)
        later_btn.clicked.connect(self.reject)
        save_btn = SoftButton("Kaydet ve Devam Et", corner_radius=13.0)
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(later_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

    @staticmethod
    def _toggle_vis(field: QLineEdit | None, btn: SoftButton) -> None:
        if field is None:
            return
        if field.echoMode() == QLineEdit.EchoMode.Password:
            field.setEchoMode(QLineEdit.EchoMode.Normal)
            btn.setText("Gizle")
        else:
            field.setEchoMode(QLineEdit.EchoMode.Password)
            btn.setText("Göster")

    def _save(self) -> None:
        saved_any = False
        if self.gemini_input is not None:
            key = self.gemini_input.text().strip()
            if key:
                self.config.save_api_key(key)
                saved_any = True
        if self.el_input is not None:
            el_key = self.el_input.text().strip()
            if el_key:
                self.config.save_elevenlabs_api_key(el_key)
                saved_any = True

        if not saved_any:
            self.status_lbl.setStyleSheet(f"color: {theme_color('err_text')}; font-size: 12px;")
            self.status_lbl.setText("Lütfen en az bir geçerli API anahtarı girin.")
            return
        self.accept()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_windows_titlebar_theme(self)


class _WrapCheckBox(QWidget):
    """Metni gerektiğinde alt satıra sarabilen, kart genişliğini asla taşırmayan onay kutusu."""

    def __init__(self, text: str, checked: bool = False, tooltip: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 1, 0, 1)
        row.setSpacing(8)

        self._cb = QCheckBox()
        self._cb.setChecked(checked)
        self._cb.setFixedWidth(20)
        self._cb.setCursor(Qt.CursorShape.PointingHandCursor)

        self._lbl = QLabel(text)
        self._lbl.setWordWrap(True)
        self._lbl.setMinimumWidth(0)
        self._lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lbl.mousePressEvent = self._on_label_click  # type: ignore[method-assign]

        row.addWidget(self._cb, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self._lbl, 1)

        if tooltip:
            self.setToolTip(tooltip)

    def _on_label_click(self, _event) -> None:
        self._cb.toggle()

    def isChecked(self) -> bool:
        return self._cb.isChecked()

    def setChecked(self, state: bool) -> None:
        self._cb.setChecked(state)

    def setToolTip(self, tip: str) -> None:
        super().setToolTip(tip)
        self._cb.setToolTip(tip)
        self._lbl.setToolTip(tip)


class SettingsDialog(QDialog):
    """Kullanıcı tercihlerini düzenleme penceresi (API anahtarları güvenlik için gizlidir)."""

    def __init__(self, config: AppConfig, parent=None) -> None:
        super().__init__(parent)
        self.config = config
        self._test_thread: _ApiTestThread | None = None
        self._el_voices_thread: _ElevenLabsVoicesThread | None = None
        self._preview_tts_thread: TTSSynthesizerThread | None = None

        self._preview_audio = QAudioOutput(self)
        self._preview_audio.setVolume(self.config.tts_volume)
        self._preview_player = QMediaPlayer(self)
        self._preview_player.setAudioOutput(self._preview_audio)

        self.setWindowTitle("Asistan Ayarları")
        self.setMinimumSize(640, 560)
        self.resize(690, 680)
        self._build_ui()

    @staticmethod
    def _configure_combo(combo: QComboBox) -> QComboBox:
        """Açılır listelerin pencere genişliğini taşırmadan esnek sığmasını sağlar."""
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(8)
        combo.setMinimumWidth(0)
        combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        return combo

    @staticmethod
    def _new_form(parent: QWidget | None = None) -> QFormLayout:
        form = QFormLayout(parent) if parent is not None else QFormLayout()
        form.setSpacing(10)
        form.setHorizontalSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        return form

    @staticmethod
    def _add_form_row(form: QFormLayout, label_text: str, field) -> None:
        """Tüm kartlarda etiket sütununu aynı dikey hizada tutar ve taşmayı önler."""
        lbl = QLabel(label_text)
        lbl.setFixedWidth(140)
        lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.addRow(lbl, field)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        hdr_row = QHBoxLayout()
        title = QLabel("⚙ Asistan Ayarları")
        title.setObjectName("TitleMedium")
        ver_pill = QLabel(f"v{APP_VERSION}")
        ver_pill.setObjectName("VersionBadge")
        hdr_row.addWidget(title)
        hdr_row.addStretch()
        hdr_row.addWidget(ver_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(hdr_row)

        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setObjectName("ChatViewport")
        content = QWidget()
        content.setObjectName("ChatCanvas")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(2, 4, 12, 8)
        layout.setSpacing(14)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        # --------------------------------------------------------------
        # 1) Görünüm ve Tema Kartı
        # --------------------------------------------------------------
        theme_card = QFrame()
        theme_card.setObjectName("Card")
        theme_layout = QVBoxLayout(theme_card)
        theme_layout.setContentsMargins(16, 14, 16, 14)
        theme_layout.setSpacing(10)

        theme_hdr = QLabel("🎨 GÖRÜNÜM VE TEMA")
        theme_hdr.setObjectName("SectionLabel")
        theme_layout.addWidget(theme_hdr)

        theme_form = self._new_form()
        self.theme_combo = self._configure_combo(QComboBox())
        for tid, tlabel in THEME_MODES:
            self.theme_combo.addItem(tlabel, tid)
        t_idx = self.theme_combo.findData(self.config.theme)
        if t_idx >= 0:
            self.theme_combo.setCurrentIndex(t_idx)
        self._add_form_row(theme_form, "Tema Modu:", self.theme_combo)
        theme_layout.addLayout(theme_form)
        layout.addWidget(theme_card)

        # --------------------------------------------------------------
        # 2) Yapay Zeka (Gemini) Kartı — API anahtarı gizli
        # --------------------------------------------------------------
        ai_card = QFrame()
        ai_card.setObjectName("Card")
        ai_layout = QVBoxLayout(ai_card)
        ai_layout.setContentsMargins(16, 14, 16, 14)
        ai_layout.setSpacing(10)

        ai_hdr = QLabel("✨ YAPAY ZEKA (GEMINI)")
        ai_hdr.setObjectName("SectionLabel")
        ai_layout.addWidget(ai_hdr)

        ai_form = self._new_form()

        model_row = QHBoxLayout()
        model_row.setSpacing(8)
        self.model_combo = self._configure_combo(QComboBox())
        for model_id, label in AVAILABLE_MODELS:
            self.model_combo.addItem(label, model_id)
        m_idx = self.model_combo.findData(self.config.model)
        if m_idx >= 0:
            self.model_combo.setCurrentIndex(m_idx)

        self.test_btn = SoftButton("Test Et", corner_radius=10.0)
        self.test_btn.setToolTip("Gemini API bağlantısını doğrula")
        self.test_btn.setFixedWidth(92)
        self.test_btn.clicked.connect(self._test_api)
        model_row.addWidget(self.model_combo, 1)
        model_row.addWidget(self.test_btn)
        self._add_form_row(ai_form, "Yapay Zeka Modeli:", model_row)

        self.test_status = QLabel("")
        self.test_status.setWordWrap(True)
        self.test_status.setObjectName("MutedText")
        self.test_status.hide()

        ai_layout.addLayout(ai_form)
        ai_layout.addWidget(self.test_status)
        layout.addWidget(ai_card)

        # --------------------------------------------------------------
        # 3) Ses ve ElevenLabs Ayarları Kartı — API anahtarı gizli
        # --------------------------------------------------------------
        tts_card = QFrame()
        tts_card.setObjectName("Card")
        tts_layout = QVBoxLayout(tts_card)
        tts_layout.setContentsMargins(16, 14, 16, 14)
        tts_layout.setSpacing(10)

        tts_hdr = QLabel("🔊 SES VE ELEVENLABS AYARLARI")
        tts_hdr.setObjectName("SectionLabel")
        tts_layout.addWidget(tts_hdr)

        prov_form = self._new_form()
        self.provider_combo = self._configure_combo(QComboBox())
        for pid, label in TTS_PROVIDERS:
            self.provider_combo.addItem(label, pid)
        p_idx = self.provider_combo.findData(self.config.tts_provider)
        if p_idx >= 0:
            self.provider_combo.setCurrentIndex(p_idx)
        self.provider_combo.currentIndexChanged.connect(self._sync_tts_provider_ui)
        self._add_form_row(prov_form, "Ses Motoru:", self.provider_combo)
        tts_layout.addLayout(prov_form)

        # 3a) Microsoft Edge TTS Alt Paneli
        self.edge_panel = QWidget()
        edge_form = self._new_form(self.edge_panel)
        edge_form.setContentsMargins(0, 2, 0, 2)

        self.voice_combo = self._configure_combo(QComboBox())
        for voice_id, label in AVAILABLE_VOICES:
            self.voice_combo.addItem(label, voice_id)
        v_idx = self.voice_combo.findData(self.config.tts_voice)
        if v_idx >= 0:
            self.voice_combo.setCurrentIndex(v_idx)
        self._add_form_row(edge_form, "Türkçe Ses Tonu:", self.voice_combo)

        self.rate_combo = self._configure_combo(QComboBox())
        for rate_val, label in SPEECH_RATES:
            self.rate_combo.addItem(label, rate_val)
        r_idx = self.rate_combo.findData(self.config.tts_rate)
        if r_idx >= 0:
            self.rate_combo.setCurrentIndex(r_idx)
        self._add_form_row(edge_form, "Konuşma Hızı:", self.rate_combo)
        tts_layout.addWidget(self.edge_panel)

        # 3b) ElevenLabs Alt Paneli (API anahtarı alanı gizli; kayıtlı anahtarla çalışır)
        self.el_panel = QWidget()
        el_form = self._new_form(self.el_panel)
        el_form.setContentsMargins(0, 2, 0, 2)

        el_voice_row = QHBoxLayout()
        el_voice_row.setSpacing(8)
        self.el_voice_combo = self._configure_combo(QComboBox())
        for vid, vlabel in DEFAULT_ELEVENLABS_VOICES:
            self.el_voice_combo.addItem(vlabel, vid)
        if self.config.elevenlabs_voice_id and self.el_voice_combo.findData(self.config.elevenlabs_voice_id) < 0:
            clean_saved = re.sub(r"(?:\s*\(Kayıtlı\))+$", "", self.config.elevenlabs_voice_name or "").strip()
            saved_label = clean_saved or self.config.elevenlabs_voice_id
            self.el_voice_combo.insertItem(0, f"{saved_label} (Kayıtlı)", self.config.elevenlabs_voice_id)
        elv_idx = self.el_voice_combo.findData(self.config.elevenlabs_voice_id)
        if elv_idx >= 0:
            self.el_voice_combo.setCurrentIndex(elv_idx)
        self.el_voice_combo.currentIndexChanged.connect(self._on_el_voice_selected)

        self.el_fetch_btn = SoftButton("🔄 Sesleri Getir", corner_radius=10.0)
        self.el_fetch_btn.setFixedWidth(134)
        self.el_fetch_btn.clicked.connect(self._fetch_elevenlabs_voices)
        el_voice_row.addWidget(self.el_voice_combo, 1)
        el_voice_row.addWidget(self.el_fetch_btn)
        self._add_form_row(el_form, "ElevenLabs Sesi:", el_voice_row)

        self.el_voice_id_input = QLineEdit(self.config.elevenlabs_voice_id)
        self.el_voice_id_input.setMinimumWidth(0)
        self.el_voice_id_input.setPlaceholderText("Örn: EXAVITQu4vr4xnSDxMaL (özel Voice ID)")
        self._add_form_row(el_form, "Voice ID:", self.el_voice_id_input)

        self.el_model_combo = self._configure_combo(QComboBox())
        for mid, mlabel in ELEVENLABS_MODELS:
            self.el_model_combo.addItem(mlabel, mid)
        elm_idx = self.el_model_combo.findData(self.config.elevenlabs_model)
        if elm_idx >= 0:
            self.el_model_combo.setCurrentIndex(elm_idx)
        self._add_form_row(el_form, "ElevenLabs Modeli:", self.el_model_combo)

        self.el_status_lbl = QLabel("")
        self.el_status_lbl.setWordWrap(True)
        self.el_status_lbl.setObjectName("MutedText")
        self.el_status_lbl.hide()

        tts_layout.addWidget(self.el_panel)
        tts_layout.addWidget(self.el_status_lbl)

        # Ortak ses düzeyi ve canlı ses testi
        vol_form = self._new_form()
        vol_row = QHBoxLayout()
        vol_row.setSpacing(8)
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(10, 100)
        self.vol_slider.setValue(int(self.config.tts_volume * 100))
        self.vol_label = QLabel(f"%{self.vol_slider.value()}")
        self.vol_label.setFixedWidth(38)
        self.vol_slider.valueChanged.connect(lambda v: self.vol_label.setText(f"%{v}"))
        self.preview_voice_btn = SoftButton("🔊 Sesi Test Et", corner_radius=11.0)
        self.preview_voice_btn.setFixedWidth(134)
        self.preview_voice_btn.clicked.connect(self._preview_current_voice)
        vol_row.addWidget(self.vol_slider, 1)
        vol_row.addWidget(self.vol_label)
        vol_row.addWidget(self.preview_voice_btn)
        self._add_form_row(vol_form, "Ses Düzeyi:", vol_row)

        self.preview_status_lbl = QLabel("")
        self.preview_status_lbl.setWordWrap(True)
        self.preview_status_lbl.setObjectName("MutedText")
        self.preview_status_lbl.hide()
        tts_layout.addLayout(vol_form)
        tts_layout.addWidget(self.preview_status_lbl)

        layout.addWidget(tts_card)

        # --------------------------------------------------------------
        # 4) Mikrofon, Ekran ve İzinler Kartı
        # --------------------------------------------------------------
        dev_card = QFrame()
        dev_card.setObjectName("Card")
        dev_layout = QVBoxLayout(dev_card)
        dev_layout.setContentsMargins(16, 14, 16, 14)
        dev_layout.setSpacing(10)

        dev_hdr = QLabel("🎛 MİKROFON, EKRAN VE İZİNLER")
        dev_hdr.setObjectName("SectionLabel")
        dev_layout.addWidget(dev_hdr)

        dev_form = self._new_form()

        self.mic_combo = self._configure_combo(QComboBox())
        self.mic_combo.addItem("Sistem Varsayılan Mikrofonu", None)
        for mic in list_microphones():
            self.mic_combo.addItem(mic["name"], mic["index"])
        mic_idx = self.mic_combo.findData(self.config.mic_device_index)
        if mic_idx >= 0:
            self.mic_combo.setCurrentIndex(mic_idx)
        self._add_form_row(dev_form, "Mikrofon:", self.mic_combo)

        sil_row = QHBoxLayout()
        sil_row.setSpacing(8)
        self.silence_slider = QSlider(Qt.Orientation.Horizontal)
        self.silence_slider.setRange(10, 35)
        self.silence_slider.setValue(int(round(self.config.auto_stop_silence_sec * 10)))
        self.silence_label = QLabel(f"{self.silence_slider.value() / 10:.1f} sn")
        self.silence_label.setFixedWidth(44)
        self.silence_slider.valueChanged.connect(lambda v: self.silence_label.setText(f"{v / 10:.1f} sn"))
        sil_row.addWidget(self.silence_slider, 1)
        sil_row.addWidget(self.silence_label)
        self._add_form_row(dev_form, "Sessizlik Bekleme:", sil_row)

        self.monitor_combo = self._configure_combo(QComboBox())
        for mon in list_monitors():
            self.monitor_combo.addItem(mon["label"], mon["index"])
        mon_idx = self.monitor_combo.findData(self.config.monitor_index)
        if mon_idx >= 0:
            self.monitor_combo.setCurrentIndex(mon_idx)
        self._add_form_row(dev_form, "Yakalanacak Ekran:", self.monitor_combo)
        dev_layout.addLayout(dev_form)

        self.tts_enabled_cb = _WrapCheckBox(
            "Asistan yanıtlarını otomatik sesli oku",
            checked=self.config.tts_enabled,
        )
        dev_layout.addWidget(self.tts_enabled_cb)

        self.mic_perm_cb = _WrapCheckBox(
            "🎤 Mikrofon izni açık (sesli soru sorabilme)",
            checked=self.config.mic_permission_granted,
        )
        dev_layout.addWidget(self.mic_perm_cb)

        self.screen_perm_cb = _WrapCheckBox(
            "🖥 Ekran erişim izni açık (ekran görüntüsü analizi)",
            checked=self.config.screen_permission_granted,
        )
        dev_layout.addWidget(self.screen_perm_cb)

        self.action_perm_cb = _WrapCheckBox(
            "🗂 Dosya ve işlem izni açık (klasör, ayar, uygulama açma)",
            checked=self.config.action_permission_granted,
            tooltip="Ayarlar, kurulu uygulamalar, siteler açma ve klasör/dosya oluşturma-taşıma işlemlerine izin verir.",
        )
        dev_layout.addWidget(self.action_perm_cb)

        self.hide_on_cap_cb = _WrapCheckBox(
            "Ekran görüntüsü alırken asistan penceresini anlık gizle",
            checked=self.config.hide_window_on_capture,
            tooltip="Arka plandaki uygulamayı net yakalamak için pencereyi anlık gizler.",
        )
        dev_layout.addWidget(self.hide_on_cap_cb)

        self.startup_perm_cb = _WrapCheckBox(
            "Açılışta başlangıç izin ekranını göster",
            checked=self.config.show_permission_page_on_startup,
        )
        dev_layout.addWidget(self.startup_perm_cb)

        layout.addWidget(dev_card)
        layout.addStretch()

        # Alt sabit Kaydet / İptal satırı
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = SoftButton("İptal", corner_radius=12.0)
        cancel_btn.clicked.connect(self.reject)
        save_btn = SoftButton("Kaydet", corner_radius=13.0)
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self._save_and_close)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)

        self._sync_tts_provider_ui()

    def _sync_tts_provider_ui(self) -> None:
        provider = self.provider_combo.currentData() or "edge_tts"
        is_eleven = provider == "elevenlabs"
        self.edge_panel.setVisible(not is_eleven)
        self.el_panel.setVisible(is_eleven)
        if not is_eleven:
            self.el_status_lbl.hide()

    def _on_el_voice_selected(self) -> None:
        vid = self.el_voice_combo.currentData()
        if vid:
            self.el_voice_id_input.setText(str(vid))

    def _test_api(self) -> None:
        key = self.config.get_api_key()
        model = self.model_combo.currentData()
        if not key:
            dlg = ApiKeyRecoveryDialog(
                self.config,
                issue_message="Kayıtlı Gemini API anahtarı bulunamadı. Devam etmek için yeni anahtarınızı girin.",
                require_gemini=True,
                require_elevenlabs=False,
                parent=self,
            )
            if not dlg.exec():
                return
            key = self.config.get_api_key()

        self.test_btn.setEnabled(False)
        self.test_status.setStyleSheet(f"color: {theme_color('text_muted')}; font-size: 12px;")
        self.test_status.setText("Bağlantı test ediliyor...")
        self.test_status.show()
        self._test_thread = _ApiTestThread(key, model, self)
        self._test_thread.finished_result.connect(self._on_test_done)
        self._test_thread.start()

    def _on_test_done(self, ok: bool, msg: str) -> None:
        self.test_btn.setEnabled(True)
        color = theme_color("ok_text") if ok else theme_color("err_text")
        self.test_status.setStyleSheet(f"color: {color}; font-size: 12px;")
        self.test_status.setText(msg)
        self.test_status.show()

    def _fetch_elevenlabs_voices(self) -> None:
        el_key = self.config.get_elevenlabs_api_key()
        if not el_key:
            dlg = ApiKeyRecoveryDialog(
                self.config,
                issue_message="Kayıtlı ElevenLabs API anahtarı bulunamadı. Sesleri getirmek için anahtarınızı girin.",
                require_gemini=False,
                require_elevenlabs=True,
                parent=self,
            )
            if not dlg.exec():
                return
            el_key = self.config.get_elevenlabs_api_key()

        self.el_fetch_btn.setEnabled(False)
        self.el_status_lbl.setStyleSheet(f"color: {theme_color('text_muted')}; font-size: 12px;")
        self.el_status_lbl.setText("ElevenLabs sesleri getiriliyor...")
        self.el_status_lbl.show()
        self._el_voices_thread = _ElevenLabsVoicesThread(el_key, self)
        self._el_voices_thread.finished_result.connect(self._on_el_voices_loaded)
        self._el_voices_thread.start()

    def _on_el_voices_loaded(self, ok: bool, voices: list, msg: str) -> None:
        self.el_fetch_btn.setEnabled(True)
        color = theme_color("ok_text") if ok else theme_color("err_text")
        self.el_status_lbl.setStyleSheet(f"color: {color}; font-size: 12px;")
        self.el_status_lbl.setText(msg)
        self.el_status_lbl.show()
        if not ok or not voices:
            return

        current_id = self.el_voice_id_input.text().strip() or self.config.elevenlabs_voice_id
        self.el_voice_combo.blockSignals(True)
        self.el_voice_combo.clear()
        for v in voices:
            self.el_voice_combo.addItem(v["label"], v["voice_id"])
        idx = self.el_voice_combo.findData(current_id)
        if idx >= 0:
            self.el_voice_combo.setCurrentIndex(idx)
        else:
            self.el_voice_combo.setCurrentIndex(0)
            self.el_voice_id_input.setText(str(self.el_voice_combo.currentData() or ""))
        self.el_voice_combo.blockSignals(False)

    def _preview_current_voice(self) -> None:
        self._preview_player.stop()
        self._preview_player.setSource(QUrl())

        provider = self.provider_combo.currentData() or "edge_tts"
        el_key = self.config.get_elevenlabs_api_key()
        el_vid = self.el_voice_id_input.text().strip() or str(self.el_voice_combo.currentData() or "")
        el_model = self.el_model_combo.currentData() or "eleven_multilingual_v2"

        if provider == "elevenlabs" and not el_key:
            dlg = ApiKeyRecoveryDialog(
                self.config,
                issue_message="ElevenLabs ses testi için kayıtlı API anahtarı bulunamadı. Anahtarınızı girin.",
                require_gemini=False,
                require_elevenlabs=True,
                parent=self,
            )
            if not dlg.exec():
                return
            el_key = self.config.get_elevenlabs_api_key()

        self.preview_voice_btn.setEnabled(False)
        self.preview_status_lbl.setStyleSheet(f"color: {theme_color('accent_title')}; font-size: 12px;")
        self.preview_status_lbl.setText("Örnek Türkçe ses hazırlanıyor...")
        self.preview_status_lbl.show()

        self._preview_tts_thread = TTSSynthesizerThread(
            text="Merhaba, ben masaüstü sesli asistanınız. Yeni ses ayarınız hazır ve harika çalışıyor!",
            voice=self.voice_combo.currentData() or "tr-TR-EmelNeural",
            rate=self.rate_combo.currentData() or "+0%",
            provider=provider,
            elevenlabs_api_key=el_key,
            elevenlabs_voice_id=el_vid,
            elevenlabs_model=el_model,
            elevenlabs_stability=self.config.elevenlabs_stability,
            allow_fallback=False,
            parent=self,
        )
        self._preview_tts_thread.audio_ready.connect(self._on_preview_audio_ready)
        self._preview_tts_thread.error_occurred.connect(self._on_preview_audio_error)
        self._preview_tts_thread.start()

    def _on_preview_audio_ready(self, file_path: str) -> None:
        self.preview_voice_btn.setEnabled(True)
        self.preview_status_lbl.setStyleSheet(f"color: {theme_color('ok_text')}; font-size: 12px;")
        self.preview_status_lbl.setText("Örnek ses çalınıyor...")
        self.preview_status_lbl.show()
        self._preview_audio.setVolume(self.vol_slider.value() / 100.0)
        self._preview_player.setSource(QUrl.fromLocalFile(file_path))
        self._preview_player.play()

    def _on_preview_audio_error(self, err: str) -> None:
        self.preview_voice_btn.setEnabled(True)
        self.preview_status_lbl.setStyleSheet(f"color: {theme_color('err_text')}; font-size: 12px;")
        self.preview_status_lbl.setText(f"Ses testi başarısız: {err}")
        self.preview_status_lbl.show()

    def _save_and_close(self) -> None:
        self._preview_player.stop()
        self._preview_player.setSource(QUrl())

        self.config.theme = self.theme_combo.currentData() or "dark"
        self.config.model = self.model_combo.currentData() or DEFAULT_MODEL
        self.config.tts_provider = self.provider_combo.currentData() or "edge_tts"
        self.config.tts_voice = self.voice_combo.currentData() or "tr-TR-EmelNeural"
        self.config.tts_rate = self.rate_combo.currentData() or "+0%"
        self.config.tts_volume = self.vol_slider.value() / 100.0

        chosen_el_id = self.el_voice_id_input.text().strip() or str(self.el_voice_combo.currentData() or "")
        if chosen_el_id:
            self.config.elevenlabs_voice_id = chosen_el_id
        clean_name = re.sub(r"(?:\s*\(Kayıtlı\))+$", "", self.el_voice_combo.currentText() or "").strip()
        self.config.elevenlabs_voice_name = clean_name or chosen_el_id
        self.config.elevenlabs_model = self.el_model_combo.currentData() or "eleven_multilingual_v2"

        self.config.mic_device_index = self.mic_combo.currentData()
        self.config.auto_stop_silence_sec = self.silence_slider.value() / 10.0
        mon_idx = self.monitor_combo.currentData()
        if mon_idx is not None:
            self.config.monitor_index = mon_idx
        self.config.tts_enabled = self.tts_enabled_cb.isChecked()
        self.config.mic_permission_granted = self.mic_perm_cb.isChecked()
        self.config.screen_permission_granted = self.screen_perm_cb.isChecked()
        self.config.action_permission_granted = self.action_perm_cb.isChecked()
        self.config.hide_window_on_capture = self.hide_on_cap_cb.isChecked()
        self.config.show_permission_page_on_startup = self.startup_perm_cb.isChecked()
        self.config.save()
        self.accept()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_windows_titlebar_theme(self)

    def closeEvent(self, event) -> None:
        self._preview_player.stop()
        self._preview_player.setSource(QUrl())
        if self._preview_tts_thread and self._preview_tts_thread.isRunning():
            self._preview_tts_thread.wait(1200)
        if self._el_voices_thread and self._el_voices_thread.isRunning():
            self._el_voices_thread.wait(1200)
        super().closeEvent(event)
