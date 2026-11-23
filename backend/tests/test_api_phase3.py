"""API + ingestion tests. Real OpenF1 sample data is used where present (skipped otherwise)."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.services.seed import seed_session

ROOT = Path(__file__).resolve().parents[2] / "data" / "sample"
BAHRAIN = "9472"
needs_sample = pytest.mark.skipif(not (ROOT / BAHRAIN / "laps.json").exists(), reason="sample data absent")


@pytest.fixture()
def seeded(db_session):
    return seed_session(db_session, BAHRAIN, ROOT)


def _csv(n=1200, lap_s=90.0) -> bytes:
    t = np.linspace(0, lap_s, n)
    speed = 200 + 100 * np.sin(2 * np.pi * t / lap_s * 3)
    df = pd.DataFrame({"time": t, "speed": speed, "throttle": np.clip(50 + 50 * np.cos(t), 0, 100),
                       "brake": (np.sin(t) > 0.95).astype(int) * 100, "gear": 5, "rpm": 10000})
    return df.to_csv(index=False).encode()


@needs_sample
def test_seed_idempotent(db_session):
    assert seed_session(db_session, BAHRAIN, ROOT) is not None
    assert seed_session(db_session, BAHRAIN, ROOT) is None  # second run is a no-op


@needs_sample
def test_session_endpoints(client, seeded):
    sid = getattr(seeded, "id", seeded)
    r = client.get(f"/api/v1/sessions/{sid}")
    assert r.status_code == 200 and r.json()["drivers"]
    s = client.get(f"/api/v1/sessions/{sid}/summary").json()
    assert s["kpis"]["fastest_lap"]["time_s"] > 60
    assert client.get(f"/api/v1/sessions/{sid}/laps?limit=5").json()["total"] > 5
    assert client.get("/api/v1/sessions/99999").status_code == 404
    w = client.get(f"/api/v1/weather/{sid}")
    assert w.status_code == 200


@needs_sample
def test_compare_laps_real(client, seeded):
    sid = getattr(seeded, "id", seeded)
    info = client.get(f"/api/v1/sessions/{sid}").json()
    drivers = info["telemetry_drivers"]
    assert len(drivers) >= 2
    r = client.post("/api/v1/analysis/compare-drivers",
                    json={"session_id": sid, "driver_a": drivers[0], "driver_b": drivers[1]})
    assert r.status_code == 200
    assert r.json()["telemetry"]["fastest_laps"]["lap_time_delta_s"] is not None


def test_upload_roundtrip_and_compare(client):
    r = client.post("/api/v1/telemetry/upload", files={"file": ("lap.csv", _csv(), "text/csv")}, data={"label": "TST"})
    assert r.status_code == 201, r.text
    sid = r.json()["session_id"]
    t = client.get(f"/api/v1/telemetry/{sid}", params={"driver": "TST", "lap": 1})
    assert t.status_code == 200 and len(t.json()["distance_m"]) > 50


@pytest.mark.parametrize("name,payload", [
    ("x.exe", b"MZ\x00\x00binary"),
    ("empty.csv", b""),
    ("bad.csv", b"a,b\n1,2\n"),
])
def test_upload_rejects_bad_files(client, name, payload):
    r = client.post("/api/v1/telemetry/upload", files={"file": (name, payload, "text/csv")})
    assert r.status_code in (400, 422)


def test_upload_rejects_bad_label(client):
    r = client.post("/api/v1/telemetry/upload", files={"file": ("l.csv", _csv(), "text/csv")},
                    data={"label": "../etc"})
    assert r.status_code in (400, 422)


def test_upload_size_limit(client, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.get_settings(), "max_upload_mb", 0)
    r = client.post("/api/v1/telemetry/upload", files={"file": ("l.csv", _csv(), "text/csv")})
    assert r.status_code == 413


def test_pit_loss_and_weather_pure():
    from strategy.pit_loss import measure_pit_loss
    from strategy.weather import weather_summary
    assert weather_summary(pd.DataFrame())  # reports unavailable rather than inventing values
    assert callable(measure_pit_loss)
