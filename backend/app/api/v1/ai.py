from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.engineer import answer, build_provider
from ai.tools import TOOL_SPECS
from app.api.serialize import to_py
from app.core.config import get_settings
from app.core.limiter import EXPENSIVE, limiter
from app.db.models import AIConversation, AIMessage
from app.db.session import get_db
from app.services.ai_context import SessionContext

router = APIRouter(prefix="/ai", tags=["ai"])


class AskRequest(BaseModel):
    session_id: int
    question: str = Field(min_length=2, max_length=1000)
    conversation_id: int | None = None


def _provider():
    s = get_settings()
    return build_provider(s.llm_provider, s.llm_api_key, s.llm_model or None)


@router.get("/status")
def status() -> dict:
    """Which mode answers will use. Demo mode needs no key and calls the same tools deterministically."""
    p = _provider()
    return {"mode": "llm" if p else "demo_router", "provider": p.name if p else None,
            "tools": [t["name"] for t in TOOL_SPECS],
            "note": ("Answers are written by the configured LLM, which can only get facts through tools."
                     if p else "No LLM key configured: a deterministic rule-based router selects tools and writes the "
                               "answer from their output. It understands a fixed set of question types.")}


@router.post("/ask")
@limiter.limit(EXPENSIVE)
def ask(request: Request, body: AskRequest, db: Session = Depends(get_db)) -> dict:
    ctx = SessionContext(db, body.session_id)
    provider = _provider()
    history = []
    conv = db.get(AIConversation, body.conversation_id) if body.conversation_id else None
    if conv is not None and conv.session_id == body.session_id:
        rows = db.scalars(select(AIMessage).where(AIMessage.conversation_id == conv.id).order_by(AIMessage.id)).all()
        history = [{"role": m.role, "content": m.content} for m in rows][-6:]
    else:
        conv = AIConversation(session_id=body.session_id, mode="llm" if provider else "demo_router")
        db.add(conv)
        db.flush()
    a = answer(body.question, ctx, provider, history)
    db.add(AIMessage(conversation_id=conv.id, role="user", content=body.question))
    db.add(AIMessage(conversation_id=conv.id, role="assistant", content=a.text,
                     tool_calls=to_py([{"name": c["name"], "args": c["args"], "result": c["result"]} for c in a.tool_calls])))
    db.commit()
    return to_py({"conversation_id": conv.id, "answer": a.text, "mode": a.mode, "grounding": a.grounding,
                  "tool_calls": [{"name": c["name"], "args": c["args"], "ok": "error" not in c["result"],
                                  "result": c["result"]} for c in a.tool_calls]})
