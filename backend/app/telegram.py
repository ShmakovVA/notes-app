"""Thin synchronous Telegram Bot API client."""

import logging
from functools import lru_cache

import httpx

from .config import settings

log = logging.getLogger(__name__)


class TelegramError(Exception):
    """Raised when Telegram API returns a non-ok response."""


class TelegramClient:
    """Minimal Telegram Bot API client."""

    BASE_URL = "https://api.telegram.org/bot{token}/"

    def __init__(self, token: str, http_client: httpx.Client | None = None) -> None:
        self._base = self.BASE_URL.format(token=token)
        self._http = http_client or httpx.Client()

    def send_message(self, chat_id: int, text: str) -> None:
        self._request("POST", "sendMessage", json={"chat_id": chat_id, "text": text}, timeout=10)

    def get_updates(self, offset: int | None = None, timeout: int = 0) -> list[dict]:
        params: dict = {}
        if offset is not None:
            params["offset"] = offset
        if timeout > 0:
            params["timeout"] = timeout
        data = self._request("GET", "getUpdates", params=params, timeout=timeout + 5)
        return data.get("result", [])

    def get_me(self) -> dict:
        return self._request("GET", "getMe", timeout=10).get("result", {})

    def _request(
        self,
        http_method: str,
        method: str,
        params: dict | None = None,
        json: dict | None = None,
        timeout: int = 10,
    ) -> dict:
        url = self._base + method
        resp = self._http.request(http_method, url, params=params, json=json, timeout=timeout)

        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise TelegramError(str(exc)) from exc

        body: dict = resp.json()
        if not body.get("ok"):
            raise TelegramError(
                f"Telegram API returned ok=false for {method}: {body.get('description', 'no description')}"
            )
        return body


@lru_cache(maxsize=1)
def _resolve_bot_username() -> str | None:
    return TelegramClient(settings.telegram_bot_token).get_me().get("username")


def fetch_bot_username() -> str | None:
    if not settings.telegram_bot_token:
        return None
    try:
        return _resolve_bot_username()
    except Exception:
        log.warning("failed to fetch bot username", exc_info=True)
        return None
