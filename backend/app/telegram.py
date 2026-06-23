"""Thin, mockable Telegram Bot API client.

The only place that talks to Telegram over the network. Everything no-ops when no bot
token is configured, so the app and the test suite run without any Telegram setup.
"""

import logging

import httpx

from .config import settings

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org"
_TIMEOUT = 10.0

# Bot @username resolved from the token via getMe, cached per token (it never changes).
_bot_username_cache: dict[str, str] = {}


def _build_client() -> httpx.Client:
    """Build an httpx client scoped to the bot. Patched in tests with a MockTransport."""
    return httpx.Client(base_url=f"{API_BASE}/bot{settings.telegram_bot_token}", timeout=_TIMEOUT)


def is_configured() -> bool:
    return bool(settings.telegram_bot_token)


def send_message(chat_id: str, text: str) -> bool:
    """Send a message. Returns True on success, False when the bot is not configured.

    Raises ``httpx`` errors on transient failures so the caller can leave the work
    un-marked and retry on the next tick (no double-send).
    """
    if not is_configured():
        return False
    with _build_client() as client:
        resp = client.post("/sendMessage", json={"chat_id": chat_id, "text": text})
        resp.raise_for_status()
    return True


def get_me() -> dict:
    """Return the bot's own info (getMe). Empty dict when unconfigured.

    Raises ``httpx`` errors on transient failures.
    """
    if not is_configured():
        return {}
    with _build_client() as client:
        resp = client.get("/getMe")
        resp.raise_for_status()
        data = resp.json()
    return data.get("result", {}) if data.get("ok") else {}


def get_bot_username() -> str:
    """Resolve the bot's @username from the token (cached). Empty string if unavailable."""
    token = settings.telegram_bot_token
    if not token:
        return ""
    cached = _bot_username_cache.get(token)
    if cached:
        return cached
    try:
        username = get_me().get("username", "")
    except httpx.HTTPError:
        logger.exception("getMe failed; cannot resolve bot username")
        return ""
    if username:
        _bot_username_cache[token] = username
    return username


def get_updates(offset: int) -> list[dict]:
    """Fetch pending updates starting at ``offset``. Returns the raw ``result`` list.

    Empty when unconfigured. Raises ``httpx`` errors on transient failures.
    """
    if not is_configured():
        return []
    with _build_client() as client:
        resp = client.get("/getUpdates", params={"offset": offset, "timeout": 0})
        resp.raise_for_status()
        data = resp.json()
    if not data.get("ok"):
        logger.warning("getUpdates returned not-ok: %s", data.get("description"))
        return []
    return data.get("result", [])
