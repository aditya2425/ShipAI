"""GitHub Actions workflow generator."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class WorkflowStep:
    """A single step in a GitHub Actions job."""
    name: str
    uses: str = ""
    run: str = ""
    with_: dict[str, str] = field(default_factory=dict)
    env: dict[str, str] = field(default_factory=dict)
    if_condition: str = ""

    def to_dict(self) -> dict:
        step: dict = {"name": self.name}
        if self.uses:
            step["uses"] = self.uses
        if self.run:
            step["run"] = self.run
        if self.with_:
            step["with"] = self.with_
        if self.env:
            step["env"] = self.env
        if self.if_condition:
            step["if"] = self.if_condition
        return step


@dataclass
class WorkflowJob:
    """A single job in a GitHub Actions workflow."""
    name: str
    runs_on: str = "ubuntu-latest"
    steps: list[WorkflowStep] = field(default_factory=list)
    needs: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        job: dict = {"runs-on": self.runs_on}
        if self.needs:
            job["needs"] = self.needs
        if self.env:
            job["env"] = self.env
        job["steps"] = [s.to_dict() for s in self.steps]
        return job


@dataclass
class Workflow:
    """A complete GitHub Actions workflow."""
    name: str
    on: dict = field(default_factory=dict)
    jobs: dict[str, WorkflowJob] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "on": self.on,
            "jobs": {name: job.to_dict() for name, job in self.jobs.items()},
        }


def generate_ci_workflow(
    python_version: str = "3.12",
    docker_registry: str = "ghcr.io",
) -> Workflow:
    """Generate the main CI/CD workflow."""

    # ── Test job ────────────────────────────────────────────
    test_steps = [
        WorkflowStep(name="Checkout", uses="actions/checkout@v4"),
        WorkflowStep(
            name="Set up Python",
            uses="actions/setup-python@v5",
            with_={"python-version": python_version},
        ),
        WorkflowStep(
            name="Install dependencies",
            run="pip install -r requirements.txt",
        ),
        WorkflowStep(name="Run tests", run="python -m pytest tests/ -v --tb=short"),
    ]

    test_job = WorkflowJob(name="test", steps=test_steps)

    # ── Lint job ────────────────────────────────────────────
    lint_steps = [
        WorkflowStep(name="Checkout", uses="actions/checkout@v4"),
        WorkflowStep(
            name="Set up Python",
            uses="actions/setup-python@v5",
            with_={"python-version": python_version},
        ),
        WorkflowStep(
            name="Install linters",
            run="pip install ruff bandit",
        ),
        WorkflowStep(name="Ruff check", run="ruff check src/ tests/"),
        WorkflowStep(name="Bandit security", run="bandit -r src/ -ll"),
    ]

    lint_job = WorkflowJob(name="lint", steps=lint_steps)

    # ── Build job ───────────────────────────────────────────
    build_steps = [
        WorkflowStep(name="Checkout", uses="actions/checkout@v4"),
        WorkflowStep(
            name="Set up Docker Buildx",
            uses="docker/setup-buildx-action@v3",
        ),
        WorkflowStep(
            name="Login to registry",
            uses="docker/login-action@v3",
            with_={
                "registry": docker_registry,
                "username": "${{ github.actor }}",
                "password": "${{ secrets.GITHUB_TOKEN }}",
            },
            if_condition="github.event_name == 'push' && github.ref == 'refs/heads/main'",
        ),
        WorkflowStep(
            name="Build and push",
            uses="docker/build-push-action@v5",
            with_={
                "context": ".",
                "push": "${{ github.event_name == 'push' && github.ref == 'refs/heads/main' }}",
                "tags": f"{docker_registry}/${{{{ github.repository }}}}:latest",
                "cache-from": "type=gha",
                "cache-to": "type=gha,mode=max",
            },
        ),
    ]

    build_job = WorkflowJob(
        name="build",
        steps=build_steps,
        needs=["test", "lint"],
    )

    return Workflow(
        name="CI/CD Pipeline",
        on={
            "push": {"branches": ["main"]},
            "pull_request": {"branches": ["main"]},
        },
        jobs={"test": test_job, "lint": lint_job, "build": build_job},
    )


def generate_workflow_yaml(workflow: Workflow) -> str:
    """Generate YAML from a Workflow object (simplified serializer)."""
    d = workflow.to_dict()
    lines = [f"name: {d['name']}", ""]

    # on triggers
    lines.append("on:")
    for trigger, config in d["on"].items():
        lines.append(f"  {trigger}:")
        if isinstance(config, dict):
            for key, value in config.items():
                if isinstance(value, list):
                    lines.append(f"    {key}:")
                    for item in value:
                        lines.append(f"      - {item}")
                else:
                    lines.append(f"    {key}: {value}")

    lines.append("")
    lines.append("jobs:")

    for job_name, job_data in d["jobs"].items():
        lines.append(f"  {job_name}:")
        lines.append(f"    runs-on: {job_data['runs-on']}")
        if "needs" in job_data:
            lines.append(f"    needs: [{', '.join(job_data['needs'])}]")
        if "env" in job_data:
            lines.append("    env:")
            for k, v in job_data["env"].items():
                lines.append(f"      {k}: {v}")
        lines.append("    steps:")
        for step in job_data["steps"]:
            lines.append(f"      - name: {step['name']}")
            if "uses" in step:
                lines.append(f"        uses: {step['uses']}")
            if "run" in step:
                lines.append(f"        run: {step['run']}")
            if "with" in step:
                lines.append("        with:")
                for k, v in step["with"].items():
                    lines.append(f"          {k}: {v}")
            if "env" in step:
                lines.append("        env:")
                for k, v in step["env"].items():
                    lines.append(f"          {k}: {v}")
            if "if" in step:
                lines.append(f"        if: {step['if']}")
        lines.append("")

    return "\n".join(lines)
