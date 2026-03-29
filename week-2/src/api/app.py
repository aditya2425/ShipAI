"""FastAPI application with health checks, CORS, and rate limiting."""

from __future__ import annotations

import time
from collections import defaultdict
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from src.config.settings import (
    APP_NAME, APP_VERSION, APP_ENV, CORS_ORIGINS,
    RATE_LIMIT_ENABLED, RATE_LIMIT_REQUESTS, RATE_LIMIT_WINDOW_SECONDS,
    DATABASE_PATH,
)
from src.health.checks import liveness_check, readiness_check, run_health_check


def create_app() -> FastAPI:
    """Application factory."""
    app = FastAPI(
        title=APP_NAME,
        version=APP_VERSION,
        description="ShipAI — Production Deployment Pipeline API",
        docs_url="/docs" if APP_ENV != "production" else None,
        redoc_url="/redoc" if APP_ENV != "production" else None,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Rate limiting state
    _rate_limit_store: dict[str, list[float]] = defaultdict(list)

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        if not RATE_LIMIT_ENABLED:
            return await call_next(request)

        # Skip health endpoints
        if request.url.path in ("/healthz", "/readyz", "/health"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        window_start = now - RATE_LIMIT_WINDOW_SECONDS

        # Clean old entries
        _rate_limit_store[client_ip] = [
            t for t in _rate_limit_store[client_ip] if t > window_start
        ]

        if len(_rate_limit_store[client_ip]) >= RATE_LIMIT_REQUESTS:
            return Response(
                content='{"detail":"Rate limit exceeded"}',
                status_code=429,
                media_type="application/json",
                headers={
                    "Retry-After": str(RATE_LIMIT_WINDOW_SECONDS),
                    "X-RateLimit-Limit": str(RATE_LIMIT_REQUESTS),
                    "X-RateLimit-Remaining": "0",
                },
            )

        _rate_limit_store[client_ip].append(now)
        response = await call_next(request)
        remaining = RATE_LIMIT_REQUESTS - len(_rate_limit_store[client_ip])
        response.headers["X-RateLimit-Limit"] = str(RATE_LIMIT_REQUESTS)
        response.headers["X-RateLimit-Remaining"] = str(max(0, remaining))
        return response

    # ── Health endpoints ────────────────────────────────────
    @app.get("/healthz", tags=["Health"])
    async def healthz():
        """Liveness probe — is the process alive?"""
        return liveness_check()

    @app.get("/readyz", tags=["Health"])
    async def readyz():
        """Readiness probe — is the app ready to serve?"""
        result = readiness_check(db_path=DATABASE_PATH)
        if not result["ready"]:
            raise HTTPException(status_code=503, detail=result)
        return result

    @app.get("/health", tags=["Health"])
    async def health_detail():
        """Detailed health check with all components."""
        report = run_health_check(db_path=DATABASE_PATH, version=APP_VERSION)
        status_code = 200 if report.status != "unhealthy" else 503
        return Response(
            content=_json_dumps(report.to_dict()),
            status_code=status_code,
            media_type="application/json",
        )

    # ── API endpoints ───────────────────────────────────────
    @app.get("/", tags=["Root"])
    async def root():
        return {
            "name": APP_NAME,
            "version": APP_VERSION,
            "environment": APP_ENV,
            "docs": "/docs",
        }

    @app.get("/api/v1/status", tags=["API"])
    async def status():
        """Application status summary."""
        from src.health.checks import get_uptime
        return {
            "app": APP_NAME,
            "version": APP_VERSION,
            "environment": APP_ENV,
            "uptime_seconds": round(get_uptime(), 1),
        }

    return app


def _json_dumps(obj: dict) -> str:
    import json
    return json.dumps(obj, indent=2)


# Default app instance
app = create_app()
