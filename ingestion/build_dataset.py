"""Download real sessions from OpenF1 and store compact, provenance-tagged files.

Output layout (committed for the demo, so the app never depends on live APIs):
  data/sample/<session_key>/meta.json, drivers.json, laps.json, stints.json, weather.json,
  pit.json, race_control.json, telemetry_<driver_number>.parquet (optional)

Usage:  python -m ingestion.build_dataset --year 2024 --meetings 10 --telemetry-for 1,16,44,63
"""
from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from ingestion.openf1_client import OpenF1Client

log = logging.getLogger("build_dataset")
OUT = Path("data/sample")


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def fetch_session_tables(c: OpenF1Client, session: dict) -> dict[str, list[dict]]:
    sk = session["session_key"]
    return {
        "drivers": c.get("drivers", session_key=sk),
        "laps": c.get("laps", session_key=sk),
        "stints": c.get("stints", session_key=sk),
        "weather": c.get("weather", session_key=sk),
        "pit": c.get("pit", session_key=sk),
        "race_control": c.get("race_control", session_key=sk),
    }


def fetch_telemetry(c: OpenF1Client, session: dict, laps: list[dict], driver: int) -> pd.DataFrame | None:
    """car_data (speed/throttle/brake/rpm/gear/drs) + location (x,y), merged on timestamp."""
    dl = [lap for lap in laps if lap["driver_number"] == driver and lap.get("date_start")]
    if not dl:
        return None
    t0 = min(datetime.fromisoformat(x["date_start"]) for x in dl)
    t1 = max(datetime.fromisoformat(x["date_start"]) + timedelta(seconds=x.get("lap_duration") or 120) for x in dl)
    frames_car, frames_loc = [], []
    cur = t0
    while cur < t1:  # 30-minute windows keep each response a manageable size
        nxt = min(cur + timedelta(minutes=30), t1)
        rng = {"date>": _iso(cur), "date<": _iso(nxt)}
        frames_car += c.get("car_data", session_key=session["session_key"], driver_number=driver, **rng)
        frames_loc += c.get("location", session_key=session["session_key"], driver_number=driver, **rng)
        cur = nxt
    if not frames_car:
        return None
    car = pd.DataFrame(frames_car)[["date", "speed", "throttle", "brake", "rpm", "n_gear", "drs"]]
    car["date"] = pd.to_datetime(car["date"], utc=True, format="ISO8601")
    car = car.sort_values("date").drop_duplicates("date")
    if frames_loc:
        loc = pd.DataFrame(frames_loc)[["date", "x", "y"]]
        loc["date"] = pd.to_datetime(loc["date"], utc=True, format="ISO8601")
        loc = loc.sort_values("date").drop_duplicates("date")
        car = pd.merge_asof(car, loc, on="date", direction="nearest", tolerance=pd.Timedelta("400ms"))
    car["driver_number"] = driver
    return car


def build(year: int, session_name: str, meetings: list[str] | None, limit: int | None,
          telemetry_for: list[int], telemetry_meetings: list[str]) -> None:
    c = OpenF1Client()
    sessions = [s for s in c.get("sessions", year=year, session_name=session_name) if not s["is_cancelled"]]
    sessions.sort(key=lambda s: s["date_start"])
    if meetings:
        sessions = [s for s in sessions if s["country_name"] in meetings or s["location"] in meetings]
    if limit:
        sessions = sessions[:limit]
    for s in sessions:
        d = OUT / str(s["session_key"])
        d.mkdir(parents=True, exist_ok=True)
        tables = fetch_session_tables(c, s)
        if not tables["laps"]:
            log.warning("no laps for %s %s; skipped", s["location"], year)
            continue
        meta = {**s, "source": "openf1", "source_url": "https://openf1.org",
                "fetched_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        (d / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        for name, rows in tables.items():
            (d / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
        if s["country_name"] in telemetry_meetings or s["location"] in telemetry_meetings:
            for drv in telemetry_for:
                out = d / f"telemetry_{drv}.parquet"
                if out.exists():
                    continue
                df = fetch_telemetry(c, s, tables["laps"], drv)
                if df is not None:
                    df.to_parquet(out, index=False)
                    log.info("telemetry %s #%s: %d samples", s["location"], drv, len(df))
        log.info("done %s %s (%s)", s["location"], session_name, s["session_key"])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--session-name", default="Race")
    ap.add_argument("--meetings", default="", help="comma list of country/locations; empty = all")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--telemetry-for", default="", help="comma list of driver numbers")
    ap.add_argument("--telemetry-meetings", default="")
    a = ap.parse_args()
    split = lambda t: [x.strip() for x in t.split(",") if x.strip()]  # noqa: E731
    build(a.year, a.session_name, split(a.meetings) or None, a.limit,
          [int(x) for x in split(a.telemetry_for)], split(a.telemetry_meetings))
