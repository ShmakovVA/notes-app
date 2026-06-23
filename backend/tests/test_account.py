from app import telegram
from app.config import settings


def _register_login(client, username="user1", password="pw123456"):
    client.post("/api/auth/register", json={"username": username, "password": password})
    r = client.post(
        "/api/auth/login",
        data={"username": username, "password": password},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_change_password(client):
    h = _register_login(client)

    # Wrong old password.
    r = client.post(
        "/api/account/change-password",
        headers=h,
        json={"current_password": "wrong", "new_password": "newpass123"},
    )
    assert r.status_code == 401

    # Correct old password.
    r = client.post(
        "/api/account/change-password",
        headers=h,
        json={"current_password": "pw123456", "new_password": "newpass123"},
    )
    assert r.status_code == 200

    # Old password no longer works.
    r = client.post("/api/auth/login", data={"username": "user1", "password": "pw123456"})
    assert r.status_code == 401

    # New password works.
    r = client.post("/api/auth/login", data={"username": "user1", "password": "newpass123"})
    assert r.status_code == 200


def test_change_password_wrong_current_password_is_rate_limited(client):
    h = _register_login(client)

    for _ in range(5):
        r = client.post(
            "/api/account/change-password",
            headers=h,
            json={"current_password": "wrong", "new_password": "newpass123"},
        )
        assert r.status_code == 401

    r = client.post(
        "/api/account/change-password",
        headers=h,
        json={"current_password": "wrong", "new_password": "newpass123"},
    )
    assert r.status_code == 429


def test_delete_account(client):
    h = _register_login(client, "alice", "pw123456")
    client.post("/api/notes", headers=h, json={"title": "mine", "content": ""})

    # Wrong password.
    r = client.request(
        "DELETE",
        "/api/account",
        headers=h,
        json={"password": "wrong"},
    )
    assert r.status_code == 401

    # Correct password.
    r = client.request(
        "DELETE",
        "/api/account",
        headers=h,
        json={"password": "pw123456"},
    )
    assert r.status_code == 204

    # Subsequent requests with the old token should fail (user gone).
    r = client.get("/api/notes", headers=h)
    assert r.status_code == 401

    # Username can now be taken by a new registration.
    r = client.post("/api/auth/register", json={"username": "alice", "password": "newpass123"})
    assert r.status_code == 201


def test_telegram_connect_requires_configured_bot(client, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    h = _register_login(client)
    r = client.post("/api/account/telegram/connect", headers=h)
    assert r.status_code == 400


def test_telegram_status_connect_toggle_unlink(client, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(telegram, "get_bot_username", lambda: "test_bot")
    h = _register_login(client)

    # Defaults: not linked, notifications on, no timezone yet.
    assert client.get("/api/account/telegram", headers=h).json() == {
        "linked": False,
        "notifications_enabled": True,
        "timezone": None,
    }

    # Connect returns a deep link carrying a start code.
    r = client.post("/api/account/telegram/connect", headers=h)
    assert r.status_code == 200
    assert "test_bot?start=" in r.json()["link"]

    # Toggle notifications off.
    s = client.patch(
        "/api/account/telegram", headers=h, json={"notifications_enabled": False}
    ).json()
    assert s["notifications_enabled"] is False

    # Unlink clears the connection.
    assert client.delete("/api/account/telegram", headers=h).status_code == 204
    assert client.get("/api/account/telegram", headers=h).json()["linked"] is False


def test_telegram_timezone_set_validate_and_clear(client):
    h = _register_login(client)
    # Default: no timezone (falls back to global REMINDER_TZ).
    assert client.get("/api/account/telegram", headers=h).json()["timezone"] is None

    # Valid timezone is stored.
    r = client.patch("/api/account/telegram", headers=h, json={"timezone": "Asia/Almaty"})
    assert r.status_code == 200
    assert r.json()["timezone"] == "Asia/Almaty"

    # Invalid timezone is rejected, leaving the previous value intact.
    bad = client.patch("/api/account/telegram", headers=h, json={"timezone": "Mars/Phobos"})
    assert bad.status_code == 400
    assert client.get("/api/account/telegram", headers=h).json()["timezone"] == "Asia/Almaty"

    # Empty string clears it back to the global default.
    cleared = client.patch("/api/account/telegram", headers=h, json={"timezone": ""})
    assert cleared.json()["timezone"] is None

    # Partial update: toggling notifications must not wipe the timezone.
    client.patch("/api/account/telegram", headers=h, json={"timezone": "Europe/Berlin"})
    client.patch("/api/account/telegram", headers=h, json={"notifications_enabled": False})
    final = client.get("/api/account/telegram", headers=h).json()
    assert final["timezone"] == "Europe/Berlin"
    assert final["notifications_enabled"] is False
