"""Dockerfile generation with multi-stage build support."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DockerStage:
    """A single stage in a multi-stage Dockerfile."""
    name: str
    base_image: str
    commands: list[str] = field(default_factory=list)

    def render(self) -> str:
        lines = [f"FROM {self.base_image} AS {self.name}"]
        lines.extend(self.commands)
        return "\n".join(lines)


@dataclass
class DockerfileConfig:
    """Complete Dockerfile configuration."""
    stages: list[DockerStage] = field(default_factory=list)
    labels: dict[str, str] = field(default_factory=dict)

    def render(self) -> str:
        parts = []
        for stage in self.stages:
            parts.append(stage.render())
        return "\n\n".join(parts) + "\n"


def generate_api_dockerfile(python_version: str = "3.12") -> str:
    """Generate a multi-stage Dockerfile for the FastAPI service."""
    builder = DockerStage(
        name="builder",
        base_image=f"python:{python_version}-slim",
        commands=[
            "WORKDIR /app",
            "RUN pip install --no-cache-dir --upgrade pip",
            "COPY requirements.txt .",
            "RUN pip install --no-cache-dir --prefix=/install -r requirements.txt",
        ],
    )

    runtime = DockerStage(
        name="runtime",
        base_image=f"python:{python_version}-slim",
        commands=[
            "WORKDIR /app",
            "",
            "# Copy installed packages from builder",
            "COPY --from=builder /install /usr/local",
            "",
            "# Install curl for health checks",
            "RUN apt-get update && apt-get install -y --no-install-recommends curl \\",
            "    && rm -rf /var/lib/apt/lists/*",
            "",
            "# Create non-root user",
            "RUN groupadd -r appuser && useradd -r -g appuser appuser",
            "",
            "# Copy application code",
            "COPY src/ ./src/",
            "COPY main.py .",
            "",
            "# Create data directory",
            "RUN mkdir -p /app/data && chown -R appuser:appuser /app",
            "",
            "USER appuser",
            "",
            "EXPOSE 8000",
            "",
            'HEALTHCHECK --interval=30s --timeout=10s --retries=3 \\',
            '    CMD curl -f http://localhost:8000/healthz || exit 1',
            "",
            'CMD ["python", "-m", "uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", "8000"]',
        ],
    )

    config = DockerfileConfig(stages=[builder, runtime])
    return config.render()


def generate_dashboard_dockerfile(python_version: str = "3.12") -> str:
    """Generate a Dockerfile for the Streamlit dashboard service."""
    builder = DockerStage(
        name="builder",
        base_image=f"python:{python_version}-slim",
        commands=[
            "WORKDIR /app",
            "RUN pip install --no-cache-dir --upgrade pip",
            "COPY requirements.txt .",
            "RUN pip install --no-cache-dir --prefix=/install -r requirements.txt",
        ],
    )

    runtime = DockerStage(
        name="runtime",
        base_image=f"python:{python_version}-slim",
        commands=[
            "WORKDIR /app",
            "COPY --from=builder /install /usr/local",
            "",
            "RUN groupadd -r appuser && useradd -r -g appuser appuser",
            "",
            "COPY src/ ./src/",
            "",
            "RUN mkdir -p /app/data && chown -R appuser:appuser /app",
            "USER appuser",
            "",
            "EXPOSE 8501",
            "",
            'CMD ["python", "-m", "streamlit", "run", "src/frontend/app.py", '
            '"--server.port=8501", "--server.address=0.0.0.0"]',
        ],
    )

    config = DockerfileConfig(stages=[builder, runtime])
    return config.render()


def generate_dockerignore() -> str:
    """Generate a .dockerignore file."""
    return "\n".join([
        "# Python",
        "__pycache__/",
        "*.pyc",
        "*.pyo",
        ".pytest_cache/",
        ".mypy_cache/",
        "*.egg-info/",
        "",
        "# Virtual environments",
        "venv/",
        ".venv/",
        "env/",
        "",
        "# IDE",
        ".vscode/",
        ".idea/",
        "*.swp",
        "*.swo",
        "",
        "# Git",
        ".git/",
        ".gitignore",
        "",
        "# Docker",
        "Dockerfile*",
        "docker-compose*.yml",
        ".dockerignore",
        "",
        "# Docs",
        "README.md",
        "docs/",
        "",
        "# Tests",
        "tests/",
        "",
        "# Data (mount as volume instead)",
        "data/",
        "*.db",
        "",
        "# Environment",
        ".env",
        ".env.*",
        "",
    ])
