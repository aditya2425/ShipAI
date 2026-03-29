"""Docker Compose configuration generator."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ServiceConfig:
    """Configuration for a single Docker Compose service."""
    name: str
    image: str = ""
    build: str = ""  # Build context path
    dockerfile: str = ""
    ports: list[str] = field(default_factory=list)
    environment: dict[str, str] = field(default_factory=dict)
    volumes: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    healthcheck: dict = field(default_factory=dict)
    restart: str = "unless-stopped"
    networks: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        service = {}
        if self.image:
            service["image"] = self.image
        if self.build:
            build_config = {"context": self.build}
            if self.dockerfile:
                build_config["dockerfile"] = self.dockerfile
            service["build"] = build_config
        if self.ports:
            service["ports"] = self.ports
        if self.environment:
            service["environment"] = self.environment
        if self.volumes:
            service["volumes"] = self.volumes
        if self.depends_on:
            service["depends_on"] = self.depends_on
        if self.healthcheck:
            service["healthcheck"] = self.healthcheck
        if self.restart:
            service["restart"] = self.restart
        if self.networks:
            service["networks"] = self.networks
        return service


@dataclass
class ComposeConfig:
    """Docker Compose file configuration."""
    services: list[ServiceConfig] = field(default_factory=list)
    networks: dict[str, dict] = field(default_factory=dict)
    volumes: dict[str, dict] = field(default_factory=dict)

    def to_dict(self) -> dict:
        result: dict = {}
        if self.services:
            result["services"] = {s.name: s.to_dict() for s in self.services}
        if self.networks:
            result["networks"] = self.networks
        if self.volumes:
            result["volumes"] = self.volumes
        return result

    def to_yaml(self) -> str:
        """Generate YAML string (simplified, no external dependency)."""
        return _dict_to_yaml(self.to_dict())


def get_default_compose() -> ComposeConfig:
    """Generate the default ShipAI docker-compose configuration."""
    api_service = ServiceConfig(
        name="api",
        build=".",
        dockerfile="Dockerfile",
        ports=["8000:8000"],
        environment={
            "APP_ENV": "production",
            "DATABASE_PATH": "/app/data/shipai.db",
            "REDIS_URL": "redis://redis:6379/0",
        },
        volumes=["app-data:/app/data"],
        depends_on=["redis"],
        healthcheck={
            "test": ["CMD", "curl", "-f", "http://localhost:8000/healthz"],
            "interval": "30s",
            "timeout": "10s",
            "retries": 3,
            "start_period": "10s",
        },
        networks=["shipai-net"],
    )

    dashboard_service = ServiceConfig(
        name="dashboard",
        build=".",
        dockerfile="Dockerfile.dashboard",
        ports=["8501:8501"],
        environment={
            "DATABASE_PATH": "/app/data/shipai.db",
        },
        volumes=["app-data:/app/data"],
        depends_on=["api"],
        networks=["shipai-net"],
    )

    redis_service = ServiceConfig(
        name="redis",
        image="redis:7-alpine",
        ports=["6379:6379"],
        volumes=["redis-data:/data"],
        healthcheck={
            "test": ["CMD", "redis-cli", "ping"],
            "interval": "10s",
            "timeout": "5s",
            "retries": 3,
        },
        networks=["shipai-net"],
    )

    return ComposeConfig(
        services=[api_service, dashboard_service, redis_service],
        networks={"shipai-net": {"driver": "bridge"}},
        volumes={"app-data": {}, "redis-data": {}},
    )


def _dict_to_yaml(obj: dict | list | str | int | float | bool | None, indent: int = 0) -> str:
    """Minimal YAML serializer (no PyYAML dependency)."""
    prefix = "  " * indent
    lines = []

    if isinstance(obj, dict):
        for key, value in obj.items():
            if isinstance(value, (dict,)):
                lines.append(f"{prefix}{key}:")
                lines.append(_dict_to_yaml(value, indent + 1))
            elif isinstance(value, list):
                lines.append(f"{prefix}{key}:")
                for item in value:
                    if isinstance(item, dict):
                        # First key on same line as dash
                        items = list(item.items())
                        if items:
                            k, v = items[0]
                            lines.append(f"{prefix}  - {k}: {_scalar(v)}")
                            for k2, v2 in items[1:]:
                                lines.append(f"{prefix}    {k2}: {_scalar(v2)}")
                    else:
                        lines.append(f"{prefix}  - {_scalar(item)}")
            else:
                lines.append(f"{prefix}{key}: {_scalar(value)}")
    elif isinstance(obj, list):
        for item in obj:
            lines.append(f"{prefix}- {_scalar(item)}")

    return "\n".join(lines)


def _scalar(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        if any(c in value for c in ":{},[]&*#?|-<>=!%@`"):
            return f'"{value}"'
        return value
    if value is None:
        return "null"
    return str(value)
