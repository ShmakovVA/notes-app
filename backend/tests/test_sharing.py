"""Tests for note sharing (public read-only links)."""


def _auth(client, username="user1", password="pw123456"):
    client.post("/api/auth/register", json={"username": username, "password": password})
    r = client.post(
        "/api/auth/login",
        data={"username": username, "password": password},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_create_and_read_share_token(client):
    h = _auth(client)
    r = client.post("/api/notes", headers=h, json={"title": "Shared", "content": "Hello"})
    nid = r.json()["id"]

    r = client.post(f"/api/notes/{nid}/share", headers=h)
    assert r.status_code == 200
    token = r.json()["share_token"]
    assert token

    # Idempotent — same token on second call.
    r2 = client.post(f"/api/notes/{nid}/share", headers=h)
    assert r2.json()["share_token"] == token


def test_public_note_returns_public_fields(client):
    h = _auth(client)
    r = client.post(
        "/api/notes", headers=h, json={"title": "Public", "content": "**markdown**", "tags": ["a"]}
    )
    nid = r.json()["id"]
    share = client.post(f"/api/notes/{nid}/share", headers=h).json()["share_token"]

    r = client.get(f"/api/public/notes/{share}")
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "Public"
    assert body["content"] == "**markdown**"
    assert body["tags"] == ["a"]
    # No private fields leaked.
    assert "id" not in body
    assert "user_id" not in body


def test_public_note_unknown_token_404(client):
    r = client.get("/api/public/notes/does-not-exist")
    assert r.status_code == 404


def test_public_note_archived_404(client):
    h = _auth(client)
    r = client.post("/api/notes", headers=h, json={"title": "Archived later"})
    nid = r.json()["id"]
    token = client.post(f"/api/notes/{nid}/share", headers=h).json()["share_token"]
    client.post(f"/api/notes/{nid}/archive", headers=h)

    r = client.get(f"/api/public/notes/{token}")
    assert r.status_code == 404


def test_unshare_makes_public_404(client):
    h = _auth(client)
    r = client.post("/api/notes", headers=h, json={"title": "Temp share"})
    nid = r.json()["id"]
    token = client.post(f"/api/notes/{nid}/share", headers=h).json()["share_token"]

    client.delete(f"/api/notes/{nid}/share", headers=h)
    assert client.get(f"/api/public/notes/{token}").status_code == 404


def test_share_isolation(client):
    h1 = _auth(client, "alice", "pw123456")
    h2 = _auth(client, "bob", "pw123456")
    r = client.post("/api/notes", headers=h1, json={"title": "Alice note"})
    nid = r.json()["id"]

    # Bob cannot share Alice's note.
    r = client.post(f"/api/notes/{nid}/share", headers=h2)
    assert r.status_code == 404
