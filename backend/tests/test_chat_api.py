import uuid


def test_chat_requires_login(client):
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 401


def test_unknown_conversation_is_404(client):
    client.post("/api/auth/signup", json={
        "email": "chat@example.com", "password": "correct horse", "name": "C",
        "diet": "veg", "city": "Pune",
    })
    response = client.post("/api/chat", json={"message": "hi", "conversation_id": str(uuid.uuid4())})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"


def test_latest_is_empty_for_a_new_user(client):
    client.post("/api/auth/signup", json={
        "email": "fresh@example.com", "password": "correct horse", "name": "F",
        "diet": "veg", "city": "Pune",
    })
    assert client.get("/api/chat/latest").json() is None