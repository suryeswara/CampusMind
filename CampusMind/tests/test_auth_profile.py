from fastapi.testclient import TestClient

from backend import config, main, store


def test_register_login_profile_and_chat_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SQLITE_PATH", str(tmp_path / "auth.db"))
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 0)
    store.init()

    c1 = TestClient(main.app)
    r = c1.post(
        "/api/auth/register",
        json={
            "email": "alice@campus.edu",
            "password": "password123",
            "name": "Alice",
            "role": "student",
            "department": "CSE",
            "year": "3rd Year",
        },
    )
    assert r.status_code == 200
    assert r.json()["email"] == "alice@campus.edu"
    assert "cgpt_session" in r.cookies

    # Duplicate registration blocked
    r_dup = c1.post(
        "/api/auth/register",
        json={"email": "alice@campus.edu", "password": "password123", "name": "Alice"},
    )
    assert r_dup.status_code == 409

    # Profile update
    r_prof = c1.put(
        "/api/auth/profile",
        json={"name": "Alice K", "role": "faculty", "department": "AI", "year": "Assistant Prof"},
    )
    assert r_prof.status_code == 200
    assert r_prof.json()["role"] == "faculty"

    # Alice saves a chat (without X-Client-Id, authenticated via cookie)
    assert c1.put("/api/chats/c1", json={"title": "Alice chat", "msgs": []}).status_code == 200
    assert len(c1.get("/api/chats").json()) == 1

    # Second user cannot see Alice's chat
    c2 = TestClient(main.app)
    assert c2.post(
        "/api/auth/register",
        json={"email": "bob@campus.edu", "password": "password123", "name": "Bob"},
    ).status_code == 200
    assert c2.get("/api/chats").json() == []

    # Wrong password rejected
    c3 = TestClient(main.app)
    assert c3.post(
        "/api/auth/login",
        json={"email": "alice@campus.edu", "password": "wrong"},
    ).status_code == 401

    # Logout clears session
    assert c1.post("/api/auth/logout").status_code == 200
    assert c1.get("/api/auth/me").status_code == 401
