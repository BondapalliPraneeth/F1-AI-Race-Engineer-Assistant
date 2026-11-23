from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db.models import Event, Season
from app.db.models import Session as SessionModel
from app.db.session import get_db

router = APIRouter(tags=["events"])


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    session_type: str
    source: str
    total_laps: int | None
    is_demo: bool


class EventOut(BaseModel):
    id: int
    year: int
    round_number: int
    name: str
    circuit: str
    country: str | None
    sessions: list[SessionOut]


class Page(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[EventOut]


def _event_out(e: Event) -> EventOut:
    return EventOut(
        id=e.id, year=e.season.year, round_number=e.round_number, name=e.name,
        circuit=e.circuit.name, country=e.circuit.country,
        sessions=[SessionOut.model_validate(s) for s in e.sessions],
    )


@router.get("/events", response_model=Page)
def list_events(
    year: int | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> Page:
    q = select(Event).join(Season)
    if year is not None:
        q = q.where(Season.year == year)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(
        q.options(joinedload(Event.season), joinedload(Event.circuit), joinedload(Event.sessions))
        .order_by(Season.year.desc(), Event.round_number)
        .limit(limit).offset(offset)
    ).unique().all()
    return Page(total=total, limit=limit, offset=offset, items=[_event_out(e) for e in rows])


@router.get("/sessions/{session_id}", response_model=SessionOut)
def get_session(session_id: int, db: Session = Depends(get_db)) -> SessionModel:
    s = db.get(SessionModel, session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    return s
