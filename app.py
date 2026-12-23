import hashlib
import os
import secrets
from functools import lru_cache

import aiosqlite
from dotenv import find_dotenv, load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from openai import AsyncOpenAI, OpenAIError
from pydantic import BaseModel, Field

load_dotenv(find_dotenv(usecwd=True))
app = FastAPI(title="Chat API with API Key")


class ChatRequest(BaseModel):
    session_id: str = "s1"
    message: str = Field(min_length=1, max_length=2000)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


async def init_db(db):
    """Create tables and save the HASHED keys of 2 users."""
    await db.execute(
        "CREATE TABLE IF NOT EXISTS users "
        "(name TEXT PRIMARY KEY, key_hash TEXT, requests INTEGER DEFAULT 0)"
    )
    await db.execute(
        "CREATE TABLE IF NOT EXISTS messages "
        "(user TEXT, session_id TEXT, message TEXT)"
    )
    for name, env_name in (("user1", "USER1_API_KEY"),
                           ("user2", "USER2_API_KEY")):
        key = os.getenv(env_name)
        if key:
            await db.execute(
                "INSERT INTO users (name, key_hash) VALUES (?, ?) "
                "ON CONFLICT(name) DO UPDATE SET key_hash = excluded.key_hash",
                (name, hash_key(key)),
            )
    await db.commit()


async def get_db():
    async with aiosqlite.connect("auth.db") as db:
        await init_db(db)
        yield db


@lru_cache
def create_llm():
    return AsyncOpenAI(
        api_key=os.getenv("GROQ_API_KEY"),
        base_url="https://api.groq.com/openai/v1",
    )


async def get_llm():
    return create_llm()


async def verify_api_key(
    x_api_key: str | None = Header(default=None),
    db=Depends(get_db),
):
    if not x_api_key:
        raise HTTPException(401, "API key missing")

    given = hash_key(x_api_key)
    cursor = await db.execute("SELECT name, key_hash FROM users")
    for name, stored in await cursor.fetchall():
        # constant-time comparison: no timing hints to an attacker
        if secrets.compare_digest(given, stored):
            # per-key request counter
            await db.execute(
                "UPDATE users SET requests = requests + 1 WHERE name = ?",
                (name,),
            )
            await db.commit()
            return name

    raise HTTPException(403, "Invalid API key")


@app.get("/health")  # public
async def health():
    return {"status": "ok"}


@app.post("/chat")  # protected
async def chat(
    request: ChatRequest,
    user: str = Depends(verify_api_key),
    llm=Depends(get_llm),
    db=Depends(get_db),
):
    try:
        response = await llm.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[{"role": "user", "content": request.message}],
        )
    except OpenAIError:
        raise HTTPException(502, "LLM service failed")

    await db.execute(
        "INSERT INTO messages VALUES (?, ?, ?)",
        (user, request.session_id, request.message),
    )
    await db.commit()
    cursor = await db.execute(
        "SELECT requests FROM users WHERE name = ?", (user,))
    (count,) = await cursor.fetchone()
    return {"user": user, "requests": count,
            "reply": response.choices[0].message.content}


@app.get("/sessions/{session_id}")  # protected
async def get_session(
    session_id: str,
    user: str = Depends(verify_api_key),
    db=Depends(get_db),
):
    cursor = await db.execute(
        "SELECT message FROM messages WHERE user = ? AND session_id = ?",
        (user, session_id),
    )
    rows = await cursor.fetchall()
    if not rows:
        raise HTTPException(404, "Session not found")
    return {"session_id": session_id, "messages": [r[0] for r in rows]}

from fastapi.responses import JSONResponse

@app.exception_handler(Exception)
async def unknown_error(request, exc):
    return JSONResponse(status_code=500, content={
        "error": "server_error", "detail": "Something went wrong"})