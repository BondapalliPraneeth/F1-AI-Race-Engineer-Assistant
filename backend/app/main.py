import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.v1 import ai as ai_api, analysis, events, health, predict, reports, sessions, strategy, telemetry, weather
from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.logging import configure_logging
from app.services.data_access import NotFound
from telemetry.schema import TelemetryValidationError

log = logging.getLogger("apexmind")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Independent motorsport engineering analysis platform.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def access_log(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        log.info(
            "request",
            extra={"path": request.url.path, "method": request.method, "status": response.status_code,
                   "duration_ms": round((time.perf_counter() - start) * 1000, 1)},
        )
        return response

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    @app.exception_handler(NotFound)
    async def not_found(request: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(TelemetryValidationError)
    async def bad_telemetry(request: Request, exc: TelemetryValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc), "issues": getattr(exc, "issues", [])})

    @app.exception_handler(ValueError)
    async def bad_value(request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    for r in (health.router, events.router, sessions.router, telemetry.router, analysis.router, weather.router,
              predict.router, strategy.router, ai_api.router, reports.router):
        app.include_router(r, prefix="/api/v1")
    return app


app = create_app()
