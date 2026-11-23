"""Structured tools the race engineer can call. Every tool returns real computed data from stored laps/telemetry.

A tool never invents values: if data is missing it returns {"error": "..."} which the engineer must relay.
`ctx` is any object providing: laps() -> DataFrame, weather() -> DataFrame, lap_telemetry(driver, lap) ->
(DataFrame, lap_time_s), pit_loss() -> (seconds|None, source), total_laps() -> int, session_label() -> str.
"""
from __future__ import annotations

from typing import Any, Callable

from ml.predict import ModelUnavailable, predict_next_lap
from strategy.simulator import full_analysis
from strategy.weather import weather_sensitivity, weather_summary
from telemetry.compare import compare_laps
from telemetry.laps import compare_drivers, lap_summary, sector_delta, tyre_degradation


def _round(o: Any, n: int = 3) -> Any:
    if isinstance(o, dict):
        return {k: _round(v, n) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_round(v, n) for v in o]
    if isinstance(o, float):
        return None if o != o else round(o, n)
    if hasattr(o, "item"):
        return _round(o.item(), n)
    return o


def _driver_prop(desc="Three-letter driver code, e.g. VER"):
    return {"type": "string", "description": desc}


TOOL_SPECS: list[dict] = [
    {"name": "get_session_summary", "description": "Fastest lap, leaderboard, averages and best sectors for the loaded session.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "get_driver_telemetry", "description": "Summary of one lap's cleaned telemetry: top speed, braking zones, corners.",
     "input_schema": {"type": "object", "properties": {"driver": _driver_prop(), "lap": {"type": "integer"}},
                      "required": ["driver", "lap"]}},
    {"name": "compare_laps", "description": "Distance-aligned comparison of two laps: where time is gained/lost, braking and corner differences.",
     "input_schema": {"type": "object", "properties": {"driver_a": _driver_prop(), "lap_a": {"type": "integer"},
                                                      "driver_b": _driver_prop(), "lap_b": {"type": "integer"}},
                      "required": ["driver_a", "lap_a", "driver_b", "lap_b"]}},
    {"name": "compare_drivers", "description": "Compare two drivers' pace, sectors and consistency over the session.",
     "input_schema": {"type": "object", "properties": {"driver_a": _driver_prop(), "driver_b": _driver_prop()},
                      "required": ["driver_a", "driver_b"]}},
    {"name": "calculate_sector_delta", "description": "Sector-by-sector time difference between two laps (positive = A slower).",
     "input_schema": {"type": "object", "properties": {"driver_a": _driver_prop(), "lap_a": {"type": "integer"},
                                                      "driver_b": _driver_prop(), "lap_b": {"type": "integer"}},
                      "required": ["driver_a", "lap_a", "driver_b", "lap_b"]}},
    {"name": "predict_lap_time", "description": "Predict a driver's lap time from their history, tyres and weather (with typical error).",
     "input_schema": {"type": "object", "properties": {"driver": _driver_prop(), "lap": {"type": "integer"}},
                      "required": ["driver", "lap"]}},
    {"name": "simulate_race_strategy", "description": "Rank 1- and 2-stop strategies using a pace model fitted to this session.",
     "input_schema": {"type": "object", "properties": {"safety_car_lap": {"type": "integer"}}, "required": []}},
    {"name": "analyse_tyre_degradation", "description": "Per-stint tyre degradation (seconds per lap of tyre age).",
     "input_schema": {"type": "object", "properties": {"driver": _driver_prop("Optional driver code")}, "required": []}},
    {"name": "get_weather_conditions", "description": "Observed weather summary and its measured effect on lap time.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
]


def _get_session_summary(ctx, **_):
    from telemetry.insights import session_kpis
    return session_kpis(ctx.laps())


def _get_driver_telemetry(ctx, driver: str, lap: int, **_):
    from telemetry.align import resample_to_distance
    from telemetry.compare import braking_zones, detect_corners
    tel, lap_time = ctx.lap_telemetry(driver, lap)
    grid = resample_to_distance(tel, 10.0)
    return {"driver": driver.upper(), "lap": lap, "lap_time_s": lap_time,
            "top_speed_kph": float(grid["speed_kph"].max()), "min_speed_kph": float(grid["speed_kph"].min()),
            "lap_length_m": float(grid["distance_m"].iloc[-1]),
            "n_corners": len(detect_corners(grid)), "n_braking_zones": len(braking_zones(grid)),
            "full_throttle_pct_of_lap": float((grid["throttle_pct"] > 95).mean() * 100)}


def _compare_laps(ctx, driver_a, lap_a, driver_b, lap_b, **_):
    ta, time_a = ctx.lap_telemetry(driver_a, lap_a)
    tb, time_b = ctx.lap_telemetry(driver_b, lap_b)
    r = compare_laps(ta, tb, f"{driver_a.upper()} L{lap_a}", f"{driver_b.upper()} L{lap_b}", time_a, time_b)
    r.pop("series", None)  # large arrays are for charts, not for the model
    return r


def _calculate_sector_delta(ctx, driver_a, lap_a, driver_b, lap_b, **_):
    return sector_delta(ctx.laps(), driver_a, lap_a, driver_b, lap_b)


def _predict(ctx, driver, lap, **_):
    return predict_next_lap(ctx.laps(), driver, lap)


def _strategy(ctx, safety_car_lap: int | None = None, **_):
    pit, src = ctx.pit_loss()
    out = full_analysis(ctx.laps(), ctx.total_laps(), pit, src or "assumption", safety_car_lap)
    return {"recommended": out["recommended"], "ranked": out["ranked"][:3], "pit_loss": out["pit_loss"],
            "sensitivity": out["sensitivity"], "assumptions": out["assumptions"],
            "degradation_s_per_lap": out["model"]["degradation_s_per_lap"], "confidence_note": out["confidence_note"]}


def _tyres(ctx, driver: str | None = None, **_):
    return {"stints": tyre_degradation(ctx.laps(), driver)}


def _weather(ctx, **_):
    return {"summary": weather_summary(ctx.weather()), "sensitivity": weather_sensitivity(ctx.laps())}


EXECUTORS: dict[str, Callable] = {
    "get_session_summary": _get_session_summary, "get_driver_telemetry": _get_driver_telemetry,
    "compare_laps": _compare_laps, "compare_drivers": lambda ctx, driver_a, driver_b, **_: compare_drivers(ctx.laps(), driver_a, driver_b),
    "calculate_sector_delta": _calculate_sector_delta, "predict_lap_time": _predict,
    "simulate_race_strategy": _strategy, "analyse_tyre_degradation": _tyres, "get_weather_conditions": _weather,
}


def execute_tool(ctx, name: str, args: dict) -> dict:
    """Run a tool. Unknown tools, bad arguments and missing data all become {'error': ...} (never a guess)."""
    fn = EXECUTORS.get(name)
    if fn is None:
        return {"error": f"Unknown tool '{name}'"}
    try:
        return _round(fn(ctx, **args))
    except ModelUnavailable as exc:
        return {"error": str(exc)}
    except (KeyError, ValueError, TypeError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    except Exception as exc:  # data/lookup failures from the host (e.g. NotFound) must not crash the conversation
        return {"error": f"{type(exc).__name__}: {exc}"}
