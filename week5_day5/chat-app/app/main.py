import os
from fastapi import FastAPI, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from dotenv import load_dotenv

from app.database import Base, engine, get_db
from app.models import ChatSession, Message

load_dotenv()

app = FastAPI(title="AI Chat Application")

# Create database tables
Base.metadata.create_all(bind=engine)


# API Key Authentication
def verify_api_key(x_api_key: str = Header(...)):
    api_key = os.getenv("APP_API_KEY")

    if not api_key or x_api_key != api_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid API Key"
        )


# Create new chat session
@app.post("/sessions")
def create_session(
    db: Session = Depends(get_db),
    auth=Depends(verify_api_key)
):
    session = ChatSession()

    db.add(session)
    db.commit()
    db.refresh(session)

    return {
        "message": "Session created successfully",
        "session_id": session.id
    }


# Get chat history
@app.get("/sessions/{session_id}/messages")
def get_messages(
    session_id: str,
    db: Session = Depends(get_db),
    auth=Depends(verify_api_key)
):
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    messages = db.query(Message).filter(
        Message.session_id == session_id
    ).order_by(Message.created_at).all()

    return {
        "session_id": session_id,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "tokens": m.tokens,
                "created_at": m.created_at
            }
            for m in messages
        ]
    }


# Delete chat session
@app.delete("/sessions/{session_id}")
def delete_session(
    session_id: str,
    db: Session = Depends(get_db),
    auth=Depends(verify_api_key)
):
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    db.delete(session)
    db.commit()

    return {
        "message": "Session deleted successfully"
    }


# Load full history and apply sliding window
def get_llm_history(db: Session, session_id: str, window_size: int = 10):

    messages = db.query(Message).filter(
        Message.session_id == session_id
    ).order_by(Message.created_at).all()

    full_history = [
        {
            "role": m.role,
            "content": m.content
        }
        for m in messages
    ]

    return full_history[-window_size:]


@app.get("/")
def home(auth=Depends(verify_api_key)):
    return {"message": "AI Chat Backend is running"}