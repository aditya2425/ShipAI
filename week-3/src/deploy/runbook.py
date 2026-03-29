"""Deployment runbook generator — step-by-step deployment checklists."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class StepStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class RunbookStep:
    """A single step in a deployment runbook."""
    name: str
    description: str
    commands: list[str] = field(default_factory=list)
    check_command: str = ""
    rollback_command: str = ""
    status: StepStatus = StepStatus.PENDING
    is_manual: bool = False
    estimated_minutes: int = 1

    def to_dict(self) -> dict:
        d: dict = {
            "name": self.name,
            "description": self.description,
            "status": self.status.value,
            "is_manual": self.is_manual,
            "estimated_minutes": self.estimated_minutes,
        }
        if self.commands:
            d["commands"] = self.commands
        if self.check_command:
            d["check_command"] = self.check_command
        if self.rollback_command:
            d["rollback_command"] = self.rollback_command
        return d


@dataclass
class RunbookPhase:
    """A phase containing multiple steps."""
    name: str
    description: str = ""
    steps: list[RunbookStep] = field(default_factory=list)

    @property
    def total_minutes(self) -> int:
        return sum(s.estimated_minutes for s in self.steps)

    @property
    def completed_count(self) -> int:
        return sum(1 for s in self.steps if s.status == StepStatus.COMPLETED)

    @property
    def is_complete(self) -> bool:
        return all(
            s.status in (StepStatus.COMPLETED, StepStatus.SKIPPED)
            for s in self.steps
        )

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "steps": [s.to_dict() for s in self.steps],
            "total_minutes": self.total_minutes,
            "completed": self.completed_count,
            "total": len(self.steps),
        }


@dataclass
class Runbook:
    """A complete deployment runbook."""
    name: str
    version: str = "1.0.0"
    environment: str = "production"
    phases: list[RunbookPhase] = field(default_factory=list)

    @property
    def total_steps(self) -> int:
        return sum(len(p.steps) for p in self.phases)

    @property
    def completed_steps(self) -> int:
        return sum(p.completed_count for p in self.phases)

    @property
    def total_estimated_minutes(self) -> int:
        return sum(p.total_minutes for p in self.phases)

    @property
    def is_complete(self) -> bool:
        return all(p.is_complete for p in self.phases)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "environment": self.environment,
            "phases": [p.to_dict() for p in self.phases],
            "total_steps": self.total_steps,
            "completed_steps": self.completed_steps,
            "total_estimated_minutes": self.total_estimated_minutes,
        }

    def to_markdown(self) -> str:
        """Render runbook as Markdown."""
        lines = [
            f"# Deployment Runbook: {self.name}",
            "",
            f"**Version:** {self.version}",
            f"**Environment:** {self.environment}",
            f"**Estimated Time:** {self.total_estimated_minutes} minutes",
            f"**Total Steps:** {self.total_steps}",
            "",
        ]
        for i, phase in enumerate(self.phases, 1):
            lines.append(f"## Phase {i}: {phase.name}")
            if phase.description:
                lines.append(f"_{phase.description}_")
            lines.append("")
            for j, step in enumerate(phase.steps, 1):
                checkbox = "x" if step.status == StepStatus.COMPLETED else " "
                manual = " (MANUAL)" if step.is_manual else ""
                lines.append(f"- [{checkbox}] **Step {i}.{j}: {step.name}**{manual}")
                lines.append(f"  {step.description}")
                if step.commands:
                    lines.append("  ```bash")
                    for cmd in step.commands:
                        lines.append(f"  {cmd}")
                    lines.append("  ```")
                if step.check_command:
                    lines.append(f"  **Verify:** `{step.check_command}`")
                if step.rollback_command:
                    lines.append(f"  **Rollback:** `{step.rollback_command}`")
                lines.append("")
        return "\n".join(lines)


# ── Preset runbooks ────────────────────────────────────────────

def generate_ecs_runbook(
    app_name: str = "shipai",
    region: str = "us-east-1",
    environment: str = "production",
) -> Runbook:
    """Generate a deployment runbook for AWS ECS."""
    pre_deploy = RunbookPhase(
        name="Pre-Deployment Checks",
        description="Verify prerequisites before deployment",
        steps=[
            RunbookStep(
                name="Verify AWS credentials",
                description="Ensure AWS CLI is configured with correct credentials",
                commands=["aws sts get-caller-identity"],
                check_command="aws sts get-caller-identity --query Account",
                estimated_minutes=1,
            ),
            RunbookStep(
                name="Run test suite",
                description="Execute all tests to confirm code quality",
                commands=["python -m pytest tests/ -v --tb=short"],
                check_command="echo $?",
                estimated_minutes=3,
            ),
            RunbookStep(
                name="Security scan",
                description="Run security scans on dependencies and Docker configs",
                commands=["python main.py scan"],
                estimated_minutes=2,
            ),
            RunbookStep(
                name="Build Docker image",
                description="Build and tag the production Docker image",
                commands=[
                    f"docker build -t {app_name}:latest .",
                    f"docker tag {app_name}:latest ghcr.io/{app_name}:latest",
                ],
                check_command=f"docker images {app_name}:latest --format '{{{{.Size}}}}'",
                estimated_minutes=5,
            ),
        ],
    )

    infra = RunbookPhase(
        name="Infrastructure Setup",
        description="Provision cloud infrastructure with Terraform",
        steps=[
            RunbookStep(
                name="Initialize Terraform",
                description="Initialize Terraform working directory",
                commands=[
                    "cd infra/",
                    "terraform init",
                ],
                check_command="terraform validate",
                estimated_minutes=2,
            ),
            RunbookStep(
                name="Plan infrastructure changes",
                description="Review planned infrastructure changes",
                commands=["terraform plan -out=tfplan"],
                check_command="terraform show tfplan",
                estimated_minutes=2,
                is_manual=True,
            ),
            RunbookStep(
                name="Apply infrastructure",
                description="Apply Terraform changes to create/update resources",
                commands=["terraform apply tfplan"],
                rollback_command="terraform destroy -auto-approve",
                estimated_minutes=10,
                is_manual=True,
            ),
        ],
    )

    deploy = RunbookPhase(
        name="Application Deployment",
        description="Deploy the application to ECS",
        steps=[
            RunbookStep(
                name="Push Docker image",
                description="Push image to container registry",
                commands=[
                    "aws ecr get-login-password | docker login --username AWS --password-stdin ghcr.io",
                    f"docker push ghcr.io/{app_name}:latest",
                ],
                check_command=f"aws ecr describe-images --repository-name {app_name}",
                estimated_minutes=3,
            ),
            RunbookStep(
                name="Update ECS service",
                description="Force new deployment of the ECS service",
                commands=[
                    f"aws ecs update-service --cluster {app_name}-cluster "
                    f"--service {app_name} --force-new-deployment --region {region}",
                ],
                check_command=f"aws ecs describe-services --cluster {app_name}-cluster --services {app_name} --region {region}",
                rollback_command=f"aws ecs update-service --cluster {app_name}-cluster --service {app_name} --task-definition {app_name}:PREVIOUS --region {region}",
                estimated_minutes=5,
            ),
            RunbookStep(
                name="Wait for deployment",
                description="Wait for ECS service to reach steady state",
                commands=[
                    f"aws ecs wait services-stable --cluster {app_name}-cluster "
                    f"--services {app_name} --region {region}",
                ],
                estimated_minutes=5,
            ),
        ],
    )

    post_deploy = RunbookPhase(
        name="Post-Deployment Verification",
        description="Verify deployment health and functionality",
        steps=[
            RunbookStep(
                name="Health check",
                description="Verify application health endpoints respond",
                commands=[
                    "curl -f https://api.example.com/healthz",
                    "curl -f https://api.example.com/readyz",
                ],
                check_command="curl -s https://api.example.com/health | python -m json.tool",
                estimated_minutes=2,
            ),
            RunbookStep(
                name="Smoke test",
                description="Run basic smoke tests against production",
                commands=["curl -s https://api.example.com/ | python -m json.tool"],
                estimated_minutes=2,
            ),
            RunbookStep(
                name="Monitor logs",
                description="Check application logs for errors",
                commands=[
                    f"aws logs tail /ecs/{app_name} --since 5m --region {region}",
                ],
                estimated_minutes=3,
                is_manual=True,
            ),
            RunbookStep(
                name="Update status page",
                description="Update deployment status and notify team",
                is_manual=True,
                estimated_minutes=1,
            ),
        ],
    )

    return Runbook(
        name=f"{app_name} ECS Deployment",
        version="1.0.0",
        environment=environment,
        phases=[pre_deploy, infra, deploy, post_deploy],
    )


def generate_k8s_runbook(
    app_name: str = "shipai",
    namespace: str = "default",
    environment: str = "production",
) -> Runbook:
    """Generate a deployment runbook for Kubernetes."""
    pre_deploy = RunbookPhase(
        name="Pre-Deployment Checks",
        description="Verify prerequisites",
        steps=[
            RunbookStep(
                name="Verify kubectl context",
                description="Ensure kubectl is pointing to the correct cluster",
                commands=["kubectl config current-context", f"kubectl get ns {namespace}"],
                estimated_minutes=1,
            ),
            RunbookStep(
                name="Run tests",
                description="Execute test suite",
                commands=["python -m pytest tests/ -v"],
                estimated_minutes=3,
            ),
            RunbookStep(
                name="Build and push image",
                description="Build Docker image and push to registry",
                commands=[
                    f"docker build -t ghcr.io/{app_name}:latest .",
                    f"docker push ghcr.io/{app_name}:latest",
                ],
                estimated_minutes=5,
            ),
        ],
    )

    deploy = RunbookPhase(
        name="Deployment",
        description="Apply Kubernetes manifests",
        steps=[
            RunbookStep(
                name="Apply manifests",
                description="Deploy application manifests",
                commands=[
                    f"kubectl apply -f k8s/deployment.yaml -n {namespace}",
                    f"kubectl apply -f k8s/service.yaml -n {namespace}",
                    f"kubectl apply -f k8s/hpa.yaml -n {namespace}",
                ],
                rollback_command=f"kubectl rollout undo deployment/{app_name} -n {namespace}",
                estimated_minutes=2,
            ),
            RunbookStep(
                name="Wait for rollout",
                description="Wait for deployment to complete",
                commands=[f"kubectl rollout status deployment/{app_name} -n {namespace} --timeout=300s"],
                estimated_minutes=5,
            ),
        ],
    )

    post_deploy = RunbookPhase(
        name="Post-Deployment",
        description="Verify deployment",
        steps=[
            RunbookStep(
                name="Verify pods",
                description="Check that pods are running",
                commands=[f"kubectl get pods -l app={app_name} -n {namespace}"],
                check_command=f"kubectl get pods -l app={app_name} -n {namespace} -o jsonpath='{{.items[*].status.phase}}'",
                estimated_minutes=1,
            ),
            RunbookStep(
                name="Health check",
                description="Port-forward and verify health",
                commands=[
                    f"kubectl port-forward svc/{app_name} 8000:80 -n {namespace} &",
                    "curl -f http://localhost:8000/healthz",
                ],
                estimated_minutes=2,
            ),
        ],
    )

    return Runbook(
        name=f"{app_name} Kubernetes Deployment",
        version="1.0.0",
        environment=environment,
        phases=[pre_deploy, deploy, post_deploy],
    )


def format_runbook_summary(runbook: Runbook) -> str:
    """Format a brief summary of the runbook."""
    lines = [
        f"Runbook: {runbook.name}",
        f"Environment: {runbook.environment}",
        f"Phases: {len(runbook.phases)}",
        f"Steps: {runbook.total_steps}",
        f"Estimated time: {runbook.total_estimated_minutes} min",
        f"Progress: {runbook.completed_steps}/{runbook.total_steps}",
        "",
    ]
    for phase in runbook.phases:
        icon = "✓" if phase.is_complete else "○"
        lines.append(f"  [{icon}] {phase.name} ({phase.completed_count}/{len(phase.steps)} steps)")
    return "\n".join(lines)
