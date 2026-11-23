"""Re-export: insights live in the pure `telemetry` package so the AI tools can use them without the web app."""
from telemetry.insights import build_insights, session_kpis  # noqa: F401
