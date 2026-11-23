import pytest
from sqlalchemy.exc import IntegrityError

from app.db.models import Circuit, Driver, Event, Lap, Season
from app.db.models import Session as Sess


def _seed(db):
    season = Season(year=2024)
    circuit = Circuit(name="Test Circuit", country="Testland")
    db.add_all([season, circuit])
    db.flush()
    event = Event(season_id=season.id, circuit_id=circuit.id, round_number=1, name="Test GP")
    db.add(event)
    db.flush()
    sess = Sess(event_id=event.id, session_type="R", source="test", external_id="t1", total_laps=50)
    drv = Driver(code="TST")
    db.add_all([sess, drv])
    db.flush()
    return sess, drv


def test_health_ok(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


def test_events_empty_and_pagination_validation(client):
    r = client.get("/api/v1/events")
    assert r.status_code == 200 and r.json()["total"] == 0
    assert client.get("/api/v1/events?limit=0").status_code == 422
    assert client.get("/api/v1/events?offset=-1").status_code == 422


def test_events_lists_seeded_event_with_sessions(client, db_session):
    _seed(db_session)
    db_session.commit()
    body = client.get("/api/v1/events?year=2024").json()
    assert body["total"] == 1
    ev = body["items"][0]
    assert ev["circuit"] == "Test Circuit" and ev["sessions"][0]["session_type"] == "R"
    assert client.get("/api/v1/events?year=1999").json()["total"] == 0


def test_session_404(client):
    r = client.get("/api/v1/sessions/999")
    assert r.status_code == 404


def test_lap_constraints(db_session):
    sess, drv = _seed(db_session)
    db_session.add(Lap(session_id=sess.id, driver_id=drv.id, lap_number=1, lap_time_s=90.0))
    db_session.flush()
    db_session.add(Lap(session_id=sess.id, driver_id=drv.id, lap_number=1, lap_time_s=91.0))
    with pytest.raises(IntegrityError):  # duplicate lap rejected
        db_session.flush()
    db_session.rollback()


def test_negative_lap_time_rejected(db_session):
    sess, drv = _seed(db_session)
    db_session.add(Lap(session_id=sess.id, driver_id=drv.id, lap_number=2, lap_time_s=-1.0))
    with pytest.raises(IntegrityError):
        db_session.flush()
