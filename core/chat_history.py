"""Yerel sohbet geçmişi (chat_history.json) kalıcı kayıt ve yönetim modülü."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Optional

from core.config import BASE_DIR

CHAT_HISTORY_FILE = BASE_DIR / "chat_history.json"


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _make_title(first_prompt: str, max_len: int = 38) -> str:
    cleaned = " ".join((first_prompt or "").strip().split())
    if not cleaned:
        return "Yeni Sohbet"
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


def format_session_time(iso_str: str) -> str:
    """Sohbet zamanını okunabilir kısa Türkçe tarihe çevirir (bugünse saat, eskiyse gün.ay)."""
    try:
        dt = datetime.fromisoformat(iso_str)
        now = datetime.now()
        if dt.date() == now.date():
            return dt.strftime("%H:%M")
        return dt.strftime("%d.%m %H:%M")
    except Exception:
        return ""


@dataclass
class ChatSession:
    """Tek bir sohbet oturumu ve içindeki kullanıcı/asistan mesajları."""

    id: str
    title: str
    created_at: str
    updated_at: str
    messages: list[dict[str, Any]] = field(default_factory=list)


class ChatHistoryStore:
    """Tüm sohbet oturumlarını yerel JSON dosyasında güvenle saklar."""

    def __init__(self, storage_path=CHAT_HISTORY_FILE) -> None:
        self.storage_path = storage_path
        self.sessions: list[ChatSession] = []
        self.load()

    def load(self) -> None:
        self.sessions = []
        if not self.storage_path.exists():
            return
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                return
            for item in raw:
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                self.sessions.append(
                    ChatSession(
                        id=str(item["id"]),
                        title=str(item.get("title") or "Sohbet"),
                        created_at=str(item.get("created_at") or _now_iso()),
                        updated_at=str(item.get("updated_at") or _now_iso()),
                        messages=list(item.get("messages") or []),
                    )
                )
            self.sessions.sort(key=lambda s: s.updated_at, reverse=True)
        except (json.JSONDecodeError, OSError):
            self.sessions = []

    def save(self) -> None:
        self.sessions.sort(key=lambda s: s.updated_at, reverse=True)
        # Makul sınır: en güncel 60 sohbeti tut
        payload = [asdict(s) for s in self.sessions[:60]]
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.storage_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def create_session(self, first_prompt: str = "") -> ChatSession:
        now = _now_iso()
        session = ChatSession(
            id=uuid.uuid4().hex[:12],
            title=_make_title(first_prompt),
            created_at=now,
            updated_at=now,
            messages=[],
        )
        self.sessions.insert(0, session)
        self.save()
        return session

    def get_session(self, session_id: str) -> Optional[ChatSession]:
        for s in self.sessions:
            if s.id == session_id:
                return s
        return None

    def append_user_message(
        self,
        session_id: str,
        text: str,
        via_voice: bool = False,
        used_screen: bool = False,
    ) -> Optional[ChatSession]:
        session = self.get_session(session_id)
        if session is None:
            return None
        if not session.messages or session.title == "Yeni Sohbet":
            session.title = _make_title(text)
        session.messages.append(
            {
                "role": "user",
                "text": text,
                "via_voice": bool(via_voice),
                "used_screen": bool(used_screen),
                "timestamp": datetime.now().strftime("%H:%M"),
            }
        )
        session.updated_at = _now_iso()
        self.save()
        return session

    def append_assistant_message(
        self,
        session_id: str,
        spoken_text: str,
        display_markdown: str,
        steps: list[str],
        diagnostics: list[dict[str, Any]],
        used_screen: bool = False,
    ) -> Optional[ChatSession]:
        session = self.get_session(session_id)
        if session is None:
            return None
        session.messages.append(
            {
                "role": "assistant",
                "spoken_text": spoken_text,
                "display_markdown": display_markdown,
                "steps": list(steps or []),
                "diagnostics": list(diagnostics or []),
                "used_screen": bool(used_screen),
                "timestamp": datetime.now().strftime("%H:%M"),
            }
        )
        session.updated_at = _now_iso()
        self.save()
        return session

    def delete_session(self, session_id: str) -> bool:
        before = len(self.sessions)
        self.sessions = [s for s in self.sessions if s.id != session_id]
        if len(self.sessions) != before:
            self.save()
            return True
        return False

    def clear_all(self) -> None:
        self.sessions.clear()
        self.save()
