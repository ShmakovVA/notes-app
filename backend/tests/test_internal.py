from datetime import UTC, date, datetime, timedelta

import pytest

from app import telegram
from app.config import settings
from app.routers import internal as internal_mod

SECRET = "internal-secret-token"


def _auth(client, username="user1", password="pw123456"):
    client.post("/api/auth/register", json={"username": username, "password": password})
    r = client.post("/api/auth/login", data={"username": username, "password": password})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _tick(client):
    return client.post("/api/internal/tick", headers={"X-Internal-Token": SECRET})


@pytest.fixture()
def tg(monkeypatch):
    """Configure Telegram + internal secret and stub the network layer."""
    monkeypatch.setattr(settings, "internal_token", SECRET)
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(telegram, "get_bot_username", lambda: "test_bot")
    # Fire at hour 0 in UTC so a note dated "today" is always due during tests.
    monkeypatch.setattr(settings, "reminder_hour", 0)
    monkeypatch.setattr(settings, "reminder_tz", "UTC")

    state = {"sent": [], "updates": [], "fail": False}

    def fake_send(chat_id, text):
        if state["fail"]:
            raise RuntimeError("transient telegram error")
        state["sent"].append((chat_id, text))
        return True

    def fake_get_updates(offset):
        return [u for u in state["updates"] if u["update_id"] >= offset]

    monkeypatch.setattr(telegram, "send_message", fake_send)
    monkeypatch.setattr(telegram, "get_updates", fake_get_updates)
    return state


_update_seq = [0]


def _connect_and_link(client, headers, tg, chat_id=4242):
    link = client.post("/api/account/telegram/connect", headers=headers).json()["link"]
    code = link.split("start=")[1]
    _update_seq[0] += 1  # unique, increasing id so getUpdates offset advances per link
    tg["updates"].append(
        {
            "update_id": _update_seq[0],
            "message": {"chat": {"id": chat_id}, "text": f"/start {code}"},
        }
    )
    _tick(client)
    tg["sent"].clear()  # drop the "linked" confirmation message


def _create_note(client, headers, *, note_date, remind=True, title="Due", content="body"):
    return client.post(
        "/api/notes",
        headers=headers,
        json={"title": title, "content": content, "note_date": note_date, "remind": remind},
    )


def test_tick_requires_secret(client, tg):
    assert client.post("/api/internal/tick").status_code == 403
    assert (
        client.post("/api/internal/tick", headers={"X-Internal-Token": "wrong"}).status_code == 403
    )
    assert _tick(client).status_code == 200


def test_tick_forbidden_when_secret_unset(client, monkeypatch):
    monkeypatch.setattr(settings, "internal_token", "")
    assert client.post("/api/internal/tick", headers={"X-Internal-Token": ""}).status_code == 403


def test_start_links_chat_id(client, tg):
    h = _auth(client)
    assert client.get("/api/account/telegram", headers=h).json()["linked"] is False

    link = client.post("/api/account/telegram/connect", headers=h).json()["link"]
    code = link.split("start=")[1]
    tg["updates"].append(
        {"update_id": 7, "message": {"chat": {"id": 99}, "text": f"/start {code}"}}
    )
    assert _tick(client).json()["linked"] == 1

    assert client.get("/api/account/telegram", headers=h).json()["linked"] is True
    # A confirmation message went to the chat.
    assert tg["sent"] and tg["sent"][0][0] == "99"


def test_due_reminder_sends_exactly_once(client, tg):
    h = _auth(client)
    _connect_and_link(client, h, tg)
    _create_note(client, h, note_date=date.today().isoformat())

    assert _tick(client).json()["reminders_sent"] == 1
    assert len(tg["sent"]) == 1
    # Idempotent: a second tick must not resend.
    assert _tick(client).json()["reminders_sent"] == 0
    assert len(tg["sent"]) == 1


def test_future_note_not_due(client, tg):
    h = _auth(client)
    _connect_and_link(client, h, tg)
    future = (date.today() + timedelta(days=5)).isoformat()
    _create_note(client, h, note_date=future)
    assert _tick(client).json()["reminders_sent"] == 0


def test_unlinked_user_gets_nothing(client, tg):
    h = _auth(client)  # never links Telegram
    _create_note(client, h, note_date=date.today().isoformat())
    assert _tick(client).json()["reminders_sent"] == 0


def test_remind_flag_off_gets_nothing(client, tg):
    h = _auth(client)
    _connect_and_link(client, h, tg)
    _create_note(client, h, note_date=date.today().isoformat(), remind=False)
    assert _tick(client).json()["reminders_sent"] == 0


def test_notifications_disabled_gets_nothing(client, tg):
    h = _auth(client)
    _connect_and_link(client, h, tg)
    client.patch("/api/account/telegram", headers=h, json={"notifications_enabled": False})
    _create_note(client, h, note_date=date.today().isoformat())
    assert _tick(client).json()["reminders_sent"] == 0


def test_archived_note_gets_nothing(client, tg):
    h = _auth(client)
    _connect_and_link(client, h, tg)
    nid = _create_note(client, h, note_date=date.today().isoformat()).json()["id"]
    client.post(f"/api/notes/{nid}/archive", headers=h)
    assert _tick(client).json()["reminders_sent"] == 0


def test_send_failure_retries_next_tick(client, tg):
    h = _auth(client)
    _connect_and_link(client, h, tg)
    _create_note(client, h, note_date=date.today().isoformat())

    tg["fail"] = True
    assert _tick(client).json()["reminders_sent"] == 0  # transient failure, not marked
    tg["fail"] = False
    assert _tick(client).json()["reminders_sent"] == 1  # retried successfully


def test_reschedule_rearms_reminder(client, tg):
    h = _auth(client)
    _connect_and_link(client, h, tg)
    nid = _create_note(client, h, note_date=date.today().isoformat()).json()["id"]

    assert _tick(client).json()["reminders_sent"] == 1
    assert _tick(client).json()["reminders_sent"] == 0  # already sent

    # Moving the date clears the sent stamp so it fires again.
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    client.put(
        f"/api/notes/{nid}",
        headers=h,
        json={"title": "Due", "content": "body", "note_date": yesterday, "remind": True},
    )
    assert _tick(client).json()["reminders_sent"] == 1


def test_due_uses_each_users_timezone(client, tg, monkeypatch):
    # Freeze "now" at 2026-06-23 20:00 UTC: still the 23rd in UTC, already the 24th in UTC+5.
    fixed = datetime(2026, 6, 23, 20, 0, tzinfo=UTC)

    class _Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed.astimezone(tz) if tz else fixed

    monkeypatch.setattr(internal_mod, "datetime", _Frozen)

    # User in UTC: a note dated the 24th is still "tomorrow" -> not due.
    hu = _auth(client, "utcuser")
    _connect_and_link(client, hu, tg, chat_id=111)
    client.patch("/api/account/telegram", headers=hu, json={"timezone": "UTC"})
    _create_note(client, hu, note_date="2026-06-24")

    # User in Asia/Almaty (UTC+5): the 24th is "today" -> due.
    ha = _auth(client, "almatyuser")
    _connect_and_link(client, ha, tg, chat_id=222)
    client.patch("/api/account/telegram", headers=ha, json={"timezone": "Asia/Almaty"})
    _create_note(client, ha, note_date="2026-06-24")

    assert _tick(client).json()["reminders_sent"] == 1
    # Exactly the Almaty user's chat received it.
    assert [chat for (chat, _text) in tg["sent"]] == ["222"]
