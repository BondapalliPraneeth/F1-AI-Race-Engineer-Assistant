from pathlib import Path

import pytest

from app.api.v1.reports import get_session_factory
from app.core.config import get_settings
from app.services.seed import seed_session

ROOT = Path(__file__).resolve().parents[2] / "data" / "sample"
needs_sample = pytest.mark.skipif(not (ROOT / "9472" / "laps.json").exists(), reason="sample data absent")


@needs_sample
def test_report_generation_end_to_end(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "report_dir", str(tmp_path))
    client.app.dependency_overrides[get_session_factory] = lambda: (lambda: db_session)
    sid = seed_session(db_session, 9472, ROOT)
    r = client.post("/api/v1/reports", json={"session_id": sid})
    assert r.status_code == 202, r.text
    rid = r.json()["id"]
    got = client.get(f"/api/v1/reports/{rid}").json()  # background task ran after the response
    assert got["status"] == "ready", got
    pdf = client.get(f"/api/v1/reports/{rid}/download")
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-" and len(pdf.content) > 20_000
    assert {"summary", "comparison", "tyres", "strategy", "weather"} <= set(got["parameters"]["sections"])
    assert client.get("/api/v1/reports", params={"session_id": sid}).json()["items"]

    for f in tmp_path.glob("*.pdf"):  # simulate a host restart wiping the temporary disk
        f.unlink()
    gone = client.get(f"/api/v1/reports/{rid}").json()
    assert gone["status"] == "expired" and gone["download_url"] is None
    assert client.get(f"/api/v1/reports/{rid}/download").status_code == 410


def test_report_unknown_session_404_and_missing_download(client):
    assert client.post("/api/v1/reports", json={"session_id": 424242}).status_code == 404
    assert client.get("/api/v1/reports/999/download").status_code == 404


@needs_sample
def test_failed_report_is_recorded(client, db_session, tmp_path, monkeypatch):
    from app.db.models import Circuit, Event, Season, Session as S
    monkeypatch.setattr(get_settings(), "report_dir", str(tmp_path))
    client.app.dependency_overrides[get_session_factory] = lambda: (lambda: db_session)
    season = Season(year=2030); db_session.add(season); db_session.flush()
    c = Circuit(name="X", country="Y"); db_session.add(c); db_session.flush()
    e = Event(season_id=season.id, circuit_id=c.id, name="Empty GP", round_number=1); db_session.add(e); db_session.flush()
    s = S(event_id=e.id, session_type="R", source="test", external_id="e1"); db_session.add(s); db_session.commit()
    rid = client.post("/api/v1/reports", json={"session_id": s.id}).json()["id"]
    got = client.get(f"/api/v1/reports/{rid}").json()
    assert got["status"] == "failed" and "no timed laps" in got["error"].lower()
