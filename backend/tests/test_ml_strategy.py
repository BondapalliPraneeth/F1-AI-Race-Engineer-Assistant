"""ML + strategy tests. Synthetic data has KNOWN ground truth so the estimators can be checked analytically."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.services.seed import seed_session
from strategy.simulator import fit_pace_model, full_analysis, simulate

ROOT = Path(__file__).resolve().parents[2] / "data" / "sample"
BAHRAIN = "9472"
needs_sample = pytest.mark.skipif(not (ROOT / BAHRAIN / "laps.json").exists(), reason="sample data absent")
needs_model = pytest.mark.skipif(not (Path(__file__).resolve().parents[2] / "ml/models/xgb_next_lap.joblib").exists(),
                                 reason="model not trained")


def synthetic_laps(deg=None, fuel=-0.05, base=90.0, seed=1) -> pd.DataFrame:
    deg = deg or {"SOFT": 0.12, "MEDIUM": 0.06, "HARD": 0.03}
    off = {"SOFT": -0.6, "MEDIUM": 0.0, "HARD": 0.5}
    rng = np.random.default_rng(seed)
    rows = []
    # Different compound orders and stint lengths per driver: otherwise tyre age and lap number (fuel) are
    # perfectly collinear and the effects are not identifiable (a real limitation the model documents).
    plans = [[("SOFT", 15), ("MEDIUM", 20), ("HARD", 20)], [("HARD", 22), ("SOFT", 12), ("MEDIUM", 21)],
             [("MEDIUM", 25), ("HARD", 18), ("SOFT", 12)], [("MEDIUM", 14), ("SOFT", 18), ("HARD", 23)]]
    for d, drv_off, plan in zip(["AAA", "BBB", "CCC", "DDD"], [0.0, 0.3, -0.2, 0.5], plans):
        lap = 0
        for comp, n in plan:
            for age in range(n):
                lap += 1
                rows.append(dict(driver=d, lap_number=lap, compound=comp, tyre_age=age, stint=1, clean=True,
                                 lap_time_s=base + drv_off + off[comp] + deg[comp] * age + fuel * lap + rng.normal(0, 0.05)))
    return pd.DataFrame(rows)


def test_pace_model_recovers_known_parameters():
    m = fit_pace_model(synthetic_laps())
    assert m.deg_s_per_lap["SOFT"] == pytest.approx(0.12, abs=0.02)
    assert m.deg_s_per_lap["HARD"] == pytest.approx(0.03, abs=0.02)
    assert m.fuel_s_per_lap == pytest.approx(-0.05, abs=0.01)
    assert not m.assumed


def test_simulate_matches_hand_calculation():
    m = fit_pace_model(synthetic_laps())
    r = simulate(m, [("MEDIUM", 5), ("HARD", 5)], pit_loss_s=20.0)
    expected = sum(m.lap_time("MEDIUM", a, a + 1) for a in range(5)) + sum(m.lap_time("HARD", a, a + 6) for a in range(5)) + 20.0
    assert r["total_s"] == pytest.approx(expected)


def test_higher_degradation_favours_more_stops():
    low = full_analysis(synthetic_laps({"SOFT": 0.01, "MEDIUM": 0.005, "HARD": 0.002}), 55, 22.0, "user input")
    high = full_analysis(synthetic_laps({"SOFT": 0.25, "MEDIUM": 0.15, "HARD": 0.10}), 55, 22.0, "user input")
    assert low["recommended"]["n_stops"] <= high["recommended"]["n_stops"]


def test_all_strategies_use_two_compounds_and_labels_assumptions():
    out = full_analysis(synthetic_laps(), 55, None, "assumption")
    assert all(len({s["compound"] for s in r["stints"]}) >= 2 for r in out["ranked"])
    assert any("ASSUMPTION" in a for a in out["assumptions"])
    assert out["pit_loss"]["source"] == "assumption"


def test_missing_compound_is_flagged_not_hidden():
    laps = synthetic_laps()
    laps = laps[laps["compound"] != "SOFT"]
    out = full_analysis(laps, 55, 22.0, "user input")
    assert any("SOFT" in a and "ASSUMED" in a for a in out["assumptions"])


def test_too_little_data_rejected():
    with pytest.raises(ValueError):
        fit_pace_model(synthetic_laps().head(20))


@needs_sample
def test_strategy_endpoint_real_session(client, db_session):
    sid = seed_session(db_session, BAHRAIN, ROOT)
    r = client.post("/api/v1/strategy/simulate", json={"session_id": sid})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["pit_loss"]["source"] != "assumption" and j["ranked"][0]["delta_to_best_s"] == 0
    assert len(j["sensitivity"]) == 4
    r2 = client.post("/api/v1/strategy/simulate", json={"session_id": sid, "safety_car_lap": 20})
    assert any("Safety-car" in a for a in r2.json()["assumptions"])


@needs_sample
@needs_model
def test_prediction_endpoint_and_no_leakage(client, db_session):
    sid = seed_session(db_session, BAHRAIN, ROOT)
    info = client.get("/api/v1/predict/model-info").json()
    assert info["cv"]["xgboost"]["n"] > 1000 and "GroupKFold" in info["validation"]
    laps = client.get(f"/api/v1/sessions/{sid}/laps", params={"driver": "VER", "clean_only": True, "limit": 80}).json()["items"]
    lap = laps[20]["lap_number"]
    r = client.post("/api/v1/predict/next-lap", json={"session_id": sid, "driver": "VER", "lap": lap})
    assert r.status_code == 200, r.text
    j = r.json()
    assert abs(j["predicted_lap_s"] - j["previous_lap_s"]) < 5 and j["top_factors"]
    # the answer must not influence the prediction: changing the stored actual lap time gives the same output
    from app.db.models import Lap
    from sqlalchemy import select
    row = db_session.scalars(select(Lap).where(Lap.session_id == sid, Lap.lap_number == lap)).first()
    row.lap_time_s += 3.0
    db_session.commit()
    j2 = client.post("/api/v1/predict/next-lap", json={"session_id": sid, "driver": "VER", "lap": lap}).json()
    assert j2["predicted_lap_s"] == pytest.approx(j["predicted_lap_s"], abs=1e-6)


@needs_model
def test_committed_metrics_are_real_and_baseline_included():
    import json
    m = json.loads((Path(__file__).resolve().parents[2] / "ml/models/metrics.json").read_text())
    assert {"previous_lap", "ridge", "xgboost"} <= set(m["cv"])
    assert m["data"]["rows"] > 1000 and m["limitations"]
