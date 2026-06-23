import json
from datetime import date

import httpx
import pytest

from app import telegram
from app.config import settings
from app.models import Note
from app.routers.internal import build_reminder_text


def _mock_client(monkeypatch, handler):
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    telegram._bot_username_cache.clear()
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        telegram,
        "_build_client",
        lambda: httpx.Client(
            transport=transport, base_url="https://api.telegram.org/bottest-token"
        ),
    )


def test_send_message_success(monkeypatch):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"ok": True, "result": {}})

    _mock_client(monkeypatch, handler)
    assert telegram.send_message("123", "hi") is True
    assert seen["body"] == {"chat_id": "123", "text": "hi"}
    assert seen["url"].endswith("/sendMessage")


def test_send_message_no_token_is_noop(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    assert telegram.send_message("123", "hi") is False


def test_send_message_raises_on_http_error(monkeypatch):
    _mock_client(monkeypatch, lambda request: httpx.Response(500, json={"ok": False}))
    with pytest.raises(httpx.HTTPStatusError):
        telegram.send_message("123", "hi")


def test_get_updates_returns_result(monkeypatch):
    _mock_client(
        monkeypatch,
        lambda request: httpx.Response(200, json={"ok": True, "result": [{"update_id": 5}]}),
    )
    assert telegram.get_updates(0) == [{"update_id": 5}]


def test_get_updates_not_ok_returns_empty(monkeypatch):
    _mock_client(
        monkeypatch,
        lambda request: httpx.Response(200, json={"ok": False, "description": "boom"}),
    )
    assert telegram.get_updates(0) == []


def test_get_updates_no_token_is_noop(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    assert telegram.get_updates(0) == []


def test_get_bot_username_resolves_and_caches(monkeypatch):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, json={"ok": True, "result": {"username": "my_bot"}})

    _mock_client(monkeypatch, handler)
    assert telegram.get_bot_username() == "my_bot"
    # Second call is served from cache — no extra getMe request.
    assert telegram.get_bot_username() == "my_bot"
    assert calls["n"] == 1


def test_get_bot_username_no_token(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    telegram._bot_username_cache.clear()
    assert telegram.get_bot_username() == ""


def test_get_bot_username_swallows_http_error(monkeypatch):
    _mock_client(monkeypatch, lambda request: httpx.Response(401, json={"ok": False}))
    assert telegram.get_bot_username() == ""


def test_build_reminder_text_includes_title_date_and_truncates():
    note = Note(title="Pay rent", content="x" * 250, note_date=date(2026, 6, 23))
    text = build_reminder_text(note)
    assert "Pay rent" in text
    assert "2026-06-23" in text
    assert text.endswith("…")  # long content snippet truncated


def test_build_reminder_text_without_content_or_date():
    note = Note(title="Bare", content="", note_date=None)
    assert build_reminder_text(note) == "🔔 Reminder: Bare"
