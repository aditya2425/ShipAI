"""Tests for Docker configuration generation."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.docker.dockerfile import (
    DockerStage, DockerfileConfig,
    generate_api_dockerfile, generate_dashboard_dockerfile,
    generate_dockerignore,
)
from src.docker.compose import (
    ServiceConfig, ComposeConfig,
    get_default_compose,
)


class TestDockerStage:
    def test_render(self):
        stage = DockerStage(
            name="builder", base_image="python:3.12-slim",
            commands=["WORKDIR /app", "COPY . ."],
        )
        rendered = stage.render()
        assert "FROM python:3.12-slim AS builder" in rendered
        assert "WORKDIR /app" in rendered
        assert "COPY . ." in rendered


class TestDockerfileConfig:
    def test_multi_stage(self):
        config = DockerfileConfig(stages=[
            DockerStage(name="builder", base_image="python:3.12"),
            DockerStage(name="runtime", base_image="python:3.12-slim"),
        ])
        rendered = config.render()
        assert "FROM python:3.12 AS builder" in rendered
        assert "FROM python:3.12-slim AS runtime" in rendered


class TestGenerateAPIDockerfile:
    def test_has_multi_stage(self):
        df = generate_api_dockerfile()
        assert "AS builder" in df
        assert "AS runtime" in df

    def test_has_workdir(self):
        assert "WORKDIR /app" in generate_api_dockerfile()

    def test_has_non_root_user(self):
        df = generate_api_dockerfile()
        assert "appuser" in df
        assert "USER appuser" in df

    def test_has_healthcheck(self):
        assert "HEALTHCHECK" in generate_api_dockerfile()

    def test_has_expose(self):
        assert "EXPOSE 8000" in generate_api_dockerfile()

    def test_copies_from_builder(self):
        assert "--from=builder" in generate_api_dockerfile()

    def test_installs_curl(self):
        assert "curl" in generate_api_dockerfile()

    def test_custom_python_version(self):
        df = generate_api_dockerfile(python_version="3.11")
        assert "python:3.11-slim" in df


class TestGenerateDashboardDockerfile:
    def test_has_multi_stage(self):
        df = generate_dashboard_dockerfile()
        assert "AS builder" in df
        assert "AS runtime" in df

    def test_exposes_streamlit_port(self):
        assert "8501" in generate_dashboard_dockerfile()

    def test_has_non_root_user(self):
        assert "USER appuser" in generate_dashboard_dockerfile()


class TestGenerateDockerignore:
    def test_ignores_pycache(self):
        assert "__pycache__" in generate_dockerignore()

    def test_ignores_env(self):
        assert ".env" in generate_dockerignore()

    def test_ignores_git(self):
        assert ".git/" in generate_dockerignore()

    def test_ignores_tests(self):
        assert "tests/" in generate_dockerignore()

    def test_ignores_venv(self):
        assert "venv/" in generate_dockerignore()


class TestServiceConfig:
    def test_basic_service(self):
        s = ServiceConfig(name="api", image="myapp:latest", ports=["8000:8000"])
        d = s.to_dict()
        assert d["image"] == "myapp:latest"
        assert "8000:8000" in d["ports"]

    def test_build_config(self):
        s = ServiceConfig(name="api", build=".", dockerfile="Dockerfile.custom")
        d = s.to_dict()
        assert d["build"]["context"] == "."
        assert d["build"]["dockerfile"] == "Dockerfile.custom"

    def test_empty_fields_excluded(self):
        s = ServiceConfig(name="minimal")
        d = s.to_dict()
        assert "image" not in d
        assert "ports" not in d

    def test_healthcheck(self):
        s = ServiceConfig(
            name="api",
            healthcheck={"test": ["CMD", "curl", "-f", "http://localhost:8000/healthz"]},
        )
        d = s.to_dict()
        assert "healthcheck" in d


class TestComposeConfig:
    def test_to_dict(self):
        config = ComposeConfig(
            services=[ServiceConfig(name="web", image="nginx")],
            networks={"default": {"driver": "bridge"}},
        )
        d = config.to_dict()
        assert "web" in d["services"]
        assert "default" in d["networks"]

    def test_to_yaml(self):
        config = ComposeConfig(
            services=[ServiceConfig(name="web", image="nginx", ports=["80:80"])],
        )
        yaml = config.to_yaml()
        assert "web:" in yaml
        assert "nginx" in yaml
        assert "80:80" in yaml


class TestDefaultCompose:
    def test_has_three_services(self):
        compose = get_default_compose()
        assert len(compose.services) == 3

    def test_service_names(self):
        compose = get_default_compose()
        names = {s.name for s in compose.services}
        assert "api" in names
        assert "dashboard" in names
        assert "redis" in names

    def test_api_depends_on_redis(self):
        compose = get_default_compose()
        api = next(s for s in compose.services if s.name == "api")
        assert "redis" in api.depends_on

    def test_has_network(self):
        compose = get_default_compose()
        assert "shipai-net" in compose.networks

    def test_has_volumes(self):
        compose = get_default_compose()
        assert "app-data" in compose.volumes
        assert "redis-data" in compose.volumes

    def test_redis_has_healthcheck(self):
        compose = get_default_compose()
        redis = next(s for s in compose.services if s.name == "redis")
        assert "test" in redis.healthcheck

    def test_generates_valid_yaml(self):
        compose = get_default_compose()
        yaml = compose.to_yaml()
        assert len(yaml) > 100  # Non-trivial output
        assert "services:" in yaml
