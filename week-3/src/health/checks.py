"""Health check implementations for liveness and readiness probes."""

from __future__ import annotations

import os
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


@dataclass
class ComponentHealth:
    """Health status of a single component."""
    name: str
    status: str = HealthStatus.HEALTHY.value
    latency_ms: float = 0.0
    message: str = ""
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "latency_ms": round(self.latency_ms, 2),
            "message": self.message,
            "details": self.details,
        }


@dataclass
class HealthReport:
    """Aggregate health report for all components."""
    status: str = HealthStatus.HEALTHY.value
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    version: str = ""
    uptime_seconds: float = 0.0
    components: list[ComponentHealth] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "timestamp": self.timestamp,
            "version": self.version,
            "uptime_seconds": round(self.uptime_seconds, 1),
            "components": [c.to_dict() for c in self.components],
        }


# Track application start time
_start_time = time.time()


def get_uptime() -> float:
    """Return seconds since application started."""
    return time.time() - _start_time


def check_database(db_path: str) -> ComponentHealth:
    """Check SQLite database connectivity."""
    start = time.perf_counter()
    try:
        if not os.path.exists(db_path):
            return ComponentHealth(
                name="database",
                status=HealthStatus.DEGRADED.value,
                message=f"Database file not found: {db_path}",
            )
        conn = sqlite3.connect(db_path, timeout=3)
        conn.execute("SELECT 1")
        conn.close()
        elapsed = (time.perf_counter() - start) * 1000
        return ComponentHealth(
            name="database",
            status=HealthStatus.HEALTHY.value,
            latency_ms=elapsed,
            message="OK",
        )
    except Exception as e:
        elapsed = (time.perf_counter() - start) * 1000
        return ComponentHealth(
            name="database",
            status=HealthStatus.UNHEALTHY.value,
            latency_ms=elapsed,
            message=str(e),
        )


def check_disk_space(path: str = ".", min_free_mb: int = 100) -> ComponentHealth:
    """Check available disk space."""
    try:
        import shutil
        usage = shutil.disk_usage(path)
        free_mb = usage.free / (1024 * 1024)
        total_mb = usage.total / (1024 * 1024)
        status = HealthStatus.HEALTHY.value if free_mb >= min_free_mb else HealthStatus.DEGRADED.value
        return ComponentHealth(
            name="disk_space",
            status=status,
            message=f"{free_mb:.0f}MB free of {total_mb:.0f}MB",
            details={"free_mb": round(free_mb, 1), "total_mb": round(total_mb, 1)},
        )
    except Exception as e:
        return ComponentHealth(
            name="disk_space",
            status=HealthStatus.UNHEALTHY.value,
            message=str(e),
        )


def check_memory(max_rss_mb: int = 512) -> ComponentHealth:
    """Check process memory usage."""
    try:
        import resource
        rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        rss_mb = rss_kb / 1024  # Linux: KB, macOS: bytes
    except (ImportError, AttributeError):
        # Windows fallback
        try:
            import psutil
            rss_mb = psutil.Process().memory_info().rss / (1024 * 1024)
        except ImportError:
            return ComponentHealth(
                name="memory",
                status=HealthStatus.HEALTHY.value,
                message="Memory check unavailable (install psutil)",
            )

    status = HealthStatus.HEALTHY.value if rss_mb < max_rss_mb else HealthStatus.DEGRADED.value
    return ComponentHealth(
        name="memory",
        status=status,
        message=f"{rss_mb:.0f}MB RSS",
        details={"rss_mb": round(rss_mb, 1), "max_rss_mb": max_rss_mb},
    )


def check_api_keys() -> ComponentHealth:
    """Check if required API keys are configured."""
    from src.config.settings import OPENAI_API_KEY, ANTHROPIC_API_KEY
    missing = []
    if not OPENAI_API_KEY:
        missing.append("OPENAI_API_KEY")
    if not ANTHROPIC_API_KEY:
        missing.append("ANTHROPIC_API_KEY")

    if not missing:
        return ComponentHealth(name="api_keys", status=HealthStatus.HEALTHY.value, message="All keys set")
    else:
        return ComponentHealth(
            name="api_keys",
            status=HealthStatus.DEGRADED.value,
            message=f"Missing: {', '.join(missing)}",
            details={"missing": missing},
        )


def run_health_check(
    db_path: str = "",
    version: str = "1.0.0",
    include_details: bool = True,
) -> HealthReport:
    """Run all health checks and produce a report."""
    components = []

    if db_path:
        components.append(check_database(db_path))
    components.append(check_disk_space())
    components.append(check_memory())
    if include_details:
        components.append(check_api_keys())

    # Overall status = worst component status
    statuses = [c.status for c in components]
    if HealthStatus.UNHEALTHY.value in statuses:
        overall = HealthStatus.UNHEALTHY.value
    elif HealthStatus.DEGRADED.value in statuses:
        overall = HealthStatus.DEGRADED.value
    else:
        overall = HealthStatus.HEALTHY.value

    return HealthReport(
        status=overall,
        version=version,
        uptime_seconds=get_uptime(),
        components=components,
    )


def liveness_check() -> dict:
    """Simple liveness probe — is the process alive?"""
    return {"status": "alive", "timestamp": datetime.now(timezone.utc).isoformat()}


def readiness_check(db_path: str = "") -> dict:
    """Readiness probe — is the application ready to serve?"""
    report = run_health_check(db_path=db_path, include_details=False)
    return {
        "ready": report.status != HealthStatus.UNHEALTHY.value,
        "status": report.status,
    }
