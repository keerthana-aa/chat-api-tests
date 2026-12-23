from openai import OpenAIError


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_no_key(client):
    response = client.post("/chat", json={"message": "hi"})
    assert response.status_code == 401


def test_wrong_key(client):
    response = client.post(
        "/chat", json={"message": "hi"}, headers={"x-api-key": "wrong"})
    assert response.status_code == 403


def test_chat_success(client, auth):
    response = client.post("/chat", json={"message": "hi"}, headers=auth)
    assert response.status_code == 200
    assert response.json()["reply"] == "fake reply"
    assert response.json()["user"] == "user1"


def test_request_counter(client, auth):
    client.post("/chat", json={"message": "one"}, headers=auth)
    response = client.post("/chat", json={"message": "two"}, headers=auth)
    assert response.json()["requests"] == 2


def test_validation(client, auth):
    response = client.post("/chat", json={"message": ""}, headers=auth)
    assert response.status_code == 422


def test_get_session(client, auth):
    client.post("/chat", json={"message": "hi"}, headers=auth)
    response = client.get("/sessions/s1", headers=auth)
    assert response.json()["messages"] == ["hi"]


def test_session_not_found(client, auth):
    response = client.get("/sessions/unknown", headers=auth)
    assert response.status_code == 404


def test_llm_failure(client, fake_llm, auth):
    fake_llm.error = OpenAIError("LLM down")
    response = client.post("/chat", json={"message": "hi"}, headers=auth)
    assert response.status_code == 502


def test_error_handler(client, fake_llm, auth):
    fake_llm.error = RuntimeError("unexpected")
    response = client.post("/chat", json={"message": "hi"}, headers=auth)
    assert response.status_code == 500
    assert response.json()["error"] == "server_error"