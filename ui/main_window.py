"""Ana uygulama penceresi: Modern animasyonlu cam tema, AI Küresi, canlı telemetri ve sohbet geçmişi."""

from __future__ import annotations

import os
import time
from typing import Optional

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QIcon, QKeyEvent, QKeySequence, QPixmap, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.ai_engine import AssistantResponse, GeminiAssistantEngine
from core.audio_input import VoiceRecorderThread, test_microphone
from core.chat_history import ChatHistoryStore, format_session_time
from core.config import APP_ICON_ICO, APP_ICON_PNG, APP_VERSION, AppConfig
from core.screen_capture import CapturedScreen, capture_screen
from core.system_info import get_live_sidebar_snapshot
from core.tts_engine import TTSSynthesizerThread, cleanup_tts_cache, fetch_elevenlabs_voices
from ui.permission_page import PermissionPage
from ui.settings_dialog import ApiKeyRecoveryDialog, SettingsDialog
from ui.styles import (
    apply_windows_titlebar_theme,
    get_stylesheet,
    is_light_theme,
    set_active_theme,
    theme_color,
)
from ui.widgets import (
    AIOrbWidget,
    AnimatedMicButton,
    AnimatedMuteButton,
    AssistantMessageWidget,
    AudioLevelVisualizer,
    AuroraHeaderFrame,
    HistorySessionItemWidget,
    LiveTelemetryWidget,
    SoftButton,
    ThemeIconButton,
    ThinkingBubbleWidget,
    UserMessageWidget,
    animate_fade_in,
)


class PromptInputBox(QPlainTextEdit):
    """Enter ile gönderen, Shift+Enter ile yeni satır ekleyen çok satırlı metin alanı."""

    submit_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("CapsuleInput")
        self.setPlaceholderText(
            "Sorunuzu yazın (Enter) veya 'Konuş' butonuna basıp sesli sorun..."
        )
        self.setFixedHeight(48)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                event.accept()
                self.submit_requested.emit()
                return
        super().keyPressEvent(event)


def _is_api_key_auth_error(error_text: str) -> bool:
    """Hata mesajının ağ kopmasından değil, geçersiz/eksik/reddedilmiş API anahtarından kaynaklandığını tespit eder."""
    low = (error_text or "").lower()
    network_hints = ("getaddrinfo", "connecterror", "readtimeout", "connectionerror", "503 unavailable", "server disconnected")
    if any(h in low for h in network_hints):
        return False
    auth_hints = (
        "api_key_invalid",
        "api key not valid",
        "invalid api key",
        "api anahtarı geçersiz",
        "401",
        "403",
        "permission_denied",
        "unauthenticated",
        "unauthorized",
        "expired",
        "not found",
        "404",
    )
    return any(h in low for h in auth_hints)


class StartupApiCheckThread(QThread):
    """Uygulama başlangıcında kayıtlı API anahtarlarını sessizce doğrular; sorun varsa bildirim üretir."""

    issue_detected = Signal(bool, bool, str)  # (need_gemini, need_elevenlabs, message)

    def __init__(self, config: AppConfig, parent=None) -> None:
        super().__init__(parent)
        self.config = config

    def run(self) -> None:
        need_gemini = False
        need_elevenlabs = False
        reasons: list[str] = []

        gemini_key = self.config.get_api_key()
        if not gemini_key:
            need_gemini = True
            reasons.append("• Google Gemini API anahtarı bulunamadı.")
        else:
            eng = GeminiAssistantEngine(gemini_key, self.config.model)
            ok, msg = eng.test_connection()
            if not ok and _is_api_key_auth_error(msg):
                need_gemini = True
                reasons.append(f"• Google Gemini API anahtarı doğrulanamadı ({msg[:140]}).")

        if self.config.tts_provider == "elevenlabs":
            el_key = self.config.get_elevenlabs_api_key()
            if not el_key:
                need_elevenlabs = True
                reasons.append("• ElevenLabs ses motoru seçili ancak ElevenLabs API anahtarı kayıtlı değil.")
            else:
                ok_el, _voices, msg_el = fetch_elevenlabs_voices(el_key)
                # Yalnızca 401/geçersiz anahtar durumunda uyar (kısıtlı anahtarda 403 voices izni olmayabilir)
                if not ok_el and ("401" in msg_el or "geçersiz" in msg_el.lower()):
                    need_elevenlabs = True
                    reasons.append(f"• ElevenLabs API anahtarı geçersiz görünüyor ({msg_el}).")

        if need_gemini or need_elevenlabs:
            self.issue_detected.emit(need_gemini, need_elevenlabs, "\n".join(reasons))


class AssistantQueryThread(QThread):
    """Yapay zeka sorgusunu ve sistem aracı çağrılarını arayüzü dondurmadan yürütür."""

    status_changed = Signal(str)
    response_ready = Signal(object)
    error_occurred = Signal(str)

    def __init__(
        self,
        engine: GeminiAssistantEngine,
        user_text: str,
        screenshot_bytes: Optional[bytes] = None,
        action_permission_granted: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.engine = engine
        self.user_text = user_text
        self.screenshot_bytes = screenshot_bytes
        self.action_permission_granted = action_permission_granted

    def run(self) -> None:
        try:
            response = self.engine.ask(
                user_text=self.user_text,
                screenshot_bytes=self.screenshot_bytes,
                action_permission_granted=self.action_permission_granted,
                on_status=lambda msg: self.status_changed.emit(msg),
            )
            self.response_ready.emit(response)
        except Exception as exc:
            self.error_occurred.emit(str(exc))


class MainWindow(QMainWindow):
    """Yapay Zeka Destekli Masaüstü Sesli Asistanı ana penceresi."""

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.config = config
        self.ai_engine = GeminiAssistantEngine(
            api_key=config.get_api_key(),
            model=config.model,
        )
        self.history_store = ChatHistoryStore()
        self._current_session_id: Optional[str] = None
        self._pending_session_id: Optional[str] = None

        self._recorder_thread: Optional[VoiceRecorderThread] = None
        self._query_thread: Optional[AssistantQueryThread] = None
        self._tts_thread: Optional[TTSSynthesizerThread] = None
        self._startup_api_thread: Optional[StartupApiCheckThread] = None
        self._thinking_bubble: Optional[ThinkingBubbleWidget] = None
        self._is_busy = False
        self._is_recording = False
        self._api_recovery_open = False

        set_active_theme(self.config.theme)

        # Sesli okuma (QMediaPlayer + QAudioOutput)
        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(self.config.tts_volume)
        self.media_player = QMediaPlayer(self)
        self.media_player.setAudioOutput(self.audio_output)
        self.media_player.playbackStateChanged.connect(self._on_playback_state_changed)

        self.setWindowTitle("Sesli AI Asistan")
        icon_path = APP_ICON_ICO if APP_ICON_ICO.exists() else APP_ICON_PNG
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.resize(1180, 770)
        self.setMinimumSize(900, 640)

        self._build_ui()
        self._setup_shortcuts()

        # Kenar çubuğu canlı telemetri zamanlayıcısı (4 saniyede bir hafif güncelleme)
        self._telemetry_timer = QTimer(self)
        self._telemetry_timer.setInterval(4000)
        self._telemetry_timer.timeout.connect(self._refresh_sidebar_telemetry)
        self._telemetry_timer.start()

        # Açılış sayfasını belirle (varsayılan: doğrudan ana sayfa)
        self._refresh_history_sidebar()
        if self.config.show_permission_page_on_startup:
            self.stack.setCurrentIndex(0)
        else:
            self.stack.setCurrentIndex(1)
            self._sync_permission_controls()
            self._refresh_sidebar_telemetry()
            if not self.ai_engine.is_configured():
                self._set_status(
                    "Gemini API anahtarı eksik — güncelleme penceresi açılıyor...",
                    mode="idle",
                )

        # Başlangıçta sessiz API anahtarı sağlık kontrolü (offscreen test ortamında ağa çıkma)
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QTimer.singleShot(450, self._run_startup_api_check)

    def _build_ui(self) -> None:
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        # Sayfa 0: Açılış İzin ve Kurulum Ekranı (isteğe bağlı)
        self.permission_page = PermissionPage(self.config, self)
        self.permission_page.continue_requested.connect(self._enter_assistant_workspace)
        self.stack.addWidget(self.permission_page)

        # Sayfa 1: Ana Asistan Çalışma Alanı
        workspace = QWidget()
        ws_layout = QHBoxLayout(workspace)
        ws_layout.setContentsMargins(0, 0, 0, 0)
        ws_layout.setSpacing(0)

        ws_layout.addWidget(self._build_sidebar())
        ws_layout.addWidget(self._build_main_panel(), 1)
        self.stack.addWidget(workspace)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(276)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(11)

        # Marka başlığı (özel uygulama ikonu + kompakt tema simgesi + AI rozeti)
        brand_row = QHBoxLayout()
        brand_row.setSpacing(6)
        if APP_ICON_PNG.exists():
            icon_lbl = QLabel()
            pix = QPixmap(str(APP_ICON_PNG)).scaled(
                30,
                30,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            icon_lbl.setPixmap(pix)
            brand_row.addWidget(icon_lbl)
            brand_row.addSpacing(2)
        self.brand_lbl = QLabel("Sesli AI Asistan")
        self.brand_lbl.setStyleSheet(
            f"font-size: 15px; font-weight: 700; color: {theme_color('text_primary')};"
        )
        self.theme_toggle_btn = ThemeIconButton(parent=sidebar)
        self.theme_toggle_btn.clicked.connect(self._toggle_theme)

        brand_pill = QLabel("AI")
        brand_pill.setObjectName("BrandPill")
        brand_pill.setFixedHeight(26)
        brand_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_row.addWidget(self.brand_lbl)
        brand_row.addStretch()
        brand_row.addWidget(self.theme_toggle_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        brand_row.addWidget(brand_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(brand_row)

        # İzinler bölümü
        perm_lbl = QLabel("AKTİF İZİNLER")
        perm_lbl.setObjectName("SectionLabel")
        layout.addWidget(perm_lbl)

        self.mic_perm_toggle = SoftButton("🎤 Mikrofon İzni: Kapalı", corner_radius=12.0)
        self.mic_perm_toggle.setObjectName("PillToggle")
        self.mic_perm_toggle.setCheckable(True)
        self.mic_perm_toggle.clicked.connect(self._on_sidebar_mic_toggle)
        layout.addWidget(self.mic_perm_toggle)

        self.screen_perm_toggle = SoftButton("🖥 Ekran İzni: Kapalı", corner_radius=12.0)
        self.screen_perm_toggle.setObjectName("PillToggle")
        self.screen_perm_toggle.setCheckable(True)
        self.screen_perm_toggle.clicked.connect(self._on_sidebar_screen_toggle)
        layout.addWidget(self.screen_perm_toggle)

        self.action_perm_toggle = SoftButton("🗂 İşlem İzni: Kapalı", corner_radius=12.0)
        self.action_perm_toggle.setObjectName("PillToggle")
        self.action_perm_toggle.setCheckable(True)
        self.action_perm_toggle.clicked.connect(self._on_sidebar_action_toggle)
        layout.addWidget(self.action_perm_toggle)

        # Canlı PC özeti (3 dairesel halka + tıklanabilir disk çubukları)
        sys_hdr = QHBoxLayout()
        sys_lbl = QLabel("CANLI BİLGİSAYAR DURUMU")
        sys_lbl.setObjectName("SectionLabel")
        self.live_pill = QLabel("● CANLI")
        self.live_pill.setStyleSheet(
            f"font-size: 9.5px; font-weight: 700; color: {theme_color('live_pill_text')}; "
            f"background-color: {theme_color('live_pill_bg')}; "
            f"border: 1px solid {theme_color('live_pill_border')}; "
            "border-radius: 7px; padding: 1px 6px;"
        )
        sys_hdr.addWidget(sys_lbl)
        sys_hdr.addStretch()
        sys_hdr.addWidget(self.live_pill)
        layout.addLayout(sys_hdr)

        self.telemetry_widget = LiveTelemetryWidget(sidebar)
        self.telemetry_widget.prompt_requested.connect(
            lambda prompt: self._submit_prompt(prompt, via_voice=False)
        )
        layout.addWidget(self.telemetry_widget)

        # Sohbet Geçmişi bölümü + anlık arama
        hist_lbl = QLabel("SOHBET GEÇMİŞİ")
        hist_lbl.setObjectName("SectionLabel")
        layout.addWidget(hist_lbl)

        self.history_search_input = QLineEdit()
        self.history_search_input.setObjectName("HistorySearch")
        self.history_search_input.setPlaceholderText("Sohbetlerde ara...")
        self.history_search_input.setClearButtonEnabled(True)
        self.history_search_input.setFixedHeight(31)
        self.history_search_input.textChanged.connect(lambda _t: self._refresh_history_sidebar())
        layout.addWidget(self.history_search_input)

        self.history_scroll = QScrollArea()
        self.history_scroll.setWidgetResizable(True)
        self.history_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.history_scroll.viewport().setObjectName("HistoryViewport")
        self.history_container = QWidget()
        self.history_container.setObjectName("HistoryCanvas")
        self.history_list_layout = QVBoxLayout(self.history_container)
        self.history_list_layout.setContentsMargins(0, 0, 2, 0)
        self.history_list_layout.setSpacing(6)
        self.history_list_layout.addStretch()
        self.history_scroll.setWidget(self.history_container)
        layout.addWidget(self.history_scroll, 1)

        # Alt araç düğmeleri
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(8)
        new_bottom_btn = SoftButton("✚ Yeni Sohbet", corner_radius=12.0)
        new_bottom_btn.clicked.connect(self._start_new_chat)

        settings_btn = SoftButton("⚙ Ayarlar", corner_radius=12.0)
        settings_btn.clicked.connect(self._open_settings)

        bottom_row.addWidget(new_bottom_btn, 1)
        bottom_row.addWidget(settings_btn, 1)
        layout.addLayout(bottom_row)

        # Sol alt köşede sade sürüm etiketi
        ver_row = QHBoxLayout()
        ver_row.setContentsMargins(2, 0, 2, 0)
        self.version_lbl = QLabel(f"v{APP_VERSION}")
        self.version_lbl.setObjectName("VersionBadge")
        self.version_lbl.setToolTip(f"Sesli AI Asistan sürüm v{APP_VERSION}")
        ver_row.addWidget(self.version_lbl)
        ver_row.addStretch()
        layout.addLayout(ver_row)

        return sidebar

    def _build_main_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Üst animasyonlu Aurora başlık çubuğu
        top_bar = AuroraHeaderFrame(self)
        top_bar.setFixedHeight(64)
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(18, 8, 18, 8)
        tb_layout.setSpacing(12)

        self.header_orb = AIOrbWidget(size=38, parent=top_bar)
        self.status_label = QLabel("Hazır — Sesli veya yazılı sorunuzu bekliyorum")
        self.status_label.setStyleSheet(
            f"font-size: 13px; font-weight: 600; color: {theme_color('text_body')};"
        )

        self.visualizer = AudioLevelVisualizer(bar_count=18, parent=top_bar)

        self.tts_toggle_btn = SoftButton("🔊 Sesli Yanıt: Açık", corner_radius=10.0)
        self.tts_toggle_btn.setObjectName("SmallActionBtn")
        self.tts_toggle_btn.setCheckable(True)
        self.tts_toggle_btn.setChecked(self.config.tts_enabled)
        self.tts_toggle_btn.clicked.connect(self._toggle_tts_enabled)

        self.stop_speech_btn = AnimatedMuteButton(parent=top_bar)
        self.stop_speech_btn.clicked.connect(self._stop_speaking)

        tb_layout.addWidget(self.header_orb)
        tb_layout.addWidget(self.status_label, 1)
        tb_layout.addWidget(self.visualizer)
        tb_layout.addWidget(self.tts_toggle_btn)
        tb_layout.addWidget(self.stop_speech_btn)
        layout.addWidget(top_bar)

        # Mesaj ve yönlendirme kaydırma alanı
        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.chat_scroll.viewport().setObjectName("ChatViewport")
        self.chat_container = QWidget()
        self.chat_container.setObjectName("ChatCanvas")
        self.chat_layout = QVBoxLayout(self.chat_container)
        self.chat_layout.setContentsMargins(22, 20, 22, 20)
        self.chat_layout.setSpacing(14)

        self.welcome_card = self._build_welcome_hero()
        self.chat_layout.addWidget(self.welcome_card)
        self.chat_layout.addStretch()

        self.chat_scroll.setWidget(self.chat_container)
        layout.addWidget(self.chat_scroll, 1)

        # Alt yüzen kapsül giriş alanı
        dock = QFrame()
        dock.setObjectName("InputDock")
        dock_layout = QVBoxLayout(dock)
        dock_layout.setContentsMargins(20, 10, 20, 16)
        dock_layout.setSpacing(8)

        opt_row = QHBoxLayout()
        self.attach_screen_cb = QCheckBox("📸 Bu soruya güncel ekran görüntüsünü ekle")
        self.attach_screen_cb.setCursor(Qt.CursorShape.PointingHandCursor)
        opt_row.addWidget(self.attach_screen_cb)
        opt_row.addStretch()
        hint_lbl = QLabel("Kısayol: Ctrl+M (Konuş)  •  Enter (Gönder)")
        hint_lbl.setObjectName("MutedText")
        opt_row.addWidget(hint_lbl)
        dock_layout.addLayout(opt_row)

        capsule = QFrame()
        capsule.setObjectName("InputCapsule")
        cap_layout = QHBoxLayout(capsule)
        cap_layout.setContentsMargins(10, 7, 10, 7)
        cap_layout.setSpacing(10)

        self.mic_btn = AnimatedMicButton("🎤 Konuş", parent=capsule)
        self.mic_btn.setMinimumWidth(124)
        self.mic_btn.setFixedHeight(44)
        self.mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic_btn.clicked.connect(self._toggle_voice_recording)

        self.prompt_input = PromptInputBox(capsule)
        self.prompt_input.submit_requested.connect(self._on_text_submit)

        self.send_btn = SoftButton("Gönder ➤", parent=capsule, corner_radius=13.0)
        self.send_btn.setObjectName("PrimaryButton")
        self.send_btn.setMinimumWidth(110)
        self.send_btn.setFixedHeight(44)
        self.send_btn.clicked.connect(self._on_text_submit)

        cap_layout.addWidget(self.mic_btn)
        cap_layout.addWidget(self.prompt_input, 1)
        cap_layout.addWidget(self.send_btn)
        dock_layout.addWidget(capsule)

        layout.addWidget(dock)
        return panel

    def _build_welcome_hero(self) -> QFrame:
        hero = QFrame()
        hero.setObjectName("HeroCard")
        layout = QVBoxLayout(hero)
        layout.setContentsMargins(30, 28, 30, 28)
        layout.setSpacing(14)

        self.hero_orb = AIOrbWidget(size=122, parent=hero)
        orb_row = QHBoxLayout()
        orb_row.addStretch()
        orb_row.addWidget(self.hero_orb)
        orb_row.addStretch()
        layout.addLayout(orb_row)

        title = QLabel("Merhaba! Size nasıl yardımcı olabilirim?")
        title.setObjectName("TitleLarge")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.welcome_desc = QLabel(
            "Konuş butonuna basarak sesli sorabilir veya aşağıya yazabilirsiniz. "
            "Windows ayarlarını açabilir, sisteminizi analiz edebilir, klasör/dosya oluşturabilir "
            "ve adım adım sesli rehberlik verebilirim."
        )
        self.welcome_desc.setWordWrap(True)
        self.welcome_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.welcome_desc.setStyleSheet(
            f"color: {theme_color('text_muted')}; font-size: 13.5px; line-height: 1.55;"
        )

        layout.addWidget(title)
        layout.addWidget(self.welcome_desc)

        # Boş karşılama ekranında 2x2 tıklanabilir ilham kartları
        grid = QGridLayout()
        grid.setSpacing(10)
        starters = [
            (
                "🔋  Detaylı şarj ve pil bilgilerimi göster",
                "Bilgisayarımda detaylı şarj ve pil bilgilerimi görmek istiyorum.",
            ),
            (
                "🧹  D diskimi nasıl güvenli temizlerim?",
                "D diskimi temizlemek istiyorum, şu an ne kadar yer kaplıyor ve nasıl temizleyebilirim?",
            ),
            (
                "🎨  Duvar kağıdı ayarlarını aç",
                "Bilgisayarımın duvar kağıdını değiştirmek istiyorum, ayarlar kısmından açar mısın?",
            ),
            (
                "📁  Masaüstünde yeni klasör oluştur",
                "Masaüstünde 'Yeni Çalışmalar' adında bir klasör oluşturur musun?",
            ),
        ]
        for idx, (label, prompt) in enumerate(starters):
            chip = SoftButton(label, corner_radius=13.0)
            chip.setObjectName("HeroChip")
            chip.setMinimumWidth(0)
            chip.clicked.connect(lambda _c=False, p=prompt: self._submit_prompt(p, via_voice=False))
            r, c = divmod(idx, 2)
            grid.addWidget(chip, r, c)

        layout.addSpacing(4)
        layout.addLayout(grid)
        return hero

    def _setup_shortcuts(self) -> None:
        mic_sc = QShortcut(QKeySequence("Ctrl+M"), self)
        mic_sc.activated.connect(self._toggle_voice_recording)

    # ------------------------------------------------------------------
    # İzin ve Sayfa Geçişleri
    # ------------------------------------------------------------------
    def _enter_assistant_workspace(
        self,
        mic_granted: bool,
        screen_granted: bool,
        action_granted: bool,
    ) -> None:
        self.config.mic_permission_granted = mic_granted
        self.config.screen_permission_granted = screen_granted
        self.config.action_permission_granted = action_granted
        self.config.save()
        self.ai_engine.update_credentials(self.config.get_api_key(), self.config.model)
        self._sync_permission_controls()
        self.stack.setCurrentIndex(1)
        self._refresh_sidebar_telemetry()

        if not self.ai_engine.is_configured():
            self._set_status(
                "Gemini API anahtarı henüz girilmedi — Ayarlar'dan ekleyebilirsiniz",
                mode="idle",
            )
        else:
            self._set_status("Hazır — Sesli veya yazılı sorunuzu bekliyorum", mode="idle")

    def _return_to_permission_page(self) -> None:
        self._stop_speaking()
        self.permission_page.refresh_state()
        self.stack.setCurrentIndex(0)

    def _sync_permission_controls(self) -> None:
        mic_on = self.config.mic_permission_granted
        scr_on = self.config.screen_permission_granted
        act_on = self.config.action_permission_granted

        self.mic_perm_toggle.setChecked(mic_on)
        self.mic_perm_toggle.setText(f"🎤 Mikrofon İzni: {'Açık' if mic_on else 'Kapalı'}")

        self.screen_perm_toggle.setChecked(scr_on)
        self.screen_perm_toggle.setText(f"🖥 Ekran İzni: {'Açık' if scr_on else 'Kapalı'}")

        self.action_perm_toggle.setChecked(act_on)
        self.action_perm_toggle.setText(f"🗂 İşlem İzni: {'Açık' if act_on else 'Kapalı'}")

        self.attach_screen_cb.setEnabled(scr_on)
        self.attach_screen_cb.setChecked(scr_on)
        if not scr_on:
            self.attach_screen_cb.setText("📸 Ekran görüntüsü ekle (Ekran izni kapalı)")
        else:
            self.attach_screen_cb.setText("📸 Bu soruya güncel ekran görüntüsünü ekle")

        self.tts_toggle_btn.setChecked(self.config.tts_enabled)
        self.tts_toggle_btn.setText(
            f"🔊 Sesli Yanıt: {'Açık' if self.config.tts_enabled else 'Kapalı'}"
        )

    def _on_sidebar_mic_toggle(self, checked: bool) -> None:
        if checked:
            ok, msg = test_microphone(self.config.mic_device_index)
            if not ok:
                self.config.mic_permission_granted = False
                self.config.save()
                self._sync_permission_controls()
                QMessageBox.warning(self, "Mikrofon İzni", msg)
                return
            self.config.mic_permission_granted = True
            self._set_status(msg, mode="idle")
        else:
            self.config.mic_permission_granted = False
        self.config.save()
        self._sync_permission_controls()

    def _on_sidebar_screen_toggle(self, checked: bool) -> None:
        self.config.screen_permission_granted = checked
        self.config.save()
        self._sync_permission_controls()

    def _on_sidebar_action_toggle(self, checked: bool) -> None:
        self.config.action_permission_granted = checked
        self.config.save()
        self._sync_permission_controls()
        self._set_status(
            "Dosya ve İşlem İzni açıldı — ayarlar, uygulamalar ve klasörler otomatik açılır"
            if checked
            else "Dosya ve İşlem İzni kapatıldı",
            mode="idle",
        )

    # ------------------------------------------------------------------
    # Canlı Kenar Çubuğu Sistem Özeti
    # ------------------------------------------------------------------
    def _refresh_sidebar_telemetry(self) -> None:
        if self.stack.currentIndex() != 1:
            return
        try:
            snap = get_live_sidebar_snapshot()
        except Exception:
            return
        self.telemetry_widget.update_snapshot(snap)

    # ------------------------------------------------------------------
    # Sesli Giriş (Mikrofon + STT)
    # ------------------------------------------------------------------
    def _toggle_voice_recording(self) -> None:
        if self.stack.currentIndex() != 1:
            return

        if self._is_recording and self._recorder_thread is not None:
            self._recorder_thread.request_stop()
            self._set_status("Konuşma metne çevriliyor...", mode="thinking")
            return

        if self._is_busy:
            return

        if not self.config.mic_permission_granted:
            answer = QMessageBox.question(
                self,
                "Mikrofon İzni Gerekli",
                "Sesli soru sorabilmek için mikrofon iznini açmak ister misiniz?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            ok, msg = test_microphone(self.config.mic_device_index)
            if not ok:
                QMessageBox.warning(self, "Mikrofon Hatası", msg)
                return
            self.config.mic_permission_granted = True
            self.config.save()
            self._sync_permission_controls()

        self._stop_speaking()

        self._is_recording = True
        self.mic_btn.set_recording_state(True)
        self._set_status("Mikrofon hazırlanıyor...", mode="listening")

        fallback_fn = self.ai_engine.transcribe_audio_bytes if self.ai_engine.is_configured() else None
        self._recorder_thread = VoiceRecorderThread(
            device_index=self.config.mic_device_index,
            auto_stop_silence_sec=self.config.auto_stop_silence_sec,
            fallback_transcriber=fallback_fn,
            parent=self,
        )
        self._recorder_thread.level_changed.connect(self._on_audio_level)
        self._recorder_thread.state_changed.connect(self._on_recorder_state)
        self._recorder_thread.transcription_ready.connect(self._on_transcription_ready)
        self._recorder_thread.error_occurred.connect(self._on_recorder_error)
        self._recorder_thread.cancelled.connect(self._on_recorder_cancelled)
        self._recorder_thread.start()

    def _on_audio_level(self, level: float) -> None:
        self.visualizer.set_level(level)
        self.header_orb.set_level(level)
        if self.welcome_card.isVisible():
            self.hero_orb.set_level(level)

    def _on_recorder_state(self, state: str) -> None:
        mapping = {
            "calibrating": ("Ortam sesi ayarlanıyor...", "listening"),
            "listening": ("Dinliyorum... Sorunuzu söyleyin", "listening"),
            "speech_detected": ("Sesiniz alınıyor... (Bitirince otomatik durur)", "listening"),
            "transcribing": ("Konuşmanız metne çevriliyor...", "thinking"),
        }
        text, mode = mapping.get(state, ("Dinliyorum...", "listening"))
        self._set_status(text, mode=mode)

    def _on_transcription_ready(self, text: str) -> None:
        self._is_recording = False
        self.mic_btn.set_recording_state(False)
        self._submit_prompt(text, via_voice=True)

    def _on_recorder_error(self, message: str) -> None:
        self._is_recording = False
        self.mic_btn.set_recording_state(False)
        self._set_status(message, mode="idle")

    def _on_recorder_cancelled(self) -> None:
        self._is_recording = False
        self.mic_btn.set_recording_state(False)
        self._set_status("Dinleme iptal edildi.", mode="idle")

    # ------------------------------------------------------------------
    # Soru Gönderme ve Yapay Zeka Akışı
    # ------------------------------------------------------------------
    def _on_text_submit(self) -> None:
        text = self.prompt_input.toPlainText().strip()
        if not text:
            return
        self.prompt_input.clear()
        self._submit_prompt(text, via_voice=False)

    def _capture_screen_if_enabled(self) -> Optional[CapturedScreen]:
        if not (self.config.screen_permission_granted and self.attach_screen_cb.isChecked()):
            return None

        hide_temporarily = self.config.hide_window_on_capture
        try:
            if hide_temporarily:
                self.setWindowOpacity(0.0)
                QApplication.processEvents()
                time.sleep(0.07)
            return capture_screen(
                permission_granted=self.config.screen_permission_granted,
                monitor_index=self.config.monitor_index,
            )
        except Exception:
            return None
        finally:
            if hide_temporarily:
                self.setWindowOpacity(1.0)
                QApplication.processEvents()

    def _show_thinking_bubble(self, status_text: str) -> None:
        self._remove_thinking_bubble()
        self._thinking_bubble = ThinkingBubbleWidget(status_text, parent=self.chat_container)
        self._append_chat_widget(self._thinking_bubble, animate=True)

    def _remove_thinking_bubble(self) -> None:
        if self._thinking_bubble is not None:
            self.chat_layout.removeWidget(self._thinking_bubble)
            self._thinking_bubble.deleteLater()
            self._thinking_bubble = None

    def _submit_prompt(self, prompt_text: str, via_voice: bool = False) -> None:
        if self._is_busy:
            return

        if not self.ai_engine.is_configured():
            self._open_api_recovery_dialog(
                need_gemini=True,
                need_elevenlabs=False,
                issue_message="Sorularınızı yanıtlayabilmem için Google Gemini API anahtarınızı girmeniz gerekiyor.",
            )
            return

        self._stop_speaking()
        self.welcome_card.hide()

        captured = self._capture_screen_if_enabled()
        thumb_bytes = captured.thumbnail_bytes if captured else None
        img_bytes = captured.image_bytes if captured else None

        if self._current_session_id is None or self.history_store.get_session(self._current_session_id) is None:
            session = self.history_store.create_session(first_prompt=prompt_text)
            self._current_session_id = session.id
        self._pending_session_id = self._current_session_id
        self.history_store.append_user_message(
            session_id=self._current_session_id,
            text=prompt_text,
            via_voice=via_voice,
            used_screen=captured is not None,
        )
        self._refresh_history_sidebar()

        user_widget = UserMessageWidget(
            text=prompt_text,
            via_voice=via_voice,
            thumbnail_bytes=thumb_bytes,
            parent=self.chat_container,
        )
        self._append_chat_widget(user_widget, animate=True)

        self._set_busy(True)
        self._set_status("Yapay zeka sorunuzu analiz ediyor...", mode="thinking")
        self._show_thinking_bubble("Yapay zeka sorunuzu analiz ediyor")

        self._query_thread = AssistantQueryThread(
            engine=self.ai_engine,
            user_text=prompt_text,
            screenshot_bytes=img_bytes,
            action_permission_granted=self.config.action_permission_granted,
            parent=self,
        )
        self._query_thread.status_changed.connect(self._on_ai_status_update)
        self._query_thread.response_ready.connect(self._on_ai_response)
        self._query_thread.error_occurred.connect(self._on_ai_error)
        self._query_thread.start()

    def _on_ai_status_update(self, msg: str) -> None:
        self._set_status(msg, mode="thinking")
        if self._thinking_bubble is not None:
            self._thinking_bubble.set_status_text(msg)

    def _on_ai_response(self, response: AssistantResponse) -> None:
        self._remove_thinking_bubble()
        self._set_busy(False)
        target_session_id = self._pending_session_id or self._current_session_id
        if target_session_id:
            self.history_store.append_assistant_message(
                session_id=target_session_id,
                spoken_text=response.spoken_text,
                display_markdown=response.display_markdown,
                steps=response.steps,
                diagnostics=response.diagnostics,
                used_screen=response.used_screen,
            )
            self._refresh_history_sidebar()

        assistant_widget = AssistantMessageWidget(
            spoken_text=response.spoken_text,
            display_markdown=response.display_markdown,
            steps=response.steps,
            diagnostics=response.diagnostics,
            used_screen=response.used_screen,
            parent=self.chat_container,
        )
        assistant_widget.replay_requested.connect(self._speak_text)
        self._append_chat_widget(assistant_widget, animate=True)

        if self.config.tts_enabled and response.spoken_text:
            self._speak_text(response.spoken_text)
        else:
            self._set_status("Yanıt hazır", mode="idle")

    def _on_ai_error(self, error_msg: str) -> None:
        self._remove_thinking_bubble()
        self._set_busy(False)
        err_widget = AssistantMessageWidget(
            spoken_text="Bir hata oluştu. Ekrandaki hata detayını kontrol edebilirsiniz.",
            display_markdown=(
                f"### ⚠ Yanıt Alınırken Bir Hata Oluştu\n\n"
                f"`{error_msg}`\n\n"
                "Lütfen internet bağlantınızı kontrol edin; sorun API anahtarınızdan kaynaklanıyorsa yeni anahtarınızı girebilirsiniz."
            ),
            steps=[],
            diagnostics=[],
            used_screen=False,
            parent=self.chat_container,
        )
        err_widget.replay_requested.connect(self._speak_text)
        self._append_chat_widget(err_widget, animate=True)
        self._set_status("Hata oluştu — tekrar deneyebilirsiniz", mode="idle")

        if _is_api_key_auth_error(error_msg):
            self._open_api_recovery_dialog(
                need_gemini=True,
                need_elevenlabs=False,
                issue_message=f"Gemini API anahtarınızla ilgili bir sorun algılandı:\n{error_msg[:200]}",
            )

    # ------------------------------------------------------------------
    # Sesli Okuma (TTS + QMediaPlayer)
    # ------------------------------------------------------------------
    def _speak_text(self, text: str) -> None:
        if not text or not text.strip():
            return
        self._stop_speaking()
        provider = self.config.tts_provider
        status_hint = (
            "ElevenLabs ile sesli yanıt hazırlanıyor..."
            if provider == "elevenlabs"
            else "Sesli yanıt hazırlanıyor..."
        )
        self._set_status(status_hint, mode="thinking")

        self._tts_thread = TTSSynthesizerThread(
            text=text,
            voice=self.config.tts_voice,
            rate=self.config.tts_rate,
            provider=provider,
            elevenlabs_api_key=self.config.get_elevenlabs_api_key(),
            elevenlabs_voice_id=self.config.elevenlabs_voice_id,
            elevenlabs_model=self.config.elevenlabs_model,
            elevenlabs_stability=self.config.elevenlabs_stability,
            allow_fallback=True,
            parent=self,
        )
        self._tts_thread.audio_ready.connect(self._play_audio_file)
        self._tts_thread.error_occurred.connect(self._on_tts_error)
        self._tts_thread.fallback_notice.connect(
            lambda note: self._set_status(note, mode="thinking")
        )
        self._tts_thread.start()

    def _play_audio_file(self, file_path: str) -> None:
        self.audio_output.setVolume(self.config.tts_volume)
        self.media_player.setSource(QUrl.fromLocalFile(file_path))
        self.media_player.play()

    def _on_tts_error(self, msg: str) -> None:
        self._set_status(msg, mode="idle")

    def _on_playback_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        is_playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.stop_speech_btn.set_speaking_state(is_playing)
        if is_playing:
            self._set_status("Sesli olarak yanıtlıyorum...", mode="speaking")
        elif not self._is_busy and not self._is_recording:
            self._set_status("Hazır — Yeni sorunuzu sorabilirsiniz", mode="idle")

    def _stop_speaking(self) -> None:
        if self.media_player.playbackState() != QMediaPlayer.PlaybackState.StoppedState:
            self.media_player.stop()
        self.media_player.setSource(QUrl())
        self.stop_speech_btn.set_speaking_state(False)
        if not self._is_busy and not self._is_recording:
            self.visualizer.set_mode("idle")
            self.header_orb.set_mode("idle")
            if self.welcome_card.isVisible():
                self.hero_orb.set_mode("idle")

    def _toggle_tts_enabled(self, checked: bool) -> None:
        self.config.tts_enabled = checked
        self.config.save()
        if not checked:
            self._stop_speaking()
        self._sync_permission_controls()

    # ------------------------------------------------------------------
    # Sohbet Geçmişi ve Yardımcı Metodlar
    # ------------------------------------------------------------------
    def _append_chat_widget(self, widget: QWidget, animate: bool = False) -> None:
        insert_idx = max(0, self.chat_layout.count() - 1)
        self.chat_layout.insertWidget(insert_idx, widget)
        if animate:
            animate_fade_in(widget, duration_ms=230)
        QTimer.singleShot(45, self._scroll_to_bottom)

    def _scroll_to_bottom(self) -> None:
        bar = self.chat_scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _set_busy(self, busy: bool) -> None:
        self._is_busy = busy
        self.send_btn.setEnabled(not busy)
        self.mic_btn.setEnabled(not busy)
        self.prompt_input.setEnabled(not busy)

    def _set_status(self, message: str, mode: str = "idle") -> None:
        self.status_label.setText(message)
        self.visualizer.set_mode(mode)
        self.header_orb.set_mode(mode)
        if self.welcome_card.isVisible():
            self.hero_orb.set_mode(mode)

    def _clear_chat_widgets(self) -> None:
        self._remove_thinking_bubble()
        for i in reversed(range(self.chat_layout.count())):
            item = self.chat_layout.itemAt(i)
            w = item.widget()
            if w is not None and w is not self.welcome_card:
                self.chat_layout.removeWidget(w)
                w.deleteLater()

    def _start_new_chat(self) -> None:
        if self._is_busy:
            return
        self._stop_speaking()
        self._current_session_id = None
        self._pending_session_id = None
        self.ai_engine.clear_history()
        self._clear_chat_widgets()
        self.welcome_card.show()
        self._refresh_history_sidebar()
        self._set_status("Yeni sohbet başlatıldı", mode="idle")

    def _load_history_session(self, session_id: str) -> None:
        if self._is_busy:
            return
        session = self.history_store.get_session(session_id)
        if session is None:
            return

        self._stop_speaking()
        self._current_session_id = session.id
        self._pending_session_id = session.id
        self._clear_chat_widgets()

        if not session.messages:
            self.welcome_card.show()
        else:
            self.welcome_card.hide()
            for msg in session.messages:
                if msg.get("role") == "user":
                    w = UserMessageWidget(
                        text=str(msg.get("text") or ""),
                        via_voice=bool(msg.get("via_voice")),
                        used_screen_badge=bool(msg.get("used_screen")),
                        timestamp=msg.get("timestamp"),
                        parent=self.chat_container,
                    )
                    self._append_chat_widget(w, animate=False)
                elif msg.get("role") == "assistant":
                    w = AssistantMessageWidget(
                        spoken_text=str(msg.get("spoken_text") or ""),
                        display_markdown=str(msg.get("display_markdown") or ""),
                        steps=list(msg.get("steps") or []),
                        diagnostics=list(msg.get("diagnostics") or []),
                        used_screen=bool(msg.get("used_screen")),
                        timestamp=msg.get("timestamp"),
                        parent=self.chat_container,
                    )
                    w.replay_requested.connect(self._speak_text)
                    self._append_chat_widget(w, animate=False)

        self.ai_engine.load_history_from_messages(session.messages)
        self._refresh_history_sidebar()
        self._set_status(f"Geçmiş sohbet açıldı: {session.title}", mode="idle")

    def _delete_history_session(self, session_id: str) -> None:
        if self._is_busy:
            return
        self.history_store.delete_session(session_id)
        if self._current_session_id == session_id:
            self._current_session_id = None
            self._pending_session_id = None
            self.ai_engine.clear_history()
            self._clear_chat_widgets()
            self.welcome_card.show()
        self._refresh_history_sidebar()
        self._set_status("Sohbet geçmişten silindi", mode="idle")

    def _refresh_history_sidebar(self) -> None:
        for i in reversed(range(self.history_list_layout.count())):
            item = self.history_list_layout.itemAt(i)
            w = item.widget()
            if w is not None:
                self.history_list_layout.removeWidget(w)
                w.deleteLater()

        query = (
            self.history_search_input.text().strip().lower()
            if hasattr(self, "history_search_input")
            else ""
        )

        sessions = self.history_store.sessions
        if query:
            filtered = []
            for s in sessions:
                if query in s.title.lower():
                    filtered.append(s)
                    continue
                if any(
                    query in str(m.get("text") or "").lower()
                    or query in str(m.get("display_markdown") or "").lower()
                    for m in s.messages
                ):
                    filtered.append(s)
            sessions = filtered

        if not sessions:
            empty_msg = (
                f"'{query}' ile eşleşen sohbet bulunamadı."
                if query
                else "Henüz kayıtlı sohbet yok.\nSorduğunuz sohbetler burada listelenir."
            )
            empty_lbl = QLabel(empty_msg)
            empty_lbl.setWordWrap(True)
            empty_lbl.setObjectName("MutedText")
            empty_lbl.setStyleSheet(
                f"color: {theme_color('text_muted')}; font-size: 11.5px; padding: 10px 8px; "
                f"background-color: {theme_color('empty_bg')}; "
                f"border: 1px dashed {theme_color('empty_border')}; border-radius: 11px;"
            )
            self.history_list_layout.insertWidget(0, empty_lbl)
            return

        for idx, session in enumerate(sessions):
            item_w = HistorySessionItemWidget(
                session_id=session.id,
                title=session.title,
                time_label=format_session_time(session.updated_at),
                message_count=len(session.messages),
                active=(session.id == self._current_session_id),
                parent=self.history_container,
            )
            item_w.selected.connect(self._load_history_session)
            item_w.delete_requested.connect(self._delete_history_session)
            self.history_list_layout.insertWidget(idx, item_w)

    def _run_startup_api_check(self) -> None:
        if self._startup_api_thread and self._startup_api_thread.isRunning():
            return
        self._startup_api_thread = StartupApiCheckThread(self.config, self)
        self._startup_api_thread.issue_detected.connect(self._open_api_recovery_dialog)
        self._startup_api_thread.start()

    def _open_api_recovery_dialog(
        self,
        need_gemini: bool,
        need_elevenlabs: bool,
        issue_message: str,
    ) -> None:
        if self._api_recovery_open:
            return
        self._api_recovery_open = True
        try:
            dlg = ApiKeyRecoveryDialog(
                self.config,
                issue_message=issue_message,
                require_gemini=need_gemini,
                require_elevenlabs=need_elevenlabs,
                parent=self,
            )
            if dlg.exec():
                self.ai_engine.update_credentials(self.config.get_api_key(), self.config.model)
                self._set_status("API anahtarı güncellendi — Hazır", mode="idle")
        finally:
            self._api_recovery_open = False

    def _toggle_theme(self) -> None:
        next_mode = "dark" if is_light_theme() else "light"
        self.apply_theme(next_mode)

    def apply_theme(self, mode: str) -> None:
        """Koyu ve Aydınlık temalar arasında yeniden başlatmadan anında geçiş yapar."""
        clean_mode = "light" if (mode or "").strip().lower() == "light" else "dark"
        set_active_theme(clean_mode)
        self.config.theme = clean_mode
        self.config.save()

        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(get_stylesheet(clean_mode))
        apply_windows_titlebar_theme(self, clean_mode)

        self.theme_toggle_btn.set_light_mode(clean_mode == "light")
        self.brand_lbl.setStyleSheet(
            f"font-size: 15px; font-weight: 700; color: {theme_color('text_primary')};"
        )
        self.status_label.setStyleSheet(
            f"font-size: 13px; font-weight: 600; color: {theme_color('text_body')};"
        )
        self.live_pill.setStyleSheet(
            f"font-size: 9.5px; font-weight: 700; color: {theme_color('live_pill_text')}; "
            f"background-color: {theme_color('live_pill_bg')}; "
            f"border: 1px solid {theme_color('live_pill_border')}; "
            "border-radius: 7px; padding: 1px 6px;"
        )
        self.welcome_desc.setStyleSheet(
            f"color: {theme_color('text_muted')}; font-size: 13.5px; line-height: 1.55;"
        )

        # Açık sohbet ve geçmiş kartlarını yeni tema renkleriyle tazele
        self._refresh_history_sidebar()
        if self._current_session_id and not self._is_busy:
            self._load_history_session(self._current_session_id)
        self.telemetry_widget.update()
        self.stop_speech_btn.update()
        self.visualizer.update()
        self.update()

    def _open_settings(self) -> None:
        old_theme = self.config.theme
        dialog = SettingsDialog(self.config, self)
        if dialog.exec():
            self.ai_engine.update_credentials(self.config.get_api_key(), self.config.model)
            self.audio_output.setVolume(self.config.tts_volume)
            if self.config.theme != old_theme:
                self.apply_theme(self.config.theme)
            self._sync_permission_controls()
            self._set_status("Ayarlar kaydedildi", mode="idle")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_windows_titlebar_theme(self, self.config.theme)

    def closeEvent(self, event) -> None:
        self._telemetry_timer.stop()
        self._stop_speaking()
        if self._startup_api_thread and self._startup_api_thread.isRunning():
            self._startup_api_thread.wait(1000)
        if self._recorder_thread and self._recorder_thread.isRunning():
            self._recorder_thread.request_cancel()
            self._recorder_thread.wait(1500)
        if self._tts_thread and self._tts_thread.isRunning():
            self._tts_thread.wait(1500)
        if self._query_thread and self._query_thread.isRunning():
            self._query_thread.wait(1500)
        cleanup_tts_cache(keep_latest=0)
        super().closeEvent(event)
