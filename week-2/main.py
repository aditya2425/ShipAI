"""ShipAI Week 2 — CI/CD Pipeline.

Usage:
    python main.py serve              # Run FastAPI server
    python main.py health             # Run health checks
    python main.py generate-docker    # Generate Dockerfile + docker-compose
    python main.py generate-ignore    # Generate .dockerignore
    python main.py generate-ci        # Generate GitHub Actions workflow
    python main.py lint               # Run lint checks on source files
    python main.py scan               # Run security scans
"""

import argparse
import glob
import os
import sys

from src.config.settings import (
    API_HOST, API_PORT, API_WORKERS, API_RELOAD,
    DATABASE_PATH, APP_VERSION,
    CI_PYTHON_VERSION, CI_DOCKER_REGISTRY,
    LINT_LINE_LENGTH, LINT_TARGET_VERSION,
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

    # Collect Python files
    search_dirs = args.paths or ["src"]
    py_files = []
    for d in search_dirs:
        py_files.extend(glob.glob(os.path.join(d, "**", "*.py"), recursive=True))

    if not py_files:
        print("No Python files found.")
        return

    print(f"Checking {len(py_files)} files...")

    # Generate ruff config
    config = LintConfig(line_length=LINT_LINE_LENGTH, target_version=LINT_TARGET_VERSION)
    if args.show_config:
        print("\n--- Ruff Config ---")
        print(config.to_ruff_toml())

    # Run checks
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

    # Scan requirements
    req_path = args.requirements or "requirements.txt"
    if os.path.exists(req_path):
        with open(req_path, "r") as f:
            content = f.read()
        report = scan_dependencies(content)
        reports.append(report)
    else:
        print(f"Warning: {req_path} not found, skipping dependency scan")

    # Scan Dockerfile
    dockerfile_path = args.dockerfile or "Dockerfile"
    if os.path.exists(dockerfile_path):
        with open(dockerfile_path, "r") as f:
            content = f.read()
        report = scan_dockerfile(content, filename=dockerfile_path)
        reports.append(report)

    # Scan compose
    compose_path = args.compose or "docker-compose.yml"
    if os.path.exists(compose_path):
        with open(compose_path, "r") as f:
            content = f.read()
        report = scan_compose(content)
        reports.append(report)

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


def main():
    parser = argparse.ArgumentParser(description="ShipAI — CI/CD Pipeline")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("serve", help="Run FastAPI server")
    subparsers.add_parser("health", help="Run health checks")

    p_docker = subparsers.add_parser("generate-docker", help="Generate Docker files")
    p_docker.add_argument("--output", default=None, help="Output directory")

    p_ignore = subparsers.add_parser("generate-ignore", help="Generate .dockerignore")
    p_ignore.add_argument("--output", default=None, help="Output directory")

    p_ci = subparsers.add_parser("generate-ci", help="Generate GitHub Actions workflow")
    p_ci.add_argument("--output", default=None, help="Output directory")

    p_lint = subparsers.add_parser("lint", help="Run lint checks")
    p_lint.add_argument("paths", nargs="*", default=None, help="Directories to scan")
    p_lint.add_argument("--show-config", action="store_true", help="Print ruff config")

    p_scan = subparsers.add_parser("scan", help="Run security scans")
    p_scan.add_argument("--requirements", default=None, help="Path to requirements.txt")
    p_scan.add_argument("--dockerfile", default=None, help="Path to Dockerfile")
    p_scan.add_argument("--compose", default=None, help="Path to docker-compose.yml")

    args = parser.parse_args()
    commands = {
        "serve": cmd_serve,
        "health": cmd_health,
        "generate-docker": cmd_generate_docker,
        "generate-ignore": cmd_generate_ignore,
        "generate-ci": cmd_generate_ci,
        "lint": cmd_lint,
        "scan": cmd_scan,
    }
    if args.command in commands:
        commands[args.command](args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
