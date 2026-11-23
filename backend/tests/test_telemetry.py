"""Telemetry engine tests. Laps here are synthetic *test fixtures* with analytically known answers."""
import numpy as np
import pandas as pd
import pytest

from telemetry.align import ensure_distance, resample_to_distance
from telemetry.cleaning import clean_telemetry
from telemetry.compare import braking_zones, compare_laps, detect_corners
from telemetry.driver import driver_profile
from telemetry.schema import TelemetryValidationError, resolve_columns


def make_lap(brake_at: float = 800.0, length: float = 2000.0, v_straight: float = 250.0, v_corner: float = 80.0,
             hz: float = 20.0) -> pd.DataFrame:
    """Straight at v_straight, brake zone 120 m long starting at brake_at, corner to v_corner, then accelerate."""
    d = np.arange(0, length, 1.0)
    v = np.full_like(d, v_straight)
    ramp = np.clip((d - brake_at) / 120.0, 0, 1)
    v = np.where(d < brake_at + 120, v_straight - (v_straight - v_corner) * ramp, v)
    after = d >= brake_at + 120
    v[after] = np.minimum(v_straight, v_corner + (d[after] - (brake_at + 120)) * 0.6)
    t = np.concatenate([[0], np.cumsum(2 * np.diff(d) / ((v[1:] + v[:-1]) / 3.6))])
    brake = np.where((d >= brake_at) & (d < brake_at + 120), 100.0, 0.0)
    thr = np.where(after & (v < v_straight), 100.0, np.where(brake > 0, 0.0, 100.0))
    full = pd.DataFrame({"time_s": t, "distance_m": d, "speed_kph": v, "throttle_pct": thr, "brake_pct": brake,
                         "rpm": 10000.0, "gear": 5.0})
    tt = np.arange(0, t[-1], 1 / hz)
    return pd.DataFrame({c: np.interp(tt, t, full[c]) for c in full.columns})


# ---- cleaning / validation ---------------------------------------------------------------------
def test_header_aliases_resolved():
    m = resolve_columns(["Time", "Speed [km/h]", "nGear", "Throttle", "Brake", "RPM", "Junk"])
    assert m == {"Time": "time_s", "Speed [km/h]": "speed_kph", "nGear": "gear", "Throttle": "throttle_pct",
                 "Brake": "brake_pct", "RPM": "rpm"}


def test_missing_speed_rejected():
    with pytest.raises(TelemetryValidationError) as e:
        clean_telemetry(pd.DataFrame({"time": np.arange(50), "rpm": 1}))
    assert any("speed" in i.lower() for i in e.value.issues)


def test_empty_and_too_short_rejected():
    with pytest.raises(TelemetryValidationError):
        clean_telemetry(pd.DataFrame())
    with pytest.raises(TelemetryValidationError):
        clean_telemetry(pd.DataFrame({"time": np.arange(5.0), "speed": 100.0}))


def test_short_lap_duration_rejected():
    with pytest.raises(TelemetryValidationError, match="shorter than 20"):
        clean_telemetry(pd.DataFrame({"time": np.linspace(0, 10, 100), "speed": 100.0}))


def test_gap_interpolated_and_out_of_range_masked():
    n = 200
    df = pd.DataFrame({"time": np.linspace(0, 80, n), "speed": np.linspace(100, 200, n)})
    df.loc[50:51, "speed"] = np.nan          # 2-sample gap -> interpolated
    df.loc[100, "speed"] = 900.0              # impossible -> masked then interpolated
    out, rep = clean_telemetry(df)
    assert out["speed_kph"].isna().sum() == 0
    assert rep["out_of_range_set_missing"]["speed_kph"] == 1
    assert out.loc[100, "speed_kph"] == pytest.approx(df.loc[[99, 101], "speed"].mean(), rel=1e-3)


def test_duplicate_timestamps_and_unsorted():
    df = pd.DataFrame({"time": [3.0, 1.0, 2.0, 2.0] + list(np.arange(4.0, 60.0)), "speed": 100.0})
    out, rep = clean_telemetry(df)
    assert out["time_s"].is_monotonic_increasing and out["time_s"].is_unique
    assert any("duplicate" in w for w in rep["warnings"])


def test_timedelta_and_iso_timestamps_parsed():
    td = pd.DataFrame({"time": [f"0 days 00:00:{s:06.3f}" for s in np.linspace(0, 40, 80)], "speed": 150.0})
    assert clean_telemetry(td)[0]["time_s"].iloc[-1] == pytest.approx(40, abs=0.01)
    iso = pd.DataFrame({"timestamp": pd.date_range("2024-03-02T15:00:00Z", periods=80, freq="500ms").astype(str),
                        "speed": 150.0})
    assert clean_telemetry(iso)[0]["time_s"].iloc[-1] == pytest.approx(39.5, abs=0.01)


def test_fraction_throttle_and_boolean_brake_scaled():
    df = pd.DataFrame({"time": np.linspace(0, 60, 100), "speed": 150.0,
                       "throttle": np.linspace(0, 1, 100), "brake": ([0, 1] * 50)})
    out, rep = clean_telemetry(df)
    assert out["throttle_pct"].max() == pytest.approx(100.0)
    assert set(out["brake_pct"].unique()) == {0.0, 100.0}


# ---- distance alignment -----------------------------------------------------------------------
def test_distance_integration_constant_speed():
    df = pd.DataFrame({"time_s": np.linspace(0, 10, 101), "speed_kph": 100.0})
    assert ensure_distance(df)["distance_m"].iloc[-1] == pytest.approx(100 / 3.6 * 10, rel=1e-9)


def test_resample_rescales_to_requested_length():
    lap = make_lap()
    g = resample_to_distance(lap, 5.0, length_m=1000.0)
    assert g["distance_m"].iloc[-1] == pytest.approx(1000.0, abs=5.0)
    assert np.all(np.diff(g["distance_m"]) > 0)


# ---- lap comparison: hand-computed expectations ----------------------------------------------
def test_constant_speed_delta_matches_closed_form():
    n = 400
    d = np.linspace(0, 1000, n)
    mk = lambda kph: pd.DataFrame({"distance_m": d, "time_s": d / (kph / 3.6), "speed_kph": kph})  # noqa: E731
    r = compare_laps(mk(200), mk(100), "fast", "slow")
    # 1000 m @200 km/h = 18.0 s ; @100 km/h = 36.0 s
    assert r["lap_time_a_s"] == pytest.approx(18.0, abs=0.01)
    assert r["lap_time_b_s"] == pytest.approx(36.0, abs=0.01)
    assert r["lap_time_delta_s"] == pytest.approx(-18.0, abs=0.02)
    assert r["integrated_time_delta_s"] == pytest.approx(-18.0, abs=0.02)
    assert sum(m["time_delta_s"] for m in r["minisectors"]) == pytest.approx(-18.0, abs=0.02)
    assert all(m["time_delta_s"] == pytest.approx(-1.8, abs=0.02) for m in r["minisectors"])


def test_braking_point_difference_sign_and_size():
    late, early = make_lap(brake_at=830), make_lap(brake_at=800)
    r = compare_laps(late, early, "late", "early")
    assert len(r["braking"]) == 1
    # A brakes 30 m later; grid step 5 m and length normalisation give a small tolerance.
    assert r["braking"][0]["braking_point_diff_m"] == pytest.approx(30.0, abs=8.0)
    # The fixtures are the same profile shifted by 30 m, so lap times are equal by construction.
    assert abs(r["lap_time_delta_s"]) < 0.05


def test_corner_detection_and_speed_deltas():
    a, b = make_lap(v_corner=90), make_lap(v_corner=80)
    r = compare_laps(a, b, "A", "B")
    assert len(r["corners"]) == 1
    c = r["corners"][0]
    assert c["apex_speed_a_kph"] - c["apex_speed_b_kph"] == pytest.approx(10.0, abs=1.5)
    assert r["lap_time_delta_s"] < 0  # higher minimum speed -> faster lap


def test_mismatched_lap_lengths_rejected():
    with pytest.raises(ValueError, match="same circuit"):
        compare_laps(make_lap(length=2000), make_lap(length=3000), "A", "B")


def test_braking_zone_blips_ignored():
    lap = make_lap()
    lap.loc[10:11, "brake_pct"] = 100.0  # 2-sample blip on the straight
    g = resample_to_distance(lap, 5.0)
    assert len(braking_zones(g)) == 1


def test_detect_corners_none_on_flat_speed():
    g = pd.DataFrame({"distance_m": np.arange(0, 1000, 5.0), "speed_kph": 200.0})
    assert detect_corners(g) == []


def test_explanations_reference_computed_numbers():
    r = compare_laps(make_lap(v_corner=95), make_lap(v_corner=80), "A", "B")
    text = " ".join(r["explanations"])
    assert f"{abs(r['lap_time_delta_s']):.3f}" in text


# ---- driver consistency ---------------------------------------------------------------------
def test_driver_profile_braking_std():
    laps = [make_lap(brake_at=b) for b in (800, 804, 796, 800, 808)]
    p = driver_profile(laps)
    std = p["mean_braking_point_std_m"]
    assert std == pytest.approx(np.std([800, 804, 796, 800, 808], ddof=1), abs=2.5)
    with pytest.raises(ValueError):
        driver_profile(laps[:2])
