"""Çekirdek modüller ve PySide6 arayüzü için doğrulama testleri."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class CoreModulesTests(unittest.TestCase):
    def test_parse_structured_response_full(self) -> None:
        from core.ai_engine import parse_structured_response

        raw = """
<SESLI>
Piliniz şu an yüzde seksen beş dolu ve sağlıklı görünüyor.
</SESLI>
<EKRAN>
### Pil Özeti
- Şarj: **%85**
</EKRAN>
<ADIMLAR>
- Win + X tuşlarına basın
- `powercfg /batteryreport` yazın
</ADIMLAR>
"""
        spoken, display, steps = parse_structured_response(raw)
        self.assertIn("yüzde seksen beş", spoken)
        self.assertIn("### Pil Özeti", display)
        self.assertEqual(len(steps), 2)
        self.assertEqual(steps[0], "Win + X tuşlarına basın")

    def test_parse_structured_response_fallback(self) -> None:
        from core.ai_engine import parse_structured_response

        spoken, display, steps = parse_structured_response("Düz yanıt metni. İkinci cümle.")
        self.assertTrue(spoken)
        self.assertIn("Düz yanıt metni", display)
        self.assertEqual(steps, [])

    def test_elevenlabs_tts_and_voice_fetcher(self) -> None:
        from unittest.mock import MagicMock, patch

        from core.tts_engine import fetch_elevenlabs_voices, synthesize_elevenlabs_mp3

        # Geçersiz Voice ID doğrulaması
        with self.assertRaises(ValueError):
            synthesize_elevenlabs_mp3("Merhaba", api_key="sk_test", voice_id="bad id!!")

        # Mock ElevenLabs ses listesi testi
        fake_voices_resp = MagicMock()
        fake_voices_resp.status_code = 200
        fake_voices_resp.json.return_value = {
            "voices": [
                {"voice_id": "v_pre1", "name": "Rachel", "category": "premade", "labels": {"accent": "american"}},
                {"voice_id": "v_cus1", "name": "Benim Sesim", "category": "cloned", "labels": {"language": "Turkish"}},
            ]
        }
        with patch("core.tts_engine.requests.get", return_value=fake_voices_resp):
            ok, voices, msg = fetch_elevenlabs_voices("sk_test_key")
            self.assertTrue(ok)
            self.assertEqual(len(voices), 2)
            # Klonlanmış özel ses üstte gelmeli
            self.assertEqual(voices[0]["voice_id"], "v_cus1")
            self.assertIn("2 ses", msg)

        # Mock ElevenLabs MP3 sentez testi
        fake_tts_resp = MagicMock()
        fake_tts_resp.status_code = 200
        fake_tts_resp.content = b"ID3" + (b"\x00" * 400)
        with tempfile.TemporaryDirectory() as tmp:
            out_mp3 = Path(tmp) / "test.mp3"
            with patch("core.tts_engine.requests.post", return_value=fake_tts_resp) as mock_post:
                data = synthesize_elevenlabs_mp3(
                    text="Merhaba dünya",
                    api_key="sk_test_key",
                    voice_id="EXAVITQu4vr4xnSDxMaL",
                    model_id="eleven_multilingual_v2",
                    output_path=out_mp3,
                )
                self.assertEqual(len(data), 403)
                self.assertTrue(out_mp3.exists())
                call_kwargs = mock_post.call_args.kwargs
                self.assertEqual(call_kwargs["headers"]["xi-api-key"], "sk_test_key")
                self.assertEqual(call_kwargs["json"]["model_id"], "eleven_multilingual_v2")

    def test_clean_text_for_speech(self) -> None:
        from core.tts_engine import clean_text_for_speech

        md = "### **Pil Durumu**\n- `powercfg /batteryreport` çalıştırın.\nDetaylar için [tıklayın](https://example.com)."
        cleaned = clean_text_for_speech(md)
        self.assertNotIn("**", cleaned)
        self.assertNotIn("###", cleaned)
        self.assertNotIn("`", cleaned)
        self.assertNotIn("https://", cleaned)
        self.assertIn("Pil Durumu", cleaned)
        self.assertIn("tıklayın", cleaned)

    def test_screen_capture_permission_guard(self) -> None:
        from core.screen_capture import capture_screen

        with self.assertRaises(PermissionError):
            capture_screen(permission_granted=False)

    def test_system_info_readonly_functions(self) -> None:
        from core import system_info

        drives = system_info.list_all_drives()
        self.assertEqual(drives["card_type"], "drives")
        self.assertGreaterEqual(drives["drive_count"], 1)

        bat = system_info.get_battery_details()
        self.assertEqual(bat["card_type"], "battery")
        self.assertIn("has_battery", bat)

        overview = system_info.get_system_overview()
        self.assertEqual(overview["card_type"], "system_overview")
        self.assertGreater(overview["ram_total_gb"], 0)

        procs = system_info.get_top_processes(limit=5)
        self.assertEqual(procs["card_type"], "top_processes")
        self.assertGreater(len(procs["processes"]), 0)

        snap = system_info.get_live_sidebar_snapshot()
        self.assertIn("ram_percent", snap)
        self.assertIn("drives", snap)

        # Var olmayan bir sürücü harfi ile güvenli yanıt testi
        missing = system_info.analyze_drive("Z")
        self.assertEqual(missing["card_type"], "drive_analysis")
        self.assertFalse(missing["found"])

    def test_desktop_actions_and_guardrails(self) -> None:
        from core import desktop_actions
        from core.ai_engine import TOOL_FUNCTIONS
        from google.genai import types

        cfg = types.GenerateContentConfig(
            tools=TOOL_FUNCTIONS,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        self.assertEqual(len(cfg.tools), 16)

        with tempfile.TemporaryDirectory() as tmp:
            # İzin kapalıyken klasör oluşturmayı reddetmeli
            denied = desktop_actions.create_folder("ahmet kayar", location=tmp, permission_granted=False)
            self.assertFalse(denied["success"])
            self.assertTrue(denied.get("permission_denied"))
            self.assertFalse((Path(tmp) / "ahmet kayar").exists())

            # İzin açıkken Türkçe boşluklu klasör oluşturmalı
            created = desktop_actions.create_folder("ahmet kayar", location=tmp, permission_granted=True)
            self.assertTrue(created["success"])
            self.assertTrue((Path(tmp) / "ahmet kayar").is_dir())

            # Klasör içine metin dosyası oluşturma ve üzerine yazma koruması
            note = desktop_actions.create_text_file(
                "notlar",
                content="Merhaba Dünya",
                location=str(Path(tmp) / "ahmet kayar"),
                permission_granted=True,
            )
            self.assertTrue(note["success"])
            note_path = Path(tmp) / "ahmet kayar" / "notlar.txt"
            self.assertEqual(note_path.read_text(encoding="utf-8"), "Merhaba Dünya")

            overwrite_try = desktop_actions.create_text_file(
                "notlar.txt",
                content="Yeni",
                location=str(Path(tmp) / "ahmet kayar"),
                permission_granted=True,
            )
            self.assertFalse(overwrite_try["success"])

            # Yeniden adlandırma
            renamed = desktop_actions.rename_item(
                "ahmet kayar",
                "ahmet kayar arsiv",
                location=tmp,
                permission_granted=True,
            )
            self.assertTrue(renamed["success"])
            self.assertTrue((Path(tmp) / "ahmet kayar arsiv").is_dir())

            # Güvenlik kontrolleri: '..' kaçışı ve Windows sistem klasörü engeli
            bad_rel = desktop_actions.create_folder("../kacis", location=tmp, permission_granted=True)
            self.assertFalse(bad_rel["success"])

            bad_sys = desktop_actions.create_folder("test_yasak", location="C:\\Windows", permission_granted=True)
            self.assertFalse(bad_sys["success"])

            # Masaüstü yol çözümü
            desktop_path = desktop_actions.resolve_location("masaüstü")
            self.assertTrue(desktop_path.name.lower() == "desktop" or desktop_path.exists())

            # Windows Ayarlar URI çözümleme ve güvenlik kontrolü
            wp = desktop_actions.resolve_windows_settings_uri("wallpaper")
            self.assertEqual(wp, ("Duvar Kağıdı (Arka Plan) Ayarları", "ms-settings:personalization-background"))

            wp_tr = desktop_actions.resolve_windows_settings_uri("duvar kağıdı")
            self.assertEqual(wp_tr, ("Duvar Kağıdı (Arka Plan) Ayarları", "ms-settings:personalization-background"))

            direct = desktop_actions.resolve_windows_settings_uri("ms-settings:personalization-background")
            self.assertEqual(direct, ("Duvar Kağıdı (Arka Plan) Ayarları", "ms-settings:personalization-background"))

            self.assertIsNone(desktop_actions.resolve_windows_settings_uri("ms-settings:foo & calc.exe"))
            self.assertIsNone(desktop_actions.resolve_windows_settings_uri("cmd.exe"))

            # Genel ms-settings alt sayfaları
            any_settings = desktop_actions.resolve_windows_settings_uri("ms-settings:easeofaccess-colorfilter")
            self.assertIsNotNone(any_settings)
            assert any_settings is not None
            self.assertEqual(any_settings[1], "ms-settings:easeofaccess-colorfilter")

            # System32 .msc/.cpl doğrulaması
            self.assertIsNotNone(desktop_actions.resolve_system32_applet("diskmgmt.msc"))
            self.assertIsNotNone(desktop_actions.resolve_system32_applet("ncpa.cpl"))
            self.assertIsNone(desktop_actions.resolve_system32_applet("cmd.exe"))
            self.assertIsNone(desktop_actions.resolve_system32_applet("../diskmgmt.msc"))

            # Web URL doğrulaması
            self.assertEqual(desktop_actions.validate_web_url("youtube.com"), "https://youtube.com")
            self.assertEqual(
                desktop_actions.validate_web_url("https://www.google.com/search?q=test"),
                "https://www.google.com/search?q=test",
            )
            self.assertIsNone(desktop_actions.validate_web_url("file:///C:/Windows/win.ini"))
            self.assertIsNone(desktop_actions.validate_web_url("javascript:alert(1)"))

            # İzin kapalıyken tüm açma/taşıma araçları reddetmeli
            self.assertTrue(desktop_actions.open_windows_settings("bluetooth", permission_granted=False).get("permission_denied"))
            self.assertTrue(desktop_actions.open_system_tool("services", permission_granted=False).get("permission_denied"))
            self.assertTrue(desktop_actions.open_application("notepad", permission_granted=False).get("permission_denied"))
            self.assertTrue(desktop_actions.open_website("https://youtube.com", permission_granted=False).get("permission_denied"))
            self.assertTrue(desktop_actions.move_items(["a"], "hedef", location_or_src := tmp, permission_granted=False).get("permission_denied"))

            # Dosya arama (Türkçe karakter, alt klasör ve uzantı eşleştirme)
            sub_dir = Path(tmp) / "KarisikMasam" / "AltKlasor"
            sub_dir.mkdir(parents=True)
            (sub_dir / "Ödev_Raporu.pdf").write_text("pdf", encoding="utf-8")
            (Path(tmp) / "a.txt").write_text("A", encoding="utf-8")
            (Path(tmp) / "b.pdf").write_text("B", encoding="utf-8")
            (Path(tmp) / "c.docx").write_text("C", encoding="utf-8")

            found = desktop_actions.find_files("odev raporu", scope=tmp)
            self.assertTrue(found["found"])
            self.assertEqual(found["results"][0]["name"], "Ödev_Raporu.pdf")

            # Çoklu dosya taşıma (uzantı söylenmeden a, b, c -> HedefKlasor)
            dest_dir = Path(tmp) / "HedefKlasor"
            moved = desktop_actions.move_items(
                ["a", "b", "c"],
                destination=str(dest_dir),
                source_location=tmp,
                permission_granted=True,
            )
            self.assertTrue(moved["success"])
            self.assertEqual(moved["moved_count"], 3)
            self.assertTrue((dest_dir / "a.txt").exists())
            self.assertTrue((dest_dir / "b.pdf").exists())
            self.assertTrue((dest_dir / "c.docx").exists())

            # Üzerine yazma koruması
            (Path(tmp) / "a.txt").write_text("A_yeni", encoding="utf-8")
            conflict = desktop_actions.move_items(
                ["a.txt"],
                destination=str(dest_dir),
                source_location=tmp,
                permission_granted=True,
            )
            self.assertFalse(conflict["success"])
            self.assertEqual((dest_dir / "a.txt").read_text(encoding="utf-8"), "A")

            # Sistem klasörüne taşıma engeli
            bad_move = desktop_actions.move_items(
                ["a.txt"],
                destination="C:\\Windows",
                source_location=tmp,
                permission_granted=True,
            )
            self.assertFalse(bad_move["success"])

    def test_step_markdown_html_formatting(self) -> None:
        from ui.widgets import _format_step_html

        rendered = _format_step_html("Açılan pencereden **Kişiselleştirme** ve `Arka Plan` seçin.")
        self.assertIn("<b>Kişiselleştirme</b>", rendered)
        self.assertIn("Arka Plan</code>", rendered)
        self.assertNotIn("**", rendered)

    def test_chat_history_store_persistence(self) -> None:
        from core.chat_history import ChatHistoryStore

        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "chat_history.json"
            store = ChatHistoryStore(storage_path=store_path)
            s1 = store.create_session("Masaüstünde ahmet kayar klasörü oluştur")
            store.append_user_message(s1.id, "Masaüstünde ahmet kayar klasörü oluştur", via_voice=True)
            store.append_assistant_message(
                s1.id,
                spoken_text="Klasörü oluşturdum.",
                display_markdown="### Tamamlandı",
                steps=["Masaüstünü kontrol edin"],
                diagnostics=[],
                used_screen=False,
            )

            # Yeniden yükleme kalıcılığını doğrula
            reloaded = ChatHistoryStore(storage_path=store_path)
            self.assertEqual(len(reloaded.sessions), 1)
            loaded = reloaded.get_session(s1.id)
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(len(loaded.messages), 2)
            self.assertTrue(loaded.title.startswith("Masaüstünde ahmet kayar"))

            # Silme testi
            self.assertTrue(reloaded.delete_session(s1.id))
            self.assertEqual(len(reloaded.sessions), 0)

    def test_ui_smoke_offscreen(self) -> None:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PySide6.QtWidgets import QApplication

        from core.config import APP_ICON_ICO, APP_ICON_PNG, AppConfig
        from ui.main_window import MainWindow, _is_api_key_auth_error
        from ui.settings_dialog import ApiKeyRecoveryDialog, SettingsDialog
        from ui.styles import _hex_to_colorref, apply_windows_titlebar_theme, get_stylesheet, is_light_theme, set_active_theme
        self.assertEqual(_hex_to_colorref("#151A26"), 0x00261A15)
        self.assertEqual(_hex_to_colorref("#F3F6FB"), 0x00FBF6F3)
        from ui.widgets import (
            AIOrbWidget,
            AnimatedMicButton,
            AnimatedMuteButton,
            AssistantMessageWidget,
            DiagnosticCard,
            SoftButton,
            ThinkingBubbleWidget,
            UserMessageWidget,
        )

        self.assertTrue(_is_api_key_auth_error("401 UNAUTHENTICATED: API_KEY_INVALID"))
        self.assertFalse(_is_api_key_auth_error("[Errno 11001] getaddrinfo failed"))
        self.assertFalse(_is_api_key_auth_error("503 UNAVAILABLE"))

        self.assertTrue(APP_ICON_PNG.exists())
        self.assertTrue(APP_ICON_ICO.exists())

        app = QApplication.instance() or QApplication([])
        set_active_theme("dark")
        app.setStyleSheet(get_stylesheet("dark"))

        soft_btn = SoftButton("Test Butonu")
        soft_btn.resize(120, 40)
        soft_btn._on_hover_val(0.6)
        soft_btn._on_ripple_val(0.4)
        self.assertIsNotNone(soft_btn.grab())

        orb = AIOrbWidget(size=64)
        orb.set_mode("speaking")
        self.assertIsNotNone(orb)

        mic_btn = AnimatedMicButton()
        mic_btn.set_recording_state(True)
        mic_btn.set_recording_state(False)

        mute_btn = AnimatedMuteButton()
        mute_btn.set_speaking_state(True)
        self.assertTrue(mute_btn.isEnabled())
        self.assertIsNotNone(mute_btn.grab())
        mute_btn.set_speaking_state(False)
        self.assertFalse(mute_btn.isEnabled())

        thinking = ThinkingBubbleWidget("Test analizi")
        thinking.set_status_text("Klasör oluşturuluyor")
        self.assertIsNotNone(thinking)

        config = AppConfig()
        self.assertFalse(config.show_permission_page_on_startup)
        win = MainWindow(config)
        self.assertEqual(win.stack.count(), 2)
        # Varsayılan olarak doğrudan ana sayfa (index 1) açılmalı
        self.assertEqual(win.stack.currentIndex(), 1)

        # Geçici bir geçmiş deposu ile geçmiş sohbet yükleme/yeni sohbet testi
        with tempfile.TemporaryDirectory() as tmp:
            from core.chat_history import ChatHistoryStore

            win.history_store = ChatHistoryStore(storage_path=Path(tmp) / "history.json")
            s = win.history_store.create_session("D diski temizliği")
            win.history_store.append_user_message(s.id, "D diski temizliği")
            win.history_store.append_assistant_message(
                s.id,
                spoken_text="Özet",
                display_markdown="### D Diski",
                steps=["Adım 1"],
                diagnostics=[],
            )
            win._refresh_history_sidebar()
            win._load_history_session(s.id)
            self.assertEqual(win._current_session_id, s.id)
            self.assertEqual(len(win.ai_engine.history), 2)
            # Sohbet arama filtresi testi
            win.history_search_input.setText("temizliği")
            self.assertGreaterEqual(win.history_list_layout.count(), 2)
            win.history_search_input.setText("")
            # Bağımsız canlı telemetri widget güncelleme ve tıklama sinyali testi
            from ui.widgets import LiveTelemetryWidget

            tele = LiveTelemetryWidget()
            tele.update_snapshot(
                {
                    "cpu_percent": 15.0,
                    "ram_percent": 54.0,
                    "ram_used_gb": 8.6,
                    "ram_total_gb": 16.0,
                    "battery": {"percent": 98.0, "power_plugged": True},
                    "drives": [{"drive": "C:", "free_gb": 280.0, "total_gb": 475.0, "percent_used": 41.0}],
                }
            )
            emitted_prompts = []
            tele.prompt_requested.connect(emitted_prompts.append)
            tele.bat_ring.clicked.emit()
            self.assertEqual(len(emitted_prompts), 1)
            win._start_new_chat()
            self.assertIsNone(win._current_session_id)
            self.assertEqual(len(win.ai_engine.history), 0)

        # Yardımcı bileşenler sorunsuz oluşturulabiliyor mu?
        diag_card = DiagnosticCard(
            {
                "card_type": "battery",
                "has_battery": True,
                "percent": 82.0,
                "power_plugged": True,
                "charging_state": "Prize takılı",
                "estimated_time_remaining": "Prize takılı (sınırsız)",
                "battery_health_percent": 91.2,
                "health_comment": "Çok iyi durumda",
            }
        )
        self.assertIsNotNone(diag_card)

        user_msg = UserMessageWidget("D diskimi nasıl temizlerim?", via_voice=True)
        self.assertIsNotNone(user_msg)

        asst_msg = AssistantMessageWidget(
            spoken_text="D diskinizi güvenli şekilde temizlemek için adımları ekrana yazdım.",
            display_markdown="### D Diski Temizliği\nGüvenli adımlar aşağıdadır.",
            steps=["Disk Temizleme aracını açın", "Gereksiz büyük dosyaları gözden geçirin"],
            diagnostics=[{"card_type": "drives", "drives": []}],
            used_screen=True,
        )
        self.assertIsNotNone(asst_msg)

        action_card = DiagnosticCard(
            {
                "card_type": "action_result",
                "success": True,
                "action_title": "Klasör Oluşturuldu",
                "path": str(ROOT_DIR),
                "message": "Klasör başarıyla oluşturuldu.",
            }
        )
        self.assertIsNotNone(action_card)

        search_card = DiagnosticCard(
            {
                "card_type": "search_results",
                "query": "rapor",
                "found": True,
                "count": 1,
                "elapsed_ms": 42,
                "results": [
                    {
                        "name": "README.md",
                        "path": str(ROOT_DIR / "README.md"),
                        "parent": str(ROOT_DIR),
                        "type": "Dosya",
                        "size_human": "2.4 KB",
                    }
                ],
            }
        )
        self.assertIsNotNone(search_card)

        # Kenar çubuğunda Sohbet Geçmişi yanında eski '+ Yeni' butonu olmamalı ve sürüm etiketi görünmeli
        self.assertTrue(all(btn.text().strip() != "+ Yeni" for btn in win.findChildren(SoftButton)))
        from core.config import APP_VERSION
        self.assertEqual(win.version_lbl.text(), f"v{APP_VERSION}")

        settings = SettingsDialog(config, win)
        self.assertIsNotNone(settings)
        # API anahtarı alanları Ayarlar penceresinde gizli olmalı
        self.assertFalse(hasattr(settings, "api_input"))
        self.assertFalse(hasattr(settings, "el_api_input"))
        # Ayarlar penceresinde sağdan taşma/kırpılma olmamalı (hem Edge hem ElevenLabs modunda)
        from PySide6.QtWidgets import QScrollArea
        settings.show()
        app.processEvents()
        scroll = settings.findChild(QScrollArea)
        self.assertIsNotNone(scroll)
        assert scroll is not None
        self.assertLessEqual(scroll.widget().width(), scroll.viewport().width())
        # ElevenLabs seçilince ElevenLabs panelinin görünür, Edge panelinin gizli olduğunu doğrula
        el_idx = settings.provider_combo.findData("elevenlabs")
        self.assertGreaterEqual(el_idx, 0)
        settings.provider_combo.setCurrentIndex(el_idx)
        app.processEvents()
        self.assertFalse(settings.el_panel.isHidden())
        self.assertTrue(settings.edge_panel.isHidden())
        self.assertLessEqual(scroll.widget().width(), scroll.viewport().width())
        settings.close()

        # Başlangıç API kurtarma penceresi testi
        recovery = ApiKeyRecoveryDialog(config, "Test uyarısı", require_gemini=True, require_elevenlabs=True, parent=win)
        self.assertIsNotNone(recovery.gemini_input)
        self.assertIsNotNone(recovery.el_input)
        recovery.close()

        # Aydınlık ve koyu tema canlı geçiş testi + ikon-only tema düğmesi kontrolü
        self.assertEqual(win.theme_toggle_btn.text(), "")
        win.apply_theme("light")
        self.assertTrue(is_light_theme())
        self.assertTrue(win.theme_toggle_btn._light_mode)
        win.apply_theme("dark")
        self.assertFalse(is_light_theme())
        self.assertFalse(win.theme_toggle_btn._light_mode)
        win.close()


if __name__ == "__main__":
    unittest.main()
