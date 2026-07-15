"""Tests for note export (single .md and all .zip)."""

import io
import zipfile


def _auth(client, username="user1", password="pw123456"):
    client.post("/api/auth/register", json={"username": username, "password": password})
    r = client.post(
        "/api/auth/login",
        data={"username": username, "password": password},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_export_single_note(client):
    h = _auth(client)
    r = client.post(
        "/api/notes", headers=h, json={"title": "My Note", "content": "**hello**", "tags": ["work"]}
    )
    nid = r.json()["id"]

    r = client.get(f"/api/notes/{nid}/export", headers=h)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/markdown")
    assert "attachment" in r.headers["content-disposition"]
    assert r.headers["content-disposition"].endswith('.md"')

    body = r.text
    assert "title: My Note" in body
    assert "tags: work" in body
    assert "**hello**" in body


def test_export_single_note_other_user_404(client):
    h1 = _auth(client, "alice", "pw123456")
    h2 = _auth(client, "bob", "pw123456")
    r = client.post("/api/notes", headers=h1, json={"title": "Alice's"})
    nid = r.json()["id"]

    assert client.get(f"/api/notes/{nid}/export", headers=h2).status_code == 404


def test_export_all_notes(client):
    h = _auth(client)
    client.post("/api/notes", headers=h, json={"title": "Note 1", "content": "c1"})
    client.post("/api/notes", headers=h, json={"title": "Note 2", "content": "c2"})
    # Archive one note — it should not appear in the zip.
    r3 = client.post("/api/notes", headers=h, json={"title": "Archived", "content": "c3"})
    client.post(f"/api/notes/{r3.json()['id']}/archive", headers=h)

    r = client.get("/api/notes/export", headers=h)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/zip")

    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    md_files = [n for n in names if n.endswith(".md")]
    assert len(md_files) == 2  # Note 1, Note 2 — not Archived
    assert all(any(slug in n for n in md_files) for slug in ["note-1", "note-2"])
    assert not any("archived" in n for n in md_files)

    # Check content of one file.
    for name in md_files:
        content = zf.read(name).decode()
        assert "---" in content


def test_export_all_other_user_not_included(client):
    h1 = _auth(client, "alice", "pw123456")
    h2 = _auth(client, "bob", "pw123456")
    client.post("/api/notes", headers=h1, json={"title": "Alice's", "content": "secret"})
    client.post("/api/notes", headers=h2, json={"title": "Bob's", "content": "hidden"})

    r = client.get("/api/notes/export", headers=h1)
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    md_files = zf.namelist()
    content_all = "".join(zf.read(n).decode() for n in md_files)
    assert "Alice" in content_all
    assert "Bob" not in content_all
