"""ShipAI Week 3 — Cloud Deploy.

Usage:
    python main.py serve              # Run FastAPI server
    python main.py health             # Run health checks
    python main.py generate-docker    # Generate Dockerfile + docker-compose
    python main.py generate-ignore    # Generate .dockerignore
    python main.py generate-ci        # Generate GitHub Actions workflow
    python main.py lint               # Run lint checks on source files
    python main.py scan               # Run security scans
    python main.py generate-terraform # Generate Terraform configs
    python main.py generate-k8s      # Generate Kubernetes manifests
    python main.py runbook            # Generate deployment runbook
"""

import argparse
import glob
import os
import sys

from src.config.settings import (
    API_HOST, API_PORT, API_WORKERS, API_RELOAD,
    DATABASE_PATH, APP_VERSION, APP_NAME,
    CI_PYTHON_VERSION, CI_DOCKER_REGISTRY,
    LINT_LINE_LENGTH, LINT_TARGET_VERSION,
    DEPLOY_REGION, DEPLOY_ENVIRONMENT,
    K8S_NAMESPACE, K8S_REPLICAS,
)


def cmd_serve(args):
    """Run the FastAPI server."""
    import uvicorn
    uvicorn.run(
        "src.api.app:app",
        host=API_HOST,
        port=API_PORT,
        workers=API_WORKERS,
        reload=API_RELOAD,
    )


def cmd_health(args):
    """Run health checks and print report."""
    from src.health.checks import run_health_check
    report = run_health_check(db_path=DATABASE_PATH, version=APP_VERSION)
    print(f"Status: {report.status.upper()}")
    print(f"Uptime: {report.uptime_seconds:.1f}s")
    print(f"Version: {report.version}")
    for c in report.components:
        icon = {"healthy": "+", "degraded": "~", "unhealthy": "!"}.get(c.status, "?")
        print(f"  [{icon}] {c.name:15s}  {c.status:10s}  {c.message}")


def cmd_generate_docker(args):
    """Generate Dockerfile and docker-compose.yml."""
    from src.docker.dockerfile import generate_api_dockerfile, generate_dashboard_dockerfile
    from src.docker.compose import get_default_compose

    out_dir = args.output or "."
    os.makedirs(out_dir, exist_ok=True)

    path = os.path.join(out_dir, "Dockerfile")
    with open(path, "w") as f:
        f.write(generate_api_dockerfile())
    print(f"Generated {path}")

    path = os.path.join(out_dir, "Dockerfile.dashboard")
    with open(path, "w") as f:
        f.write(generate_dashboard_dockerfile())
    print(f"Generated {path}")

    compose = get_default_compose()
    path = os.path.join(out_dir, "docker-compose.yml")
    with open(path, "w") as f:
        f.write(compose.to_yaml())
    print(f"Generated {path}")


def cmd_generate_ignore(args):
    """Generate .dockerignore file."""
    from src.docker.dockerfile import generate_dockerignore
    out_dir = args.output or "."
    path = os.path.join(out_dir, ".dockerignore")
    with open(path, "w") as f:
        f.write(generate_dockerignore())
    print(f"Generated {path}")


def cmd_generate_ci(args):
    """Generate GitHub Actions CI/CD workflow."""
    from src.ci.github_actions import generate_ci_workflow, generate_workflow_yaml

    out_dir = args.output or ".github/workflows"
    os.makedirs(out_dir, exist_ok=True)

    workflow = generate_ci_workflow(
        python_version=CI_PYTHON_VERSION,
        docker_registry=CI_DOCKER_REGISTRY,
    )
    yaml_content = generate_workflow_yaml(workflow)

    path = os.path.join(out_dir, "ci.yml")
    with open(path, "w") as f:
        f.write(yaml_content)
    print(f"Generated {path}")
    print(f"  Jobs: {', '.join(workflow.jobs.keys())}")


def cmd_lint(args):
    """Run lint checks on Python source files."""
    from src.lint.rules import (
        LintConfig, check_import_sorting,
        check_no_debug_prints, check_no_secrets,
    )

    search_dirs = args.paths or ["src"]
    py_files = []
    for d in search_dirs:
        py_files.extend(glob.glob(os.path.join(d, "**", "*.py"), recursive=True))

    if not py_files:
        print("No Python files found.")
        return

    print(f"Checking {len(py_files)} files...")

    config = LintConfig(line_length=LINT_LINE_LENGTH, target_version=LINT_TARGET_VERSION)
    if args.show_config:
        print("\n--- Ruff Config ---")
        print(config.to_ruff_toml())

    results = [
        check_import_sorting(py_files),
        check_no_debug_prints(py_files),
        check_no_secrets(py_files),
    ]

    all_passed = True
    for result in results:
        icon = "✓" if result.passed else "✗"
        print(f"  [{icon}] {result.tool}: {result.issue_count} issues")
        for issue in result.issues[:10]:
            print(f"      {issue}")
        if not result.passed:
            all_passed = False

    if all_passed:
        print("\nAll checks passed!")
    else:
        print("\nSome checks failed.")
        sys.exit(1)


def cmd_scan(args):
    """Run security scans."""
    from src.scanning.security_scan import (
        scan_dependencies, scan_dockerfile, scan_compose,
        format_scan_report,
    )

    reports = []

    req_path = args.requirements or "requirements.txt"
    if os.path.exists(req_path):
        with open(req_path, "r") as f:
            content = f.read()
        reports.append(scan_dependencies(content))

    dockerfile_path = args.dockerfile or "Dockerfile"
    if os.path.exists(dockerfile_path):
        with open(dockerfile_path, "r") as f:
            content = f.read()
        reports.append(scan_dockerfile(content, filename=dockerfile_path))

    compose_path = args.compose or "docker-compose.yml"
    if os.path.exists(compose_path):
        with open(compose_path, "r") as f:
            content = f.read()
        reports.append(scan_compose(content))

    if not reports:
        print("No files found to scan.")
        return

    all_passed = True
    for report in reports:
        print(format_scan_report(report))
        print()
        if not report.passed:
            all_passed = False

    if all_passed:
        print("All scans passed!")
    else:
        print("Some scans failed.")
        sys.exit(1)


def cmd_generate_terraform(args):
    """Generate Terraform configuration files."""
    from src.deploy.terraform import generate_ecs_config, generate_tfvars

    out_dir = args.output or "infra"
    os.makedirs(out_dir, exist_ok=True)

    config = generate_ecs_config(
        app_name=APP_NAME.lower(),
        region=DEPLOY_REGION,
        container_port=API_PORT,
    )

    path = os.path.join(out_dir, "main.tf")
    with open(path, "w") as f:
        f.write(config.render_all())
    print(f"Generated {path}")

    tfvars = generate_tfvars({
        "region": DEPLOY_REGION,
        "app_name": APP_NAME.lower(),
        "environment": DEPLOY_ENVIRONMENT,
        "container_port": API_PORT,
    })
    path = os.path.join(out_dir, "terraform.tfvars")
    with open(path, "w") as f:
        f.write(tfvars)
    print(f"Generated {path}")


def cmd_generate_k8s(args):
    """Generate Kubernetes manifests."""
    from src.deploy.kubernetes import (
        generate_app_deployment, generate_app_service,
        generate_app_hpa, render_yaml_manifest,
    )

    out_dir = args.output or "k8s"
    os.makedirs(out_dir, exist_ok=True)
    name = APP_NAME.lower()

    deployment = generate_app_deployment(
        app_name=name, replicas=K8S_REPLICAS,
        port=API_PORT, namespace=K8S_NAMESPACE,
    )
    path = os.path.join(out_dir, "deployment.yaml")
    with open(path, "w") as f:
        f.write(render_yaml_manifest(deployment.to_dict()))
    print(f"Generated {path}")

    service = generate_app_service(
        app_name=name, target_port=API_PORT,
        namespace=K8S_NAMESPACE,
    )
    path = os.path.join(out_dir, "service.yaml")
    with open(path, "w") as f:
        f.write(render_yaml_manifest(service.to_dict()))
    print(f"Generated {path}")

    hpa = generate_app_hpa(app_name=name, namespace=K8S_NAMESPACE)
    path = os.path.join(out_dir, "hpa.yaml")
    with open(path, "w") as f:
        f.write(render_yaml_manifest(hpa.to_dict()))
    print(f"Generated {path}")


def cmd_runbook(args):
    """Generate deployment runbook."""
    from src.deploy.runbook import (
        generate_ecs_runbook, generate_k8s_runbook,
        format_runbook_summary,
    )

    target = args.target or "ecs"
    name = APP_NAME.lower()

    if target == "ecs":
        runbook = generate_ecs_runbook(
            app_name=name, region=DEPLOY_REGION,
            environment=DEPLOY_ENVIRONMENT,
        )
    elif target == "k8s":
        runbook = generate_k8s_runbook(
            app_name=name, namespace=K8S_NAMESPACE,
            environment=DEPLOY_ENVIRONMENT,
        )
    else:
        print(f"Unknown target: {target}. Use 'ecs' or 'k8s'.")
        sys.exit(1)

    if args.markdown:
        print(runbook.to_markdown())
    else:
        print(format_runbook_summary(runbook))


def main():
    parser = argparse.ArgumentParser(description="ShipAI — Cloud Deploy")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("serve", help="Run FastAPI server")
    subparsers.add_parser("health", help="Run health checks")

    p_docker = subparsers.add_parser("generate-docker", help="Generate Docker files")
    p_docker.add_argument("--output", default=None)

    p_ignore = subparsers.add_parser("generate-ignore", help="Generate .dockerignore")
    p_ignore.add_argument("--output", default=None)

    p_ci = subparsers.add_parser("generate-ci", help="Generate GitHub Actions workflow")
    p_ci.add_argument("--output", default=None)

    p_lint = subparsers.add_parser("lint", help="Run lint checks")
    p_lint.add_argument("paths", nargs="*", default=None)
    p_lint.add_argument("--show-config", action="store_true")

    p_scan = subparsers.add_parser("scan", help="Run security scans")
    p_scan.add_argument("--requirements", default=None)
    p_scan.add_argument("--dockerfile", default=None)
    p_scan.add_argument("--compose", default=None)

    p_tf = subparsers.add_parser("generate-terraform", help="Generate Terraform configs")
    p_tf.add_argument("--output", default=None)

    p_k8s = subparsers.add_parser("generate-k8s", help="Generate Kubernetes manifests")
    p_k8s.add_argument("--output", default=None)

    p_rb = subparsers.add_parser("runbook", help="Generate deployment runbook")
    p_rb.add_argument("--target", default="ecs", choices=["ecs", "k8s"])
    p_rb.add_argument("--markdown", action="store_true")

    args = parser.parse_args()
    commands = {
        "serve": cmd_serve,
        "health": cmd_health,
        "generate-docker": cmd_generate_docker,
        "generate-ignore": cmd_generate_ignore,
        "generate-ci": cmd_generate_ci,
        "lint": cmd_lint,
        "scan": cmd_scan,
        "generate-terraform": cmd_generate_terraform,
        "generate-k8s": cmd_generate_k8s,
        "runbook": cmd_runbook,
    }
    if args.command in commands:
        commands[args.command](args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
