from types import SimpleNamespace

import aiosqlite
import pytest
from fastapi.testclient import TestClient

from app import app, get_db, get_llm, init_db


class FakeLLM:
    """Mocked LLM: no real API call, no tokens used."""

    def __init__(self):
        self.error = None
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self.create))

    async def create(self, **kwargs):
        if self.error:
            raise self.error
        message = SimpleNamespace(content="fake reply")
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


@pytest.fixture
def fake_llm():
    return FakeLLM()


@pytest.fixture
def client(fake_llm, tmp_path, monkeypatch):
    monkeypatch.setenv("USER1_API_KEY", "test-key-1")
    monkeypatch.setenv("USER2_API_KEY", "test-key-2")

    async def test_db():  # temporary database, deleted by pytest later
        async with aiosqlite.connect(tmp_path / "test.db") as db:
            await init_db(db)
            yield db

    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[get_llm] = lambda: fake_llm
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


@pytest.fixture
def auth():
    return {"x-api-key": "test-key-1"}