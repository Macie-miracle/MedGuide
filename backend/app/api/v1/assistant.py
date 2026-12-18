"""AI assistant. Answers come only from MediGuide's own published data, with citations."""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.llm import get_llm
from app.api.v1.health import DISCLAIMER
from app.assistant import agent
from app.assistant.embeddings import get_embedder
from app.core import audit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import get_current_user, get_current_user_optional
from app.models import AppUser, ChatMessage, ChatSession, Consent
from app.models.enums import ActorType, ConsentKind, Mode, Role
from app.services.i18n import get_lang, pick

router = APIRouter(prefix="/assistant", tags=["assistant"])
log = logging.getLogger("mediguide.assistant")


class Turn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=4000)


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    mode: Mode | None = None
    lang: str | None = Field(default=None, pattern="^(en|km)$")
    session_id: uuid.UUID | None = None
    history: list[Turn] = Field(default_factory=list, max_length=20)


class RateLimiter:
    """Fixed one-minute window per user or IP, in Redis. Fails open if Redis is down."""

    def __init__(self, redis_client, per_minute: int) -> None:
        self.r, self.per_minute = redis_client, per_minute

    def allow(self, key: str) -> bool:
        try:
            k = f"mediguide:assistant-rate:{key}"
            n = self.r.incr(k)
            if n == 1:
                self.r.expire(k, 60)
            return n <= self.per_minute
        except Exception:  # noqa: BLE001
            log.warning("rate limiter unavailable; allowing request")
            return True


def get_limiter() -> RateLimiter:
    import redis

    s = get_settings()
    return RateLimiter(
        redis.Redis.from_url(s.redis_url, socket_timeout=0.5), s.assistant_rate_per_minute
    )


def get_assistant_llm():
    return get_llm()


def get_assistant_embedder():
    return get_embedder()


def has_chat_consent(db: Session, user: AppUser | None) -> bool:
    if user is None:
        return False
    return (
        db.scalar(
            select(Consent.id).where(
                Consent.user_id == user.id,
                Consent.kind == ConsentKind.store_chat_history,
                Consent.revoked_at.is_(None),
            )
        )
        is not None
    )


@router.post("/ask")
def ask(
    body: AskIn,
    request: Request,
    lang_q: str = Depends(get_lang),
    user: AppUser | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
    limiter: RateLimiter = Depends(get_limiter),
    llm=Depends(get_assistant_llm),
    embedder=Depends(get_assistant_embedder),
) -> dict:
    key = f"user:{user.id}" if user else f"ip:{request.client.host if request.client else '?'}"
    if not limiter.allow(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many questions; wait a minute")
    # Public mode is forced for anonymous and Public-role users.
    mode = (
        Mode.public
        if user is None or user.role == Role.public
        else (body.mode or user.default_mode)
    )
    lang = body.lang or lang_q
    stored = has_chat_consent(db, user)
    session = None
    history = [t.model_dump() for t in body.history]
    if body.session_id:
        session = db.get(ChatSession, body.session_id)
        if session is None or user is None or session.user_id != user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
        history = [
            {"role": m.role, "content": m.content}
            for m in db.scalars(
                select(ChatMessage)
                .where(ChatMessage.session_id == session.id)
                .order_by(ChatMessage.created_at)
            )
        ]
    try:
        result = agent.answer(
            db, body.question, mode=mode, lang=lang, history=history, llm=llm, embedder=embedder
        )
    except Exception as exc:
        log.exception("assistant failed")
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "The assistant is unavailable right now"
        ) from exc
    if stored:
        if session is None:
            session = ChatSession(user_id=user.id, mode=mode, lang=lang, title=body.question[:80])
            db.add(session)
            db.flush()
        flags = {"refusal": result.refusal, "emergency": result.emergency}
        db.add(ChatMessage(session_id=session.id, role="user", content=body.question))
        db.add(
            ChatMessage(
                session_id=session.id,
                role="assistant",
                content=result.text,
                citations=result.citations,
                flags=flags,
            )
        )
    # Audit what happened, never what was asked: questions can hold health details.
    audit.record(
        db,
        actor_type=ActorType.user if user else ActorType.system,
        actor=str(user.id) if user else "anonymous",
        action="assistant.answer",
        entity_type="chat_session" if session else None,
        entity_id=session.id if session else None,
        model=result.model,
        prompt_version=result.prompt_version,
        output={
            "mode": mode.value,
            "lang": lang,
            "refusal": result.refusal,
            "emergency": result.emergency,
            "chunks": result.chunk_ids,
        },
    )
    db.commit()
    return {
        "answer": result.text,
        "citations": result.citations,
        "refusal": result.refusal,
        "suggest_professional": result.suggest_professional,
        "emergency": {"number": get_settings().emergency_number} if result.emergency else None,
        "mode": mode.value,
        "lang": lang,
        "disclaimer": pick(DISCLAIMER, lang),
        "session_id": str(session.id) if session else None,
        "stored": stored,
    }


@router.get("/sessions")
def list_sessions(
    user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    rows = db.scalars(
        select(ChatSession)
        .where(ChatSession.user_id == user.id)
        .order_by(ChatSession.created_at.desc())
    )
    return [
        {
            "id": str(s.id),
            "title": s.title,
            "mode": s.mode.value,
            "created_at": s.created_at.isoformat(),
        }
        for s in rows
    ]


def _own(db: Session, user: AppUser, sid: uuid.UUID) -> ChatSession:
    s = db.get(ChatSession, sid)
    if s is None or s.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    return s


@router.get("/sessions/{sid}")
def get_session(
    sid: uuid.UUID, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    s = _own(db, user, sid)
    msgs = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == s.id).order_by(ChatMessage.created_at)
    )
    return {
        "id": str(s.id),
        "title": s.title,
        "mode": s.mode.value,
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "citations": m.citations,
                "flags": m.flags,
                "at": m.created_at.isoformat(),
            }
            for m in msgs
        ],
    }


@router.delete("/sessions/{sid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    sid: uuid.UUID, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> Response:
    db.delete(_own(db, user, sid))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
