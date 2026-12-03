def test_register_login_profile_and_password_change(client):
    reg = client.post(
        "/api/auth/register",
        json={"name": "Alice", "email": "alice@example.com", "password": "secret123"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Duplicate email fails
    dup = client.post(
        "/api/auth/register",
        json={"name": "Alice2", "email": "alice@example.com", "password": "secret123"},
    )
    assert dup.status_code == 409

    # Login succeeds
    login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "secret123"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["email"] == "alice@example.com"

    # Profile update
    upd = client.patch(
        "/api/auth/me",
        headers=headers,
        json={"name": "Alice Updated", "preferred_language": "Hindi"},
    )
    assert upd.status_code == 200
    assert upd.json()["name"] == "Alice Updated"
    assert upd.json()["preferred_language"] == "Hindi"

    # Password change
    chg = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "secret123", "new_password": "newsecret456"},
    )
    assert chg.status_code == 200

    # Old password fails, new password works
    fail_login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "secret123"},
    )
    assert fail_login.status_code == 401
    ok_login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "newsecret456"},
    )
    assert ok_login.status_code == 200


def test_cors_preflight_allows_local_and_vercel_origins(client):
    for origin in ("http://127.0.0.1:5173", "https://studymate-ai.vercel.app"):
        res = client.options(
            "/api/auth/login",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,authorization",
            },
        )
        assert res.status_code == 200
        assert res.headers.get("access-control-allow-origin") == origin
