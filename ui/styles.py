"""Soft Koyu (Dark) ve Soft Aydınlık (Light) tema QSS stilleri, renk paleti ve Markdown -> HTML dönüştürücü."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import os

import markdown

_ACTIVE_THEME = "dark"


def set_active_theme(theme: str) -> None:
    global _ACTIVE_THEME
    _ACTIVE_THEME = "light" if (theme or "").strip().lower() == "light" else "dark"


def get_active_theme() -> str:
    return _ACTIVE_THEME


def is_light_theme() -> bool:
    return _ACTIVE_THEME == "light"


THEME_PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "text_primary": "#EFF4FC",
        "text_body": "#DCE5F2",
        "text_secondary": "#CBD5E1",
        "text_muted": "#8A9AB5",
        "accent_title": "#A5C8FA",
        "accent_link": "#93C5FD",
        "accent_code": "#93D5FB",
        "code_bg": "#131926",
        "ok_text": "#86EFAC",
        "warn_text": "#FCD396",
        "err_text": "#F7A8B6",
        "search_row_bg": "#182030",
        "search_row_border": "rgba(203, 213, 225, 0.09)",
        "empty_bg": "#182030",
        "empty_border": "rgba(203, 213, 225, 0.16)",
        "divider": "rgba(203, 213, 225, 0.08)",
        "live_pill_bg": "rgba(110, 231, 183, 0.12)",
        "live_pill_border": "rgba(110, 231, 183, 0.28)",
        "live_pill_text": "#86EFAC",
    },
    "light": {
        "text_primary": "#1E293B",
        "text_body": "#2B394F",
        "text_secondary": "#475569",
        "text_muted": "#64748B",
        "accent_title": "#4361D8",
        "accent_link": "#4F46E5",
        "accent_code": "#3B5BDB",
        "code_bg": "#EEF2FA",
        "ok_text": "#0F766E",
        "warn_text": "#B45309",
        "err_text": "#BE123C",
        "search_row_bg": "#F4F7FC",
        "search_row_border": "rgba(100, 116, 139, 0.18)",
        "empty_bg": "#F2F5FB",
        "empty_border": "rgba(100, 116, 139, 0.24)",
        "divider": "rgba(100, 116, 139, 0.14)",
        "live_pill_bg": "rgba(16, 185, 129, 0.12)",
        "live_pill_border": "rgba(16, 185, 129, 0.34)",
        "live_pill_text": "#0F766E",
    },
}


def theme_color(key: str) -> str:
    return THEME_PALETTES[_ACTIVE_THEME][key]


DARK_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #11151E;
    color: #E8EEF6;
    font-family: "Segoe UI", "Segoe UI Variable", "Inter", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #DCE5F2;
    font-family: "Segoe UI", "Segoe UI Variable", "Inter", sans-serif;
}

QScrollArea {
    border: none;
    background-color: transparent;
}

QWidget#ChatViewport, QWidget#ChatCanvas {
    background-color: #11151E;
}

QWidget#HistoryViewport, QWidget#HistoryCanvas {
    background-color: #151A26;
}

QWidget#PermissionViewport, QWidget#PermissionCanvas {
    background-color: #11151E;
}

QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 4px 1px;
}
QScrollBar::handle:vertical {
    background: rgba(148, 163, 184, 0.25);
    border-radius: 3px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(139, 148, 248, 0.48);
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QFrame#Sidebar {
    background-color: #151A26;
    border-right: 1px solid rgba(203, 213, 225, 0.08);
}

QFrame#TopBar {
    background-color: #161C29;
    border-bottom: 1px solid rgba(203, 213, 225, 0.08);
}

QFrame#InputDock {
    background-color: #131823;
    border-top: 1px solid rgba(203, 213, 225, 0.07);
}

QFrame#InputCapsule {
    background-color: #1B2232;
    border: 1px solid rgba(165, 180, 252, 0.22);
    border-radius: 18px;
}

QFrame#Card {
    background-color: #1A2130;
    border: 1px solid rgba(203, 213, 225, 0.10);
    border-radius: 16px;
}

QFrame#HeroCard {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #182030,
        stop:0.55 #1C2336,
        stop:1 #222338
    );
    border: 1px solid rgba(165, 180, 252, 0.20);
    border-radius: 22px;
}

QFrame#PermissionCard {
    background-color: #1A2130;
    border: 1px solid rgba(203, 213, 225, 0.11);
    border-radius: 16px;
}

QFrame#PermissionCard[granted="true"] {
    border: 1px solid rgba(110, 231, 183, 0.45);
    background-color: #18272B;
}

QFrame#UserBubble {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #354778,
        stop:1 #4A4582
    );
    border: 1px solid rgba(180, 190, 254, 0.30);
    border-radius: 18px;
}

QFrame#AssistantBubble {
    background-color: #1A2130;
    border: 1px solid rgba(165, 180, 252, 0.14);
    border-radius: 18px;
}

QFrame#ThinkingBubble {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 #1A2233,
        stop:1 #23243B
    );
    border: 1px solid rgba(165, 180, 252, 0.28);
    border-radius: 16px;
}

QFrame#DiagnosticCard {
    background-color: #141A27;
    border: 1px solid rgba(147, 197, 253, 0.16);
    border-radius: 13px;
}

QFrame#StepsBox {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #161F30,
        stop:1 #1D2236
    );
    border: 1px solid rgba(147, 197, 253, 0.22);
    border-radius: 14px;
}

QLabel#TitleLarge {
    font-size: 23px;
    font-weight: 700;
    color: #EFF4FB;
}

QLabel#TitleMedium {
    font-size: 16px;
    font-weight: 700;
    color: #EFF4FB;
}

QLabel#SectionLabel {
    font-size: 10.5px;
    font-weight: 700;
    color: #7B8BA6;
    letter-spacing: 0.9px;
}

QLabel#MutedText {
    color: #97A6BC;
    font-size: 12px;
}

QLabel#BrandPill {
    background-color: rgba(165, 180, 252, 0.14);
    color: #C7D2FE;
    border: 1px solid rgba(165, 180, 252, 0.28);
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 700;
}

QLabel#VersionBadge {
    background-color: rgba(148, 163, 184, 0.10);
    color: #7E8FA8;
    border: 1px solid rgba(203, 213, 225, 0.10);
    border-radius: 7px;
    padding: 1px 7px;
    font-size: 10px;
    font-weight: 600;
}

QLabel#BadgeOk {
    background-color: rgba(110, 231, 183, 0.13);
    color: #86EFAC;
    border: 1px solid rgba(110, 231, 183, 0.34);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#BadgeWarn {
    background-color: rgba(251, 207, 134, 0.14);
    color: #FCD396;
    border: 1px solid rgba(251, 207, 134, 0.34);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#BadgeErr {
    background-color: rgba(240, 138, 155, 0.14);
    color: #F7A8B6;
    border: 1px solid rgba(240, 138, 155, 0.34);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#BadgeNeutral {
    background-color: rgba(148, 163, 184, 0.11);
    color: #CBD5E1;
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton {
    background-color: #1F2738;
    color: #DCE5F2;
    border: 1px solid rgba(203, 213, 225, 0.13);
    border-radius: 12px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #263046;
    border-color: rgba(165, 180, 252, 0.38);
    color: #F8FAFC;
}
QPushButton:pressed {
    background-color: #1B2333;
}
QPushButton:disabled {
    background-color: #171D2B;
    color: #5C6B82;
    border-color: rgba(203, 213, 225, 0.06);
}

QPushButton#PrimaryButton {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #5C7DF0,
        stop:0.55 #757CEF,
        stop:1 #927EEB
    );
    color: #FFFFFF;
    border: 1px solid rgba(199, 210, 254, 0.38);
    border-radius: 13px;
    padding: 10px 18px;
    font-weight: 700;
}
QPushButton#PrimaryButton:hover {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #6E8DF5,
        stop:0.55 #858BF4,
        stop:1 #A08EF0
    );
}
QPushButton#PrimaryButton:pressed {
    background: #5371DE;
}

QPushButton#SuccessButton {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #3CA88C,
        stop:1 #4AB3A8
    );
    color: #FFFFFF;
    border: 1px solid rgba(153, 246, 228, 0.35);
    border-radius: 12px;
    padding: 8px 14px;
    font-weight: 700;
}
QPushButton#SuccessButton:hover {
    background: #48BA9D;
}

QPushButton#DangerButton {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #CF6579,
        stop:1 #DC758A
    );
    color: #FFFFFF;
    border: 1px solid rgba(253, 186, 198, 0.38);
    border-radius: 12px;
    padding: 7px 14px;
    font-weight: 700;
}
QPushButton#DangerButton:hover {
    background: #DC7488;
}

QPushButton#MicButton {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #232F49,
        stop:1 #2B3052
    );
    color: #EEF4FC;
    border: 1.5px solid rgba(147, 197, 253, 0.55);
    border-radius: 22px;
    padding: 10px 18px;
    font-size: 13px;
    font-weight: 700;
    min-height: 24px;
}
QPushButton#MicButton:hover {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #354B78,
        stop:1 #4A4A88
    );
    border-color: #BAE6FD;
}
QPushButton#MicButton[recording="true"] {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #CE6378,
        stop:1 #DE768B
    );
    border: 2px solid #FBC4CF;
    color: #FFFFFF;
}

QPushButton#PillToggle {
    background-color: #1A2130;
    color: #97A6BC;
    border: 1px solid rgba(203, 213, 225, 0.11);
    border-radius: 12px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 600;
    text-align: left;
}
QPushButton#PillToggle:hover {
    border-color: rgba(165, 180, 252, 0.35);
    color: #E2E8F0;
}
QPushButton#PillToggle:checked {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(110, 231, 183, 0.14),
        stop:1 rgba(125, 211, 252, 0.10)
    );
    color: #86EFAC;
    border: 1px solid rgba(110, 231, 183, 0.40);
}

QPushButton#SmallActionBtn {
    background-color: #1E2638;
    color: #CBD5E1;
    border: 1px solid rgba(203, 213, 225, 0.13);
    border-radius: 10px;
    padding: 5px 10px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton#SmallActionBtn:hover {
    background-color: #27324A;
    border-color: rgba(147, 197, 253, 0.38);
    color: #FFFFFF;
}

QPushButton#HeroChip {
    background-color: rgba(31, 39, 56, 0.88);
    color: #D5E0EE;
    border: 1px solid rgba(165, 180, 252, 0.22);
    border-radius: 13px;
    padding: 10px 14px;
    font-size: 12px;
    font-weight: 500;
    text-align: left;
}
QPushButton#HeroChip:hover {
    background-color: rgba(107, 138, 253, 0.18);
    border-color: rgba(147, 197, 253, 0.55);
    color: #FFFFFF;
}

QPushButton#HistoryDeleteBtn {
    background-color: transparent;
    color: #7B8BA6;
    border: none;
    border-radius: 6px;
    padding: 2px 5px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#HistoryDeleteBtn:hover {
    background-color: rgba(240, 138, 155, 0.18);
    color: #F7A8B6;
}

QLineEdit#HistorySearch {
    background-color: #19202F;
    color: #E2E8F0;
    border: 1px solid rgba(203, 213, 225, 0.11);
    border-radius: 10px;
    padding: 5px 10px;
    font-size: 11.5px;
}
QLineEdit#HistorySearch:focus {
    background-color: #1D2638;
    border: 1px solid rgba(147, 197, 253, 0.45);
}

QLineEdit, QPlainTextEdit, QComboBox {
    background-color: #141A26;
    color: #EEF4FC;
    border: 1px solid rgba(203, 213, 225, 0.16);
    border-radius: 11px;
    padding: 8px 11px;
    selection-background-color: #5C7DF0;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
    border: 1px solid rgba(147, 197, 253, 0.65);
}

QPlainTextEdit#CapsuleInput {
    background-color: transparent;
    border: none;
    padding: 8px 6px;
    color: #EEF4FC;
    font-size: 13.5px;
}
QPlainTextEdit#CapsuleInput:focus {
    border: none;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background-color: #1A2130;
    color: #EEF4FC;
    border: 1px solid rgba(165, 180, 252, 0.28);
    selection-background-color: #5C7DF0;
}

QCheckBox {
    spacing: 8px;
    color: #DCE5F2;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid rgba(148, 163, 184, 0.35);
    background-color: #141A26;
}
QCheckBox::indicator:checked {
    background-color: #6B8AFD;
    border-color: #A5B4FC;
}

QProgressBar {
    background-color: #232C40;
    border: none;
    border-radius: 4px;
    height: 7px;
    text-align: center;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7DD3FC, stop:1 #A5B4FC);
    border-radius: 4px;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #232C40;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #8B94F8;
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 8px;
}
"""


LIGHT_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #F3F6FB;
    color: #1E293B;
    font-family: "Segoe UI", "Segoe UI Variable", "Inter", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #263449;
    font-family: "Segoe UI", "Segoe UI Variable", "Inter", sans-serif;
}

QScrollArea {
    border: none;
    background-color: transparent;
}

QWidget#ChatViewport, QWidget#ChatCanvas {
    background-color: #F3F6FB;
}

QWidget#HistoryViewport, QWidget#HistoryCanvas {
    background-color: #EAEFF8;
}

QWidget#PermissionViewport, QWidget#PermissionCanvas {
    background-color: #F3F6FB;
}

QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 4px 1px;
}
QScrollBar::handle:vertical {
    background: rgba(100, 116, 139, 0.28);
    border-radius: 3px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(91, 124, 250, 0.50);
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QFrame#Sidebar {
    background-color: #EAEFF8;
    border-right: 1px solid rgba(100, 116, 139, 0.16);
}

QFrame#TopBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid rgba(100, 116, 139, 0.14);
}

QFrame#InputDock {
    background-color: #F6F8FC;
    border-top: 1px solid rgba(100, 116, 139, 0.14);
}

QFrame#InputCapsule {
    background-color: #FFFFFF;
    border: 1px solid rgba(99, 102, 241, 0.26);
    border-radius: 18px;
}

QFrame#Card {
    background-color: #FFFFFF;
    border: 1px solid rgba(100, 116, 139, 0.15);
    border-radius: 16px;
}

QFrame#HeroCard {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #FFFFFF,
        stop:0.55 #F8FAFF,
        stop:1 #F3F2FF
    );
    border: 1px solid rgba(99, 102, 241, 0.20);
    border-radius: 22px;
}

QFrame#PermissionCard {
    background-color: #FFFFFF;
    border: 1px solid rgba(100, 116, 139, 0.16);
    border-radius: 16px;
}

QFrame#PermissionCard[granted="true"] {
    border: 1px solid rgba(16, 185, 129, 0.50);
    background-color: #F0FDF8;
}

QFrame#UserBubble {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #5574EE,
        stop:1 #776CEB
    );
    border: 1px solid rgba(129, 140, 248, 0.45);
    border-radius: 18px;
}

QFrame#AssistantBubble {
    background-color: #FFFFFF;
    border: 1px solid rgba(100, 116, 139, 0.16);
    border-radius: 18px;
}

QFrame#ThinkingBubble {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 #FFFFFF,
        stop:1 #F3F5FF
    );
    border: 1px solid rgba(99, 102, 241, 0.28);
    border-radius: 16px;
}

QFrame#DiagnosticCard {
    background-color: #F6F8FC;
    border: 1px solid rgba(99, 102, 241, 0.16);
    border-radius: 13px;
}

QFrame#StepsBox {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #F5F8FF,
        stop:1 #F4F3FF
    );
    border: 1px solid rgba(99, 102, 241, 0.22);
    border-radius: 14px;
}

QLabel#TitleLarge {
    font-size: 23px;
    font-weight: 700;
    color: #1E293B;
}

QLabel#TitleMedium {
    font-size: 16px;
    font-weight: 700;
    color: #1E293B;
}

QLabel#SectionLabel {
    font-size: 10.5px;
    font-weight: 700;
    color: #64748B;
    letter-spacing: 0.9px;
}

QLabel#MutedText {
    color: #64748B;
    font-size: 12px;
}

QLabel#BrandPill {
    background-color: rgba(91, 124, 250, 0.13);
    color: #4F46E5;
    border: 1px solid rgba(91, 124, 250, 0.28);
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 700;
}

QLabel#VersionBadge {
    background-color: rgba(100, 116, 139, 0.10);
    color: #64748B;
    border: 1px solid rgba(100, 116, 139, 0.18);
    border-radius: 7px;
    padding: 1px 7px;
    font-size: 10px;
    font-weight: 600;
}

QLabel#BadgeOk {
    background-color: rgba(16, 185, 129, 0.12);
    color: #0F766E;
    border: 1px solid rgba(16, 185, 129, 0.34);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#BadgeWarn {
    background-color: rgba(245, 158, 11, 0.13);
    color: #B45309;
    border: 1px solid rgba(245, 158, 11, 0.34);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#BadgeErr {
    background-color: rgba(225, 29, 72, 0.10);
    color: #BE123C;
    border: 1px solid rgba(225, 29, 72, 0.28);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#BadgeNeutral {
    background-color: rgba(100, 116, 139, 0.10);
    color: #475569;
    border: 1px solid rgba(100, 116, 139, 0.22);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton {
    background-color: #FFFFFF;
    color: #263449;
    border: 1px solid rgba(100, 116, 139, 0.20);
    border-radius: 12px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #F4F7FE;
    border-color: rgba(91, 124, 250, 0.45);
    color: #1E293B;
}
QPushButton:pressed {
    background-color: #E8EEFA;
}
QPushButton:disabled {
    background-color: #EEF2F8;
    color: #94A3B8;
    border-color: rgba(100, 116, 139, 0.12);
}

QPushButton#PrimaryButton {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #5574EE,
        stop:0.55 #6E74EE,
        stop:1 #8B75EB
    );
    color: #FFFFFF;
    border: 1px solid rgba(129, 140, 248, 0.45);
    border-radius: 13px;
    padding: 10px 18px;
    font-weight: 700;
}
QPushButton#PrimaryButton:hover {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #6582F2,
        stop:0.55 #7D82F2,
        stop:1 #9883EE
    );
}

QPushButton#SuccessButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #10B981, stop:1 #14B8A6);
    color: #FFFFFF;
    border: 1px solid rgba(16, 185, 129, 0.40);
    border-radius: 12px;
    padding: 8px 14px;
    font-weight: 700;
}

QPushButton#DangerButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #D6677B, stop:1 #E1788D);
    color: #FFFFFF;
    border: 1px solid rgba(225, 120, 141, 0.45);
    border-radius: 12px;
    padding: 7px 14px;
    font-weight: 700;
}

QPushButton#MicButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #EEF3FF, stop:1 #F1EEFF);
    color: #3B4FC4;
    border: 1.5px solid rgba(91, 124, 250, 0.48);
    border-radius: 22px;
    padding: 10px 18px;
    font-size: 13px;
    font-weight: 700;
    min-height: 24px;
}
QPushButton#MicButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #E0EAFF, stop:1 #E6E0FF);
    border-color: #5B7CFA;
}
QPushButton#MicButton[recording="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #D6677B, stop:1 #E1788D);
    border: 2px solid #F9B8C5;
    color: #FFFFFF;
}

QPushButton#PillToggle {
    background-color: #FFFFFF;
    color: #64748B;
    border: 1px solid rgba(100, 116, 139, 0.16);
    border-radius: 12px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 600;
    text-align: left;
}
QPushButton#PillToggle:hover {
    border-color: rgba(91, 124, 250, 0.40);
    color: #1E293B;
}
QPushButton#PillToggle:checked {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(16, 185, 129, 0.13),
        stop:1 rgba(56, 189, 248, 0.10)
    );
    color: #0F766E;
    border: 1px solid rgba(16, 185, 129, 0.42);
}

QPushButton#SmallActionBtn {
    background-color: #F4F7FC;
    color: #334155;
    border: 1px solid rgba(100, 116, 139, 0.20);
    border-radius: 10px;
    padding: 5px 10px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton#SmallActionBtn:hover {
    background-color: #E9EFFB;
    border-color: rgba(91, 124, 250, 0.45);
    color: #1E293B;
}

QPushButton#HeroChip {
    background-color: #FFFFFF;
    color: #334155;
    border: 1px solid rgba(99, 102, 241, 0.20);
    border-radius: 13px;
    padding: 10px 14px;
    font-size: 12px;
    font-weight: 500;
    text-align: left;
}
QPushButton#HeroChip:hover {
    background-color: #EFF4FF;
    border-color: rgba(91, 124, 250, 0.55);
    color: #1E293B;
}

QPushButton#HistoryDeleteBtn {
    background-color: transparent;
    color: #94A3B8;
    border: none;
    border-radius: 6px;
    padding: 2px 5px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#HistoryDeleteBtn:hover {
    background-color: rgba(225, 29, 72, 0.12);
    color: #BE123C;
}

QLineEdit#HistorySearch {
    background-color: #FFFFFF;
    color: #1E293B;
    border: 1px solid rgba(100, 116, 139, 0.18);
    border-radius: 10px;
    padding: 5px 10px;
    font-size: 11.5px;
}
QLineEdit#HistorySearch:focus {
    border: 1px solid rgba(91, 124, 250, 0.55);
}

QLineEdit, QPlainTextEdit, QComboBox {
    background-color: #FFFFFF;
    color: #1E293B;
    border: 1px solid rgba(100, 116, 139, 0.24);
    border-radius: 11px;
    padding: 8px 11px;
    selection-background-color: #5B7CFA;
    selection-color: #FFFFFF;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
    border: 1px solid #5B7CFA;
}

QPlainTextEdit#CapsuleInput {
    background-color: transparent;
    border: none;
    padding: 8px 6px;
    color: #1E293B;
    font-size: 13.5px;
}
QPlainTextEdit#CapsuleInput:focus {
    border: none;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #1E293B;
    border: 1px solid rgba(99, 102, 241, 0.28);
    selection-background-color: #5B7CFA;
    selection-color: #FFFFFF;
}

QCheckBox {
    spacing: 8px;
    color: #334155;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid rgba(100, 116, 139, 0.40);
    background-color: #FFFFFF;
}
QCheckBox::indicator:checked {
    background-color: #5B7CFA;
    border-color: #5B7CFA;
}

QProgressBar {
    background-color: #E2E8F0;
    border: none;
    border-radius: 4px;
    height: 7px;
    text-align: center;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #60A5FA, stop:1 #818CF8);
    border-radius: 4px;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #DCE3F0;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #5B7CFA;
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 8px;
}
"""

APP_STYLESHEET = DARK_STYLESHEET


def get_stylesheet(theme: str | None = None) -> str:
    mode = (theme or _ACTIVE_THEME).strip().lower()
    return LIGHT_STYLESHEET if mode == "light" else DARK_STYLESHEET


def _hex_to_colorref(hex_color: str) -> int:
    """#RRGGBB rengini Windows DWM COLORREF (0x00BBGGRR) biçimine dönüştürür."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (b << 16) | (g << 8) | r


def apply_windows_titlebar_theme(widget, theme: str | None = None) -> bool:
    """Windows 10/11 yerel pencere başlık çubuğunu aktif Koyu/Aydınlık temaya göre boyar."""
    if os.name != "nt" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return False
    try:
        hwnd = int(widget.winId())
        if not hwnd:
            return False

        light = ((theme or _ACTIVE_THEME).strip().lower() == "light")
        dwmapi = ctypes.windll.dwmapi
        dwm_set = dwmapi.DwmSetWindowAttribute
        dwm_set.argtypes = [
            ctypes.wintypes.HWND,
            ctypes.wintypes.DWORD,
            ctypes.c_void_p,
            ctypes.wintypes.DWORD,
        ]
        dwm_set.restype = ctypes.c_long

        # 1) Koyu / Aydınlık başlık modu (min/max/kapat simge rengi + Win10/11 temel tema)
        dark_flag = ctypes.c_int(0 if light else 1)
        hr = dwm_set(hwnd, 20, ctypes.byref(dark_flag), ctypes.sizeof(dark_flag))
        if hr != 0:
            # Eski Windows 10 (1809/1903/1909) uyumluluk kodu
            dwm_set(hwnd, 19, ctypes.byref(dark_flag), ctypes.sizeof(dark_flag))

        # 2) Windows 11 özel başlık arka planı, metin ve çerçeve renkleri
        caption_hex = "#F3F6FB" if light else "#151A26"
        text_hex = "#1E293B" if light else "#E8EEF6"
        border_hex = "#D5DFEE" if light else "#263046"

        for attr_id, hex_val in ((35, caption_hex), (36, text_hex), (34, border_hex)):
            color_ref = ctypes.c_uint32(_hex_to_colorref(hex_val))
            dwm_set(hwnd, attr_id, ctypes.byref(color_ref), ctypes.sizeof(color_ref))

        # 3) Başlık çubuğu ve simgelerin anında yeniden çizilmesini tetikle
        user32 = ctypes.windll.user32
        user32.SetWindowPos.argtypes = [
            ctypes.wintypes.HWND,
            ctypes.wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
        ]
        swp_flags = 0x0001 | 0x0002 | 0x0004 | 0x0020  # NOSIZE | NOMOVE | NOZORDER | FRAMECHANGED
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, swp_flags)
        user32.RedrawWindow.argtypes = [
            ctypes.wintypes.HWND,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint,
        ]
        user32.RedrawWindow(hwnd, None, None, 0x0400 | 0x0001)  # RDW_FRAME | RDW_INVALIDATE
        return True
    except Exception:
        return False


def render_markdown_html(md_text: str, theme: str | None = None) -> str:
    """Markdown yanıtını aktif temaya (koyu/aydınlık) uygun temiz HTML'e çevirir."""
    light = ((theme or _ACTIVE_THEME).strip().lower() == "light")
    body_c = "#2B394F" if light else "#DCE5F2"
    heading_c = "#4361D8" if light else "#A5C8FA"
    code_bg = "#EEF2FA" if light else "#131926"
    code_c = "#3B5BDB" if light else "#93D5FB"
    pre_bg = "#F1F5FB" if light else "#121723"
    pre_c = "#1E3A8A" if light else "#C7E3FA"
    strong_c = "#0F172A" if light else "#F4F7FC"
    th_bg = "#EFF4FB" if light else "#171E2E"
    border_c = "#D6DFEE" if light else "#2A354D"

    html_body = markdown.markdown(
        md_text or "",
        extensions=["fenced_code", "tables", "nl2br"],
    )
    return f"""
    <style>
        body {{
            color: {body_c};
            font-family: "Segoe UI", sans-serif;
            font-size: 13px;
            line-height: 1.58;
        }}
        h1, h2, h3, h4 {{
            color: {heading_c};
            margin-top: 10px;
            margin-bottom: 6px;
        }}
        p {{
            margin-top: 4px;
            margin-bottom: 8px;
        }}
        ul, ol {{
            margin-top: 4px;
            margin-bottom: 8px;
            padding-left: 20px;
        }}
        li {{
            margin-bottom: 4px;
        }}
        code {{
            background-color: {code_bg};
            color: {code_c};
            padding: 2px 6px;
            border-radius: 5px;
            font-family: "Cascadia Code", "Consolas", monospace;
            font-size: 12px;
        }}
        pre {{
            background-color: {pre_bg};
            color: {pre_c};
            padding: 10px;
            border-radius: 9px;
            font-family: "Cascadia Code", "Consolas", monospace;
            font-size: 12px;
        }}
        strong {{
            color: {strong_c};
        }}
        table {{
            border-collapse: collapse;
            margin-top: 6px;
            margin-bottom: 8px;
            width: 100%;
        }}
        th, td {{
            border: 1px solid {border_c};
            padding: 5px 8px;
            text-align: left;
        }}
        th {{
            background-color: {th_bg};
            color: {heading_c};
        }}
    </style>
    {html_body}
    """
