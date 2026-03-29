"""Tests for health check system."""

import os
import sys
import sqlite3

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.health.checks import (
    HealthStatus, ComponentHealth, HealthReport,
    check_database, check_disk_space, check_memory,
    run_health_check, liveness_check, readiness_check, get_uptime,
)


class TestHealthStatus:
    def test_values(self):
        assert HealthStatus.HEALTHY.value == "healthy"
        assert HealthStatus.DEGRADED.value == "degraded"
        assert HealthStatus.UNHEALTHY.value == "unhealthy"

    def test_is_string(self):
        assert isinstance(HealthStatus.HEALTHY, str)


class TestComponentHealth:
    def test_defaults(self):
        c = ComponentHealth(name="test")
        assert c.status == "healthy"
        assert c.latency_ms == 0.0

    def test_to_dict(self):
        c = ComponentHealth(name="db", status="healthy", latency_ms=5.5, message="OK")
        d = c.to_dict()
        assert d["name"] == "db"
        assert d["latency_ms"] == 5.5


class TestHealthReport:
    def test_defaults(self):
        r = HealthReport()
        assert r.status == "healthy"
        assert r.timestamp
        assert r.components == []

    def test_to_dict(self):
        r = HealthReport(
            version="1.0.0",
            components=[ComponentHealth(name="test")],
        )
        d = r.to_dict()
        assert d["version"] == "1.0.0"
        assert len(d["components"]) == 1


class TestCheckDatabase:
    def test_existing_db(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = sqlite3.connect(db_path)
        conn.execute("CREATE TABLE test (id INTEGER)")
        conn.close()
        result = check_database(db_path)
        assert result.status == "healthy"
        assert result.latency_ms >= 0

    def test_nonexistent_db(self):
        result = check_database("/nonexistent/path/test.db")
        assert result.status == "degraded"

    def test_returns_component(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        sqlite3.connect(db_path).close()
        result = check_database(db_path)
        assert isinstance(result, ComponentHealth)
        assert result.name == "database"


class TestCheckDiskSpace:
    def test_returns_healthy(self):
        result = check_disk_space(".", min_free_mb=1)
        assert result.status == "healthy"
        assert result.name == "disk_space"

    def test_very_high_threshold(self):
        result = check_disk_space(".", min_free_mb=999999999)
        assert result.status == "degraded"

    def test_has_details(self):
        result = check_disk_space()
        assert "free_mb" in result.details
        assert "total_mb" in result.details


class TestCheckMemory:
    def test_returns_component(self):
        result = check_memory()
        assert isinstance(result, ComponentHealth)
        assert result.name == "memory"


class TestRunHealthCheck:
    def test_basic_report(self):
        report = run_health_check(version="1.0.0")
        assert isinstance(report, HealthReport)
        assert report.version == "1.0.0"
        assert len(report.components) >= 2  # disk + memory at minimum

    def test_with_database(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        sqlite3.connect(db_path).close()
        report = run_health_check(db_path=db_path)
        names = [c.name for c in report.components]
        assert "database" in names

    def test_overall_status_healthy(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        sqlite3.connect(db_path).close()
        report = run_health_check(db_path=db_path, version="1.0.0")
        assert report.status in ("healthy", "degraded")  # degraded OK if no API keys

    def test_unhealthy_propagates(self):
        report = run_health_check(db_path="/nonexistent/path.db")
        assert report.status in ("degraded", "unhealthy")

    def test_exclude_details(self):
        report = run_health_check(include_details=False)
        names = [c.name for c in report.components]
        assert "api_keys" not in names


class TestLivenessCheck:
    def test_returns_alive(self):
        result = liveness_check()
        assert result["status"] == "alive"
        assert "timestamp" in result


class TestReadinessCheck:
    def test_ready_without_db(self):
        result = readiness_check()
        assert "ready" in result
        assert "status" in result

    def test_ready_with_valid_db(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        sqlite3.connect(db_path).close()
        result = readiness_check(db_path=db_path)
        assert result["ready"] is True


class TestGetUptime:
    def test_uptime_positive(self):
        assert get_uptime() > 0

    def test_uptime_increases(self):
        import time
        u1 = get_uptime()
        time.sleep(0.05)
        u2 = get_uptime()
        assert u2 > u1
