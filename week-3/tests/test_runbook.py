"""Tests for deployment runbook generator."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.deploy.runbook import (
    StepStatus, RunbookStep, RunbookPhase, Runbook,
    generate_ecs_runbook, generate_k8s_runbook,
    format_runbook_summary,
)


class TestStepStatus:
    def test_values(self):
        assert StepStatus.PENDING == "pending"
        assert StepStatus.COMPLETED == "completed"
        assert StepStatus.FAILED == "failed"

    def test_all_statuses(self):
        assert len(StepStatus) == 5


class TestRunbookStep:
    def test_basic(self):
        step = RunbookStep(name="Test", description="Run tests")
        assert step.name == "Test"
        assert step.status == StepStatus.PENDING

    def test_to_dict(self):
        step = RunbookStep(
            name="Build", description="Build image",
            commands=["docker build ."],
            check_command="docker images",
            rollback_command="docker rmi myapp",
            estimated_minutes=5,
        )
        d = step.to_dict()
        assert d["name"] == "Build"
        assert len(d["commands"]) == 1
        assert d["check_command"] == "docker images"
        assert d["rollback_command"] == "docker rmi myapp"
        assert d["estimated_minutes"] == 5

    def test_minimal_to_dict(self):
        step = RunbookStep(name="Test", description="Run tests")
        d = step.to_dict()
        assert "commands" not in d
        assert "check_command" not in d
        assert "rollback_command" not in d

    def test_manual_step(self):
        step = RunbookStep(name="Review", description="Manual review", is_manual=True)
        d = step.to_dict()
        assert d["is_manual"] is True


class TestRunbookPhase:
    def test_basic(self):
        phase = RunbookPhase(name="Deploy", steps=[
            RunbookStep(name="Step 1", description="First"),
            RunbookStep(name="Step 2", description="Second"),
        ])
        assert len(phase.steps) == 2

    def test_total_minutes(self):
        phase = RunbookPhase(name="Deploy", steps=[
            RunbookStep(name="S1", description="D1", estimated_minutes=5),
            RunbookStep(name="S2", description="D2", estimated_minutes=10),
        ])
        assert phase.total_minutes == 15

    def test_completed_count(self):
        phase = RunbookPhase(name="Deploy", steps=[
            RunbookStep(name="S1", description="D1", status=StepStatus.COMPLETED),
            RunbookStep(name="S2", description="D2", status=StepStatus.PENDING),
        ])
        assert phase.completed_count == 1

    def test_is_complete_all_done(self):
        phase = RunbookPhase(name="Deploy", steps=[
            RunbookStep(name="S1", description="D1", status=StepStatus.COMPLETED),
            RunbookStep(name="S2", description="D2", status=StepStatus.COMPLETED),
        ])
        assert phase.is_complete

    def test_is_complete_with_skipped(self):
        phase = RunbookPhase(name="Deploy", steps=[
            RunbookStep(name="S1", description="D1", status=StepStatus.COMPLETED),
            RunbookStep(name="S2", description="D2", status=StepStatus.SKIPPED),
        ])
        assert phase.is_complete

    def test_is_not_complete(self):
        phase = RunbookPhase(name="Deploy", steps=[
            RunbookStep(name="S1", description="D1", status=StepStatus.COMPLETED),
            RunbookStep(name="S2", description="D2", status=StepStatus.PENDING),
        ])
        assert not phase.is_complete

    def test_to_dict(self):
        phase = RunbookPhase(name="Deploy", description="Deploy app", steps=[
            RunbookStep(name="S1", description="D1", estimated_minutes=3),
        ])
        d = phase.to_dict()
        assert d["name"] == "Deploy"
        assert d["total_minutes"] == 3
        assert d["total"] == 1


class TestRunbook:
    def test_basic(self):
        runbook = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Pre", steps=[
                RunbookStep(name="S1", description="D1"),
            ]),
        ])
        assert runbook.total_steps == 1

    def test_total_steps(self):
        runbook = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Pre", steps=[
                RunbookStep(name="S1", description="D1"),
                RunbookStep(name="S2", description="D2"),
            ]),
            RunbookPhase(name="Deploy", steps=[
                RunbookStep(name="S3", description="D3"),
            ]),
        ])
        assert runbook.total_steps == 3

    def test_completed_steps(self):
        runbook = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Pre", steps=[
                RunbookStep(name="S1", description="D1", status=StepStatus.COMPLETED),
                RunbookStep(name="S2", description="D2"),
            ]),
        ])
        assert runbook.completed_steps == 1

    def test_total_estimated_minutes(self):
        runbook = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Pre", steps=[
                RunbookStep(name="S1", description="D1", estimated_minutes=5),
            ]),
            RunbookPhase(name="Deploy", steps=[
                RunbookStep(name="S2", description="D2", estimated_minutes=10),
            ]),
        ])
        assert runbook.total_estimated_minutes == 15

    def test_is_complete(self):
        runbook = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Pre", steps=[
                RunbookStep(name="S1", description="D1", status=StepStatus.COMPLETED),
            ]),
        ])
        assert runbook.is_complete

    def test_is_not_complete(self):
        runbook = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Pre", steps=[
                RunbookStep(name="S1", description="D1"),
            ]),
        ])
        assert not runbook.is_complete

    def test_to_dict(self):
        runbook = Runbook(name="Deploy", version="2.0.0", environment="staging")
        d = runbook.to_dict()
        assert d["name"] == "Deploy"
        assert d["version"] == "2.0.0"
        assert d["environment"] == "staging"
        assert d["total_steps"] == 0

    def test_to_markdown(self):
        runbook = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Pre", steps=[
                RunbookStep(
                    name="Test", description="Run tests",
                    commands=["pytest tests/"],
                    check_command="echo $?",
                ),
            ]),
        ])
        md = runbook.to_markdown()
        assert "# Deployment Runbook: Deploy" in md
        assert "Phase 1: Pre" in md
        assert "Step 1.1: Test" in md
        assert "pytest tests/" in md
        assert "```bash" in md

    def test_to_markdown_completed(self):
        runbook = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Pre", steps=[
                RunbookStep(name="Test", description="Run tests",
                            status=StepStatus.COMPLETED),
            ]),
        ])
        md = runbook.to_markdown()
        assert "[x]" in md

    def test_to_markdown_manual(self):
        runbook = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Pre", steps=[
                RunbookStep(name="Review", description="Manual review",
                            is_manual=True),
            ]),
        ])
        md = runbook.to_markdown()
        assert "(MANUAL)" in md

    def test_to_markdown_has_rollback(self):
        runbook = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Deploy", steps=[
                RunbookStep(name="Apply", description="Apply changes",
                            rollback_command="rollback.sh"),
            ]),
        ])
        md = runbook.to_markdown()
        assert "Rollback" in md


class TestGenerateEcsRunbook:
    def test_returns_runbook(self):
        rb = generate_ecs_runbook()
        assert isinstance(rb, Runbook)

    def test_has_phases(self):
        rb = generate_ecs_runbook()
        assert len(rb.phases) == 4

    def test_phase_names(self):
        rb = generate_ecs_runbook()
        names = [p.name for p in rb.phases]
        assert "Pre-Deployment Checks" in names
        assert "Infrastructure Setup" in names
        assert "Application Deployment" in names
        assert "Post-Deployment Verification" in names

    def test_has_steps(self):
        rb = generate_ecs_runbook()
        assert rb.total_steps > 10

    def test_has_estimated_time(self):
        rb = generate_ecs_runbook()
        assert rb.total_estimated_minutes > 0

    def test_custom_app_name(self):
        rb = generate_ecs_runbook(app_name="myapp")
        assert "myapp" in rb.name

    def test_custom_region(self):
        rb = generate_ecs_runbook(region="eu-west-1")
        md = rb.to_markdown()
        assert "eu-west-1" in md

    def test_custom_environment(self):
        rb = generate_ecs_runbook(environment="staging")
        assert rb.environment == "staging"

    def test_has_rollback_commands(self):
        rb = generate_ecs_runbook()
        rollbacks = []
        for phase in rb.phases:
            for step in phase.steps:
                if step.rollback_command:
                    rollbacks.append(step.rollback_command)
        assert len(rollbacks) > 0

    def test_has_manual_steps(self):
        rb = generate_ecs_runbook()
        manual = []
        for phase in rb.phases:
            for step in phase.steps:
                if step.is_manual:
                    manual.append(step)
        assert len(manual) > 0

    def test_generates_valid_markdown(self):
        rb = generate_ecs_runbook()
        md = rb.to_markdown()
        assert len(md) > 500
        assert "# Deployment Runbook" in md


class TestGenerateK8sRunbook:
    def test_returns_runbook(self):
        rb = generate_k8s_runbook()
        assert isinstance(rb, Runbook)

    def test_has_phases(self):
        rb = generate_k8s_runbook()
        assert len(rb.phases) == 3

    def test_has_kubectl_commands(self):
        rb = generate_k8s_runbook()
        md = rb.to_markdown()
        assert "kubectl" in md

    def test_custom_namespace(self):
        rb = generate_k8s_runbook(namespace="staging")
        md = rb.to_markdown()
        assert "staging" in md

    def test_has_rollback(self):
        rb = generate_k8s_runbook()
        rollbacks = []
        for phase in rb.phases:
            for step in phase.steps:
                if step.rollback_command:
                    rollbacks.append(step.rollback_command)
        assert len(rollbacks) > 0
        assert any("rollout undo" in r for r in rollbacks)


class TestFormatRunbookSummary:
    def test_basic(self):
        rb = generate_ecs_runbook()
        summary = format_runbook_summary(rb)
        assert "Runbook:" in summary
        assert "Phases:" in summary
        assert "Steps:" in summary
        assert "Estimated time:" in summary

    def test_shows_progress(self):
        rb = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Pre", steps=[
                RunbookStep(name="S1", description="D1", status=StepStatus.COMPLETED),
                RunbookStep(name="S2", description="D2"),
            ]),
        ])
        summary = format_runbook_summary(rb)
        assert "1/2" in summary

    def test_complete_phase_icon(self):
        rb = Runbook(name="Deploy", phases=[
            RunbookPhase(name="Pre", steps=[
                RunbookStep(name="S1", description="D1", status=StepStatus.COMPLETED),
            ]),
        ])
        summary = format_runbook_summary(rb)
        assert "✓" in summary
