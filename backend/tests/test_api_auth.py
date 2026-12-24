SIGNUP = {
    "password": "correct horse",
    "name": "Asha",
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Pune",
}


def signup(client, email):
    return client.post("/api/auth/signup", json={**SIGNUP, "email": email})


def test_signup_sets_session_and_hides_password(client):
    response = signup(client, "asha@example.com")
    assert response.status_code == 201
    assert "password_hash" not in response.json()
    assert client.get("/api/me").json()["email"] == "asha@example.com"


def test_duplicate_email_is_rejected(client):
    signup(client, "dup@example.com")
    assert signup(client, "DUP@example.com").status_code == 409


def test_wrong_password_and_unknown_email_look_the_same(client):
    signup(client, "real@example.com")
    client.cookies.clear()
    wrong = client.post("/api/auth/login", json={"email": "real@example.com", "password": "nope-nope"})
    unknown = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "nope-nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_logout_revokes_the_session(client):
    signup(client, "out@example.com")
    session = client.cookies.get("twiggy_session")
    client.post("/api/auth/logout")
    client.cookies.set("twiggy_session", session)  # replay the old cookie
    assert client.get("/api/me").status_code == 401


def test_eval_token_creates_user_with_profile(client):
    profile = {"diet": "jain", "allergens": ["gluten"], "city": "Delhi", "budget": 300, "extra": 1}
    response = client.post("/api/eval/token", json=profile)
    assert response.status_code == 200

    headers = {"Authorization": f"Bearer {response.json()['token']}"}
    me = client.get("/api/me", headers=headers).json()
    assert (me["diet"], me["allergens"], me["city"], me["default_budget"], me["is_eval"]) == (
        "jain", ["gluten"], "Delhi", 300, True,
    )


def test_eval_tokens_create_separate_users(client):
    a = client.post("/api/eval/token", json={"diet": "veg", "city": "Pune"}).json()["token"]
    b = client.post("/api/eval/token", json={"diet": "veg", "city": "Pune"}).json()["token"]
    me_a = client.get("/api/me", headers={"Authorization": f"Bearer {a}"}).json()
    me_b = client.get("/api/me", headers={"Authorization": f"Bearer {b}"}).json()
    assert me_a["id"] != me_b["id"]


def test_user_cannot_revoke_another_users_token(client):
    # User A signs up and creates an MCP token
    signup(client, "a@example.com")
    token_a = client.post("/api/me/mcp-tokens", json={"label": "A's laptop"}).json()

    # User B, via a fresh eval token and no cookie
    client.cookies.clear()
    token_b = client.post("/api/eval/token", json={"diet": "veg", "city": "Pune"}).json()["token"]
    as_b = {"Authorization": f"Bearer {token_b}"}

    assert client.delete(f"/api/me/mcp-tokens/{token_a['id']}", headers=as_b).status_code == 404
    b_tokens = client.get("/api/me/mcp-tokens", headers=as_b).json()
    assert token_a["id"] not in [t["id"] for t in b_tokens]
    assert [t["label"] for t in b_tokens] == ["eval"]  # only B's own eval token

    # A's token still works
    as_a = {"Authorization": f"Bearer {token_a['token']}"}
    assert client.get("/api/me", headers=as_a).json()["email"] == "a@example.com"


def test_session_cookie_is_not_accepted_as_bearer(client):
    signup(client, "scope@example.com")
    session = client.cookies.get("twiggy_session")
    client.cookies.clear()
    response = client.get("/api/me", headers={"Authorization": f"Bearer {session}"})
    assert response.status_code == 401