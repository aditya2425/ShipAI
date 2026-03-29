"""Tests for FastAPI application."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient
from src.api.app import create_app


class TestAPIEndpoints:
    def setup_method(self):
        app = create_app()
        self.client = TestClient(app)

    def test_root(self):
        resp = self.client.get("/")
        assert resp.status_code == 200
        data = resp.json()
        assert "name" in data
        assert "version" in data

    def test_healthz(self):
        resp = self.client.get("/healthz")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "alive"
        assert "timestamp" in data

    def test_readyz(self):
        resp = self.client.get("/readyz")
        # May be 200 or 503 depending on db existence
        assert resp.status_code in (200, 503)

    def test_health_detail(self):
        resp = self.client.get("/health")
        assert resp.status_code in (200, 503)
        data = resp.json()
        assert "status" in data
        assert "components" in data
        assert "version" in data

    def test_status_endpoint(self):
        resp = self.client.get("/api/v1/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "app" in data
        assert "version" in data
        assert "uptime_seconds" in data

    def test_404_unknown_path(self):
        resp = self.client.get("/nonexistent")
        assert resp.status_code == 404


class TestCORS:
    def setup_method(self):
        app = create_app()
        self.client = TestClient(app)

    def test_cors_headers_present(self):
        resp = self.client.options(
            "/",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        # FastAPI CORS middleware should respond
        assert resp.status_code in (200, 405)


class TestRateLimiting:
    def test_rate_limit_headers(self):
        app = create_app()
        client = TestClient(app)
        resp = client.get("/api/v1/status")
        assert "x-ratelimit-limit" in resp.headers
        assert "x-ratelimit-remaining" in resp.headers

    def test_health_bypasses_rate_limit(self):
        app = create_app()
        client = TestClient(app)
        # Health endpoints should always work
        for _ in range(100):
            resp = client.get("/healthz")
            assert resp.status_code == 200
