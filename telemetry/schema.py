"""Canonical telemetry schema, column-alias resolution and validation errors."""
from __future__ import annotations

import re

CANONICAL = ["time_s", "distance_m", "speed_kph", "throttle_pct", "brake_pct", "rpm", "gear", "drs"]
OPTIONAL_XY = ["x", "y"]
LAP_COLUMN = "lap_number"  # optional: multi-lap files are split on this column before cleaning

# Normalised header (lower-case, alphanumerics only) -> canonical channel.
ALIASES: dict[str, str] = {
    "time": "time_s", "times": "time_s", "timestamp": "time_s", "sessiontime": "time_s", "laptime": "time_s",
    "elapsed": "time_s", "elapsedtime": "time_s", "times": "time_s", "date": "time_s", "time_s": "time_s",
    "distance": "distance_m", "dist": "distance_m", "lapdistance": "distance_m", "distancem": "distance_m",
    "speed": "speed_kph", "speedkph": "speed_kph", "speedkmh": "speed_kph", "velocity": "speed_kph",
    "throttle": "throttle_pct", "throttlepct": "throttle_pct", "tps": "throttle_pct", "throttlepos": "throttle_pct",
    "brake": "brake_pct", "brakepct": "brake_pct", "brakepressure": "brake_pct", "brakepos": "brake_pct",
    "rpm": "rpm", "enginerpm": "rpm", "enginespeed": "rpm",
    "gear": "gear", "ngear": "gear", "gearno": "gear",
    "drs": "drs", "x": "x", "y": "y",
    "lap": "lap_number", "lapnumber": "lap_number", "lapno": "lap_number", "lapnum": "lap_number",
}


class TelemetryValidationError(ValueError):
    """Raised when uploaded telemetry cannot be used; `issues` lists every problem found."""

    def __init__(self, issues: list[str]) -> None:
        super().__init__("; ".join(issues))
        self.issues = issues


def normalise_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower().replace("[", "").replace("]", ""))


def resolve_columns(columns: list[str]) -> dict[str, str]:
    """Map original headers to canonical names (first match wins; unknown headers are ignored)."""
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for col in columns:  # exact canonical headers take priority over aliases
        if col in CANONICAL or col in OPTIONAL_XY:
            mapping[col] = col
            used.add(col)
    for col in columns:
        if col in mapping:
            continue
        canon = ALIASES.get(normalise_header(col))
        if canon and canon not in used:
            mapping[col] = canon
            used.add(canon)
    return mapping
