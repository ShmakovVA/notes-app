"""Tests for account settings & Telegram link endpoints."""

from app import deps
from app.main import app


def _auth(client, username="user1", password="pw123456"):
    client.post("/api/auth/register", json={"username": username, "password": password})
    r = client.post(
        "/api/auth/login",
        data={"username": username, "password": password},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _override_bot(username: str | None = "test_bot"):
    app.dependency_overrides[deps.get_bot_username] = lambda: username


def test_get_settings_default(client):
    h = _auth(client)
    _override_bot("test_bot")
    r = client.get("/api/account/settings", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["telegram_linked"] is False
    assert body["notifications_enabled"] is False
    assert body["timezone"] == "UTC"
    assert body["bot_username"] == "test_bot"


def test_get_settings_bot_username_none(client):
    h = _auth(client)
    _override_bot(None)
    r = client.get("/api/account/settings", headers=h)
    assert r.json()["bot_username"] is None


def test_patch_notifications_enabled(client):
    h = _auth(client)
    _override_bot("test_bot")
    r = client.patch(
        "/api/account/settings",
        headers=h,
        json={"notifications_enabled": True},
    )
    assert r.status_code == 200
    assert r.json()["notifications_enabled"] is True

    r = client.get("/api/account/settings", headers=h)
    assert r.json()["notifications_enabled"] is True


def test_patch_timezone(client):
    h = _auth(client)
    _override_bot("test_bot")
    r = client.patch(
        "/api/account/settings",
        headers=h,
        json={"timezone": "Europe/Moscow"},
    )
    assert r.status_code == 200
    assert r.json()["timezone"] == "Europe/Moscow"

    r = client.get("/api/account/settings", headers=h)
    assert r.json()["timezone"] == "Europe/Moscow"


def test_patch_invalid_timezone_returns_422(client):
    h = _auth(client)
    _override_bot("test_bot")
    r = client.patch(
        "/api/account/settings",
        headers=h,
        json={"timezone": "NOT_A_TZ"},
    )
    assert r.status_code == 422


def test_patch_partial_does_not_clear_other_fields(client):
    h = _auth(client)
    _override_bot("test_bot")
    client.patch(
        "/api/account/settings",
        headers=h,
        json={"notifications_enabled": True, "timezone": "Asia/Tokyo"},
    )
    r = client.patch(
        "/api/account/settings",
        headers=h,
        json={"timezone": "UTC"},
    )
    body = r.json()
    assert body["notifications_enabled"] is True
    assert body["timezone"] == "UTC"


def test_create_link_code(client):
    h = _auth(client)
    _override_bot("test_bot")
    r = client.post("/api/account/telegram/link-code", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["code"]
    assert "t.me/test_bot?start=" in body["deep_link"]
    assert body["expires_at"]


def test_create_link_code_different_each_time(client):
    h = _auth(client)
    _override_bot("test_bot")
    r1 = client.post("/api/account/telegram/link-code", headers=h)
    r2 = client.post("/api/account/telegram/link-code", headers=h)
    assert r1.json()["code"] != r2.json()["code"]


def test_create_link_code_no_bot_returns_503(client):
    h = _auth(client)
    _override_bot(None)
    r = client.post("/api/account/telegram/link-code", headers=h)
    assert r.status_code == 503


def test_disconnect_telegram(client):
    h = _auth(client)
    _override_bot("test_bot")
    client.patch(
        "/api/account/settings",
        headers=h,
        json={"notifications_enabled": True},
    )
    r = client.delete("/api/account/telegram", headers=h)
    assert r.status_code == 204

    r = client.get("/api/account/settings", headers=h)
    body = r.json()
    assert body["notifications_enabled"] is False
    assert body["telegram_linked"] is False


def test_settings_isolation(client):
    h1 = _auth(client, "alice", "pw123456")
    h2 = _auth(client, "bob", "pw123456")
    _override_bot("test_bot")

    client.patch(
        "/api/account/settings",
        headers=h1,
        json={"timezone": "Europe/Paris"},
    )
    r = client.get("/api/account/settings", headers=h2)
    assert r.json()["timezone"] == "UTC"
