"""Tests for the Telegram client using httpx.MockTransport (no network)."""

import json

import httpx
import pytest

from app.telegram import TelegramClient, TelegramError


def _client(handler) -> TelegramClient:
    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport)
    return TelegramClient(token="test:token", http_client=http)


class TestSendMessage:
    def test_sends_post_with_correct_chat_id_and_text(self):
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path.endswith("/sendMessage")
            assert request.method == "POST"
            payload = json.loads(request.read())
            assert payload["chat_id"] == 42
            assert payload["text"] == "Hello"
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

        _client(handler).send_message(chat_id=42, text="Hello")

    def test_returns_none_on_success(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

        result = _client(handler).send_message(chat_id=1, text="x")
        assert result is None


class TestGetUpdates:
    def test_returns_result_list(self):
        expected = [{"update_id": 1, "message": {"text": "hi"}}]

        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path.endswith("/getUpdates")
            assert request.method == "GET"
            return httpx.Response(200, json={"ok": True, "result": expected})

        result = _client(handler).get_updates(offset=0, timeout=2)
        assert result == expected

    def test_passes_offset_and_timeout_params(self):
        def handler(request: httpx.Request) -> httpx.Response:
            assert "offset=5" in str(request.url)
            assert "timeout=10" in str(request.url)
            return httpx.Response(200, json={"ok": True, "result": []})

        _client(handler).get_updates(offset=5, timeout=10)


class TestGetMe:
    def test_returns_result(self):
        bot_info = {"id": 123, "first_name": "TestBot", "username": "test_bot"}

        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path.endswith("/getMe")
            assert request.method == "GET"
            return httpx.Response(200, json={"ok": True, "result": bot_info})

        result = _client(handler).get_me()
        assert result == bot_info


class TestErrors:
    def test_http_error_raises_telegram_error(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(401, json={"ok": False, "description": "Unauthorized"})

        with pytest.raises(TelegramError):
            _client(handler).get_me()

    def test_ok_false_raises_telegram_error(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"ok": False, "description": "Bad Request"})

        with pytest.raises(TelegramError):
            _client(handler).send_message(chat_id=1, text="x")
