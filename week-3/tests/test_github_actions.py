"""Tests for GitHub Actions workflow generator."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ci.github_actions import (
    WorkflowStep, WorkflowJob, Workflow,
    generate_ci_workflow, generate_workflow_yaml,
)


class TestWorkflowStep:
    def test_basic_step(self):
        step = WorkflowStep(name="Checkout", uses="actions/checkout@v4")
        d = step.to_dict()
        assert d["name"] == "Checkout"
        assert d["uses"] == "actions/checkout@v4"

    def test_run_step(self):
        step = WorkflowStep(name="Test", run="pytest tests/")
        d = step.to_dict()
        assert d["run"] == "pytest tests/"
        assert "uses" not in d

    def test_with_params(self):
        step = WorkflowStep(
            name="Setup", uses="actions/setup-python@v5",
            with_={"python-version": "3.12"},
        )
        d = step.to_dict()
        assert d["with"]["python-version"] == "3.12"

    def test_env_vars(self):
        step = WorkflowStep(name="Deploy", run="deploy.sh", env={"TOKEN": "abc"})
        d = step.to_dict()
        assert d["env"]["TOKEN"] == "abc"

    def test_if_condition(self):
        step = WorkflowStep(
            name="Push", run="push.sh",
            if_condition="github.ref == 'refs/heads/main'",
        )
        d = step.to_dict()
        assert d["if"] == "github.ref == 'refs/heads/main'"

    def test_empty_fields_excluded(self):
        step = WorkflowStep(name="Simple", run="echo hi")
        d = step.to_dict()
        assert "uses" not in d
        assert "with" not in d
        assert "env" not in d
        assert "if" not in d

    def test_all_fields(self):
        step = WorkflowStep(
            name="Full", uses="action@v1", run="cmd",
            with_={"k": "v"}, env={"E": "1"}, if_condition="true",
        )
        d = step.to_dict()
        assert len(d) == 6


class TestWorkflowJob:
    def test_basic_job(self):
        job = WorkflowJob(name="test", steps=[
            WorkflowStep(name="Checkout", uses="actions/checkout@v4"),
        ])
        d = job.to_dict()
        assert d["runs-on"] == "ubuntu-latest"
        assert len(d["steps"]) == 1

    def test_custom_runner(self):
        job = WorkflowJob(name="test", runs_on="macos-latest")
        d = job.to_dict()
        assert d["runs-on"] == "macos-latest"

    def test_needs(self):
        job = WorkflowJob(name="deploy", needs=["test", "lint"])
        d = job.to_dict()
        assert d["needs"] == ["test", "lint"]

    def test_no_needs_excluded(self):
        job = WorkflowJob(name="test")
        d = job.to_dict()
        assert "needs" not in d

    def test_env(self):
        job = WorkflowJob(name="test", env={"CI": "true"})
        d = job.to_dict()
        assert d["env"]["CI"] == "true"

    def test_no_env_excluded(self):
        job = WorkflowJob(name="test")
        d = job.to_dict()
        assert "env" not in d

    def test_multiple_steps(self):
        job = WorkflowJob(name="test", steps=[
            WorkflowStep(name="Step 1", run="echo 1"),
            WorkflowStep(name="Step 2", run="echo 2"),
            WorkflowStep(name="Step 3", run="echo 3"),
        ])
        d = job.to_dict()
        assert len(d["steps"]) == 3
        assert d["steps"][0]["name"] == "Step 1"
        assert d["steps"][2]["name"] == "Step 3"


class TestWorkflow:
    def test_basic_workflow(self):
        wf = Workflow(
            name="CI",
            on={"push": {"branches": ["main"]}},
            jobs={"test": WorkflowJob(name="test")},
        )
        d = wf.to_dict()
        assert d["name"] == "CI"
        assert "push" in d["on"]
        assert "test" in d["jobs"]

    def test_multiple_jobs(self):
        wf = Workflow(
            name="CI",
            on={},
            jobs={
                "test": WorkflowJob(name="test"),
                "lint": WorkflowJob(name="lint"),
            },
        )
        d = wf.to_dict()
        assert len(d["jobs"]) == 2

    def test_to_dict_structure(self):
        wf = Workflow(name="Pipeline", on={"push": {}}, jobs={})
        d = wf.to_dict()
        assert "name" in d
        assert "on" in d
        assert "jobs" in d


class TestGenerateCIWorkflow:
    def test_returns_workflow(self):
        wf = generate_ci_workflow()
        assert isinstance(wf, Workflow)

    def test_has_three_jobs(self):
        wf = generate_ci_workflow()
        assert len(wf.jobs) == 3

    def test_has_test_job(self):
        wf = generate_ci_workflow()
        assert "test" in wf.jobs
        d = wf.jobs["test"].to_dict()
        steps = [s["name"] for s in d["steps"]]
        assert "Run tests" in steps

    def test_has_lint_job(self):
        wf = generate_ci_workflow()
        assert "lint" in wf.jobs
        d = wf.jobs["lint"].to_dict()
        steps = [s["name"] for s in d["steps"]]
        assert "Ruff check" in steps
        assert "Bandit security" in steps

    def test_has_build_job(self):
        wf = generate_ci_workflow()
        assert "build" in wf.jobs

    def test_build_depends_on_test_and_lint(self):
        wf = generate_ci_workflow()
        assert "test" in wf.jobs["build"].needs
        assert "lint" in wf.jobs["build"].needs

    def test_custom_python_version(self):
        wf = generate_ci_workflow(python_version="3.11")
        d = wf.jobs["test"].to_dict()
        setup_step = next(s for s in d["steps"] if s["name"] == "Set up Python")
        assert setup_step["with"]["python-version"] == "3.11"

    def test_custom_docker_registry(self):
        wf = generate_ci_workflow(docker_registry="docker.io")
        d = wf.jobs["build"].to_dict()
        login_step = next(s for s in d["steps"] if s["name"] == "Login to registry")
        assert login_step["with"]["registry"] == "docker.io"

    def test_triggers(self):
        wf = generate_ci_workflow()
        assert "push" in wf.on
        assert "pull_request" in wf.on

    def test_pipeline_name(self):
        wf = generate_ci_workflow()
        assert wf.name == "CI/CD Pipeline"


class TestGenerateWorkflowYaml:
    def test_returns_string(self):
        wf = generate_ci_workflow()
        yaml = generate_workflow_yaml(wf)
        assert isinstance(yaml, str)

    def test_has_name(self):
        wf = generate_ci_workflow()
        yaml = generate_workflow_yaml(wf)
        assert "name: CI/CD Pipeline" in yaml

    def test_has_on_triggers(self):
        wf = generate_ci_workflow()
        yaml = generate_workflow_yaml(wf)
        assert "on:" in yaml
        assert "push:" in yaml
        assert "pull_request:" in yaml

    def test_has_jobs(self):
        wf = generate_ci_workflow()
        yaml = generate_workflow_yaml(wf)
        assert "jobs:" in yaml
        assert "test:" in yaml
        assert "lint:" in yaml
        assert "build:" in yaml

    def test_has_runs_on(self):
        wf = generate_ci_workflow()
        yaml = generate_workflow_yaml(wf)
        assert "runs-on: ubuntu-latest" in yaml

    def test_has_steps(self):
        wf = generate_ci_workflow()
        yaml = generate_workflow_yaml(wf)
        assert "steps:" in yaml
        assert "- name: Checkout" in yaml

    def test_has_uses(self):
        wf = generate_ci_workflow()
        yaml = generate_workflow_yaml(wf)
        assert "actions/checkout@v4" in yaml

    def test_has_needs(self):
        wf = generate_ci_workflow()
        yaml = generate_workflow_yaml(wf)
        assert "needs:" in yaml

    def test_non_trivial_output(self):
        wf = generate_ci_workflow()
        yaml = generate_workflow_yaml(wf)
        assert len(yaml) > 200
