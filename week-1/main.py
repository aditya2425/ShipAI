"""ShipAI Week 1 — Dockerize.

Usage:
    python main.py serve              # Run FastAPI server
    python main.py health             # Run health checks
    python main.py generate-docker    # Generate Dockerfile + docker-compose
    python main.py generate-ignore    # Generate .dockerignore
"""

import argparse
import os
import sys

from src.config.settings import API_HOST, API_PORT, API_WORKERS, API_RELOAD, DATABASE_PATH, APP_VERSION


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

    # Dockerfile (API)
    path = os.path.join(out_dir, "Dockerfile")
    with open(path, "w") as f:
        f.write(generate_api_dockerfile())
    print(f"Generated {path}")

    # Dockerfile.dashboard
    path = os.path.join(out_dir, "Dockerfile.dashboard")
    with open(path, "w") as f:
        f.write(generate_dashboard_dockerfile())
    print(f"Generated {path}")

    # docker-compose.yml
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


def main():
    parser = argparse.ArgumentParser(description="ShipAI — Dockerize")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("serve", help="Run FastAPI server")
    subparsers.add_parser("health", help="Run health checks")

    p_docker = subparsers.add_parser("generate-docker", help="Generate Docker files")
    p_docker.add_argument("--output", default=None, help="Output directory")

    p_ignore = subparsers.add_parser("generate-ignore", help="Generate .dockerignore")
    p_ignore.add_argument("--output", default=None, help="Output directory")

    args = parser.parse_args()
    commands = {
        "serve": cmd_serve,
        "health": cmd_health,
        "generate-docker": cmd_generate_docker,
        "generate-ignore": cmd_generate_ignore,
    }
    if args.command in commands:
        commands[args.command](args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
