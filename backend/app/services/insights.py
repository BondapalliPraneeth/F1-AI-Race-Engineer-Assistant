"""Session-level KPIs and fact-based engineering insights (every statement derives from stored data)."""
from __future__ import annotations

import pandas as pd

from telemetry.laps import format_lap_time, lap_summary, tyre_degradation


def session_kpis(laps: pd.DataFrame) -> dict:
    timed = laps[laps["lap_time_s"].notna() & (laps["lap_number"] > 1)]
    clean = laps[laps["clean"]]
    fast = timed.loc[timed["lap_time_s"].idxmin()]
    best_sectors = {}
    for k in ("s1", "s2", "s3"):
        s = timed.dropna(subset=[f"{k}_s"])
        if len(s):
            r = s.loc[s[f"{k}_s"].idxmin()]
            best_sectors[k] = {"time_s": round(float(r[f"{k}_s"]), 3), "driver": r["driver"], "lap": int(r["lap_number"])}
    board = []
    for drv, g in timed.groupby("driver"):
        c = g[g["clean"]]
        board.append({"driver": drv, "fastest_lap_s": round(float(g["lap_time_s"].min()), 3),
                      "fastest_lap_number": int(g.loc[g["lap_time_s"].idxmin(), "lap_number"]),
                      "median_clean_lap_s": round(float(c["lap_time_s"].median()), 3) if len(c) else None,
                      "laps": int(len(g))})
    board.sort(key=lambda r: r["fastest_lap_s"])
    return {
        "fastest_lap": {"driver": fast["driver"], "lap": int(fast["lap_number"]),
                        "time_s": round(float(fast["lap_time_s"]), 3), "compound": fast["compound"],
                        "formatted": format_lap_time(fast["lap_time_s"])},
        "average_clean_lap_s": round(float(clean["lap_time_s"].mean()), 3) if len(clean) else None,
        "median_clean_lap_s": round(float(clean["lap_time_s"].median()), 3) if len(clean) else None,
        "best_sectors": best_sectors, "leaderboard": board,
        "laps_total": int(len(laps)), "laps_clean": int(len(clean)),
        "neutralised_laps": int(laps["neutralised"].sum()),
        "top_speed_kph": float(laps["st_speed"].max()) if laps["st_speed"].notna().any() else None,
    }


def build_insights(laps: pd.DataFrame, weather: pd.DataFrame, pit_loss_s: float | None) -> list[dict]:
    """Rule-based observations, each with its evidence. Never states anything not in the data."""
    out: list[dict] = []
    k = session_kpis(laps)
    f = k["fastest_lap"]
    out.append({"kind": "pace", "text": f"Fastest lap: {f['driver']} {f['formatted']} on lap {f['lap']}"
                                          f"{' (' + f['compound'].title() + ')' if f['compound'] else ''}."})
    if k["neutralised_laps"]:
        out.append({"kind": "track_status", "text": f"{k['neutralised_laps']} driver-laps overlapped a safety-car/VSC "
                                                    "period and are excluded from clean-pace statistics."})
    if pit_loss_s:
        out.append({"kind": "strategy", "text": f"Measured pit-stop time loss for this circuit: {pit_loss_s:.1f} s "
                                                "(in-lap + out-lap vs. clean reference laps, median of green-flag stops)."})
    deg = pd.DataFrame(tyre_degradation(laps))
    if not deg.empty:
        by = deg.groupby("compound")["slope_s_per_lap"].agg(["median", "count"]).sort_values("median")
        parts = [f"{c.title()} {r['median']:+.3f} s/lap (n={int(r['count'])})" for c, r in by.iterrows()]
        out.append({"kind": "tyres", "text": "Median lap-time trend per lap of tyre age (fuel burn-off included): "
                                             + "; ".join(parts) + "."})
    if not weather.empty:
        wet = bool(weather["rainfall"].fillna(False).any())
        tt = weather["track_temp_c"].dropna()
        txt = f"Rain recorded during session: {'yes' if wet else 'no'}."
        if len(tt):
            txt += f" Track temperature {tt.min():.1f}-{tt.max():.1f} C."
        out.append({"kind": "weather", "text": txt})
    return out
