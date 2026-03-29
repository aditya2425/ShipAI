"""Tests for security scanning utilities."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.scanning.security_scan import (
    ScanFinding, ScanReport,
    parse_requirements, scan_dependencies,
    scan_dockerfile, scan_compose,
    run_full_scan, format_scan_report,
    _parse_version, _version_below,
)


class TestScanFinding:
    def test_basic(self):
        f = ScanFinding(severity="HIGH", category="test", message="Issue found")
        assert f.severity == "HIGH"

    def test_to_dict(self):
        f = ScanFinding(
            severity="MEDIUM", category="vuln", message="Bad dep",
            file="app.py", line=10,
        )
        d = f.to_dict()
        assert d["severity"] == "MEDIUM"
        assert d["file"] == "app.py"
        assert d["line"] == 10

    def test_to_dict_no_file(self):
        f = ScanFinding(severity="LOW", category="test", message="Info")
        d = f.to_dict()
        assert "file" not in d
        assert "line" not in d


class TestScanReport:
    def test_basic(self):
        r = ScanReport(scanner="test", passed=True)
        assert r.scanner == "test"
        assert r.passed is True

    def test_to_dict(self):
        r = ScanReport(
            scanner="dep_scan", passed=False,
            findings=[ScanFinding(severity="HIGH", category="vuln", message="Bad")],
            summary={"HIGH": 1},
        )
        d = r.to_dict()
        assert d["scanner"] == "dep_scan"
        assert d["total_findings"] == 1
        assert len(d["findings"]) == 1

    def test_empty_report(self):
        r = ScanReport(scanner="test", passed=True)
        d = r.to_dict()
        assert d["total_findings"] == 0


class TestParseVersion:
    def test_simple(self):
        assert _parse_version("1.2.3") == (1, 2, 3)

    def test_two_parts(self):
        assert _parse_version("2.0") == (2, 0)

    def test_with_suffix(self):
        assert _parse_version("1.0.0rc1") == (1, 0, 0)

    def test_empty(self):
        assert _parse_version("") == (0,)


class TestVersionBelow:
    def test_below(self):
        assert _version_below("1.0.0", "2.0.0")

    def test_not_below(self):
        assert not _version_below("3.0.0", "2.0.0")

    def test_equal(self):
        assert not _version_below("2.0.0", "2.0.0")

    def test_minor_below(self):
        assert _version_below("2.30.0", "2.31.0")

    def test_patch_below(self):
        assert _version_below("2.31.0", "2.31.1")


class TestParseRequirements:
    def test_pinned(self):
        content = "flask==2.3.0\nrequests==2.28.0\n"
        pkgs = parse_requirements(content)
        assert ("flask", "2.3.0") in pkgs
        assert ("requests", "2.28.0") in pkgs

    def test_minimum(self):
        content = "fastapi>=0.115.0\n"
        pkgs = parse_requirements(content)
        assert ("fastapi", "0.115.0") in pkgs

    def test_no_version(self):
        content = "pytest\n"
        pkgs = parse_requirements(content)
        assert ("pytest", "") in pkgs

    def test_comments_skipped(self):
        content = "# This is a comment\nflask==2.0.0\n"
        pkgs = parse_requirements(content)
        assert len(pkgs) == 1

    def test_empty_lines_skipped(self):
        content = "flask==2.0.0\n\nrequests==2.28.0\n"
        pkgs = parse_requirements(content)
        assert len(pkgs) == 2

    def test_flags_skipped(self):
        content = "-r base.txt\nflask==2.0.0\n"
        pkgs = parse_requirements(content)
        assert len(pkgs) == 1

    def test_case_normalized(self):
        content = "Flask==2.0.0\n"
        pkgs = parse_requirements(content)
        assert pkgs[0][0] == "flask"


class TestScanDependencies:
    def test_vulnerable_flask(self):
        content = "flask==2.3.0\n"
        report = scan_dependencies(content)
        assert not report.passed
        assert any("CVE-2023-30861" in f.message for f in report.findings)

    def test_safe_flask(self):
        content = "flask==2.3.2\n"
        report = scan_dependencies(content)
        assert report.passed

    def test_vulnerable_requests(self):
        content = "requests==2.28.0\n"
        report = scan_dependencies(content)
        # MEDIUM severity doesn't fail (only CRITICAL/HIGH fail)
        assert report.passed
        assert len(report.findings) > 0

    def test_unknown_package_passes(self):
        content = "my-custom-pkg==1.0.0\n"
        report = scan_dependencies(content)
        assert report.passed
        assert len(report.findings) == 0

    def test_no_version_skipped(self):
        content = "flask\n"
        report = scan_dependencies(content)
        assert report.passed  # No version to compare

    def test_multiple_vulns(self):
        content = "flask==2.0.0\ndjango==4.0.0\n"
        report = scan_dependencies(content)
        assert not report.passed
        assert len(report.findings) >= 2

    def test_scanner_name(self):
        report = scan_dependencies("")
        assert report.scanner == "dependency_scan"

    def test_summary_counts(self):
        content = "flask==2.0.0\n"
        report = scan_dependencies(content)
        assert "HIGH" in report.summary


class TestScanDockerfile:
    def test_good_dockerfile_passes(self):
        content = """FROM python:3.12-slim AS builder
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

FROM python:3.12-slim AS runtime
COPY --from=builder /app /app
RUN useradd -r appuser
USER appuser
HEALTHCHECK CMD curl -f http://localhost:8000/healthz
EXPOSE 8000
"""
        report = scan_dockerfile(content)
        assert report.passed

    def test_root_user_fails(self):
        content = """FROM python:3.12-slim
USER root
HEALTHCHECK CMD curl -f http://localhost:8000/healthz
"""
        report = scan_dockerfile(content)
        assert not report.passed
        assert any("root" in f.message.lower() for f in report.findings)

    def test_no_healthcheck_warning(self):
        content = """FROM python:3.12-slim AS app
RUN useradd -r appuser
USER appuser
"""
        report = scan_dockerfile(content)
        assert any("HEALTHCHECK" in f.message for f in report.findings)

    def test_no_user_warning(self):
        content = """FROM python:3.12-slim AS app
HEALTHCHECK CMD curl -f http://localhost:8000/healthz
"""
        report = scan_dockerfile(content)
        assert any("non-root" in f.message.lower() or "root" in f.message.lower()
                    for f in report.findings)

    def test_hardcoded_secret_critical(self):
        content = """FROM python:3.12-slim
ENV SECRET_KEY=mysupersecretkey
USER appuser
HEALTHCHECK CMD true
"""
        report = scan_dockerfile(content)
        assert not report.passed
        assert any(f.severity == "CRITICAL" for f in report.findings)

    def test_ssh_exposed(self):
        content = """FROM ubuntu:22.04
EXPOSE 22
USER appuser
HEALTHCHECK CMD true
"""
        report = scan_dockerfile(content)
        assert not report.passed
        assert any("SSH" in f.message for f in report.findings)

    def test_curl_pipe_sh(self):
        content = """FROM ubuntu:22.04
RUN curl https://example.com/setup | sh
USER appuser
HEALTHCHECK CMD true
"""
        report = scan_dockerfile(content)
        assert not report.passed

    def test_add_remote_url(self):
        content = """FROM ubuntu:22.04
ADD https://example.com/file.tar.gz /app/
USER appuser
HEALTHCHECK CMD true
"""
        report = scan_dockerfile(content)
        assert any("ADD" in f.message for f in report.findings)

    def test_scanner_name(self):
        report = scan_dockerfile("FROM alpine\nUSER appuser\nHEALTHCHECK CMD true\n")
        assert report.scanner == "dockerfile_scan"

    def test_filename_in_findings(self):
        report = scan_dockerfile("FROM alpine", filename="Dockerfile.api")
        for f in report.findings:
            if f.file:
                assert f.file == "Dockerfile.api"


class TestScanCompose:
    def test_clean_compose_passes(self):
        content = """services:
  api:
    image: myapp:latest
    ports:
      - "8000:8000"
    restart: always
"""
        report = scan_compose(content)
        assert report.passed

    def test_privileged_mode_critical(self):
        content = """services:
  api:
    image: myapp:latest
    privileged: true
    restart: always
"""
        report = scan_compose(content)
        assert not report.passed
        assert any(f.severity == "CRITICAL" for f in report.findings)

    def test_host_network(self):
        content = """services:
  api:
    image: myapp:latest
    network_mode: host
    restart: always
"""
        report = scan_compose(content)
        assert any("host network" in f.message.lower() for f in report.findings)

    def test_hardcoded_secret(self):
        content = """services:
  api:
    image: myapp:latest
    environment:
      PASSWORD: mysecretpassword
    restart: always
"""
        report = scan_compose(content)
        assert not report.passed
        assert any("secret" in f.message.lower() for f in report.findings)

    def test_env_reference_ok(self):
        content = """services:
  api:
    image: myapp:latest
    environment:
      PASSWORD: ${DB_PASSWORD}
    restart: always
"""
        report = scan_compose(content)
        # env var references should not be flagged as hardcoded
        hardcoded = [f for f in report.findings if "hardcoded" in f.category]
        assert len(hardcoded) == 0

    def test_no_restart_policy_warning(self):
        content = """services:
  api:
    image: myapp:latest
    ports:
      - "8000:8000"
"""
        report = scan_compose(content)
        assert any("restart" in f.message.lower() for f in report.findings)

    def test_scanner_name(self):
        report = scan_compose("services:\n  api:\n    restart: always\n")
        assert report.scanner == "compose_scan"


class TestRunFullScan:
    def test_empty_returns_empty(self):
        reports = run_full_scan()
        assert len(reports) == 0

    def test_all_scanners(self):
        reports = run_full_scan(
            requirements_content="flask==2.3.2\n",
            dockerfile_content="FROM python:3.12-slim\nUSER appuser\nHEALTHCHECK CMD true\n",
            compose_content="services:\n  api:\n    restart: always\n",
        )
        assert len(reports) == 3
        scanners = {r.scanner for r in reports}
        assert "dependency_scan" in scanners
        assert "dockerfile_scan" in scanners
        assert "compose_scan" in scanners

    def test_partial_scan(self):
        reports = run_full_scan(requirements_content="flask==2.3.2\n")
        assert len(reports) == 1


class TestFormatScanReport:
    def test_passing_report(self):
        report = ScanReport(scanner="test", passed=True)
        output = format_scan_report(report)
        assert "✓" in output
        assert "PASS" in output

    def test_failing_report(self):
        report = ScanReport(
            scanner="test", passed=False,
            findings=[ScanFinding(severity="HIGH", category="vuln", message="Bad dep")],
            summary={"HIGH": 1},
        )
        output = format_scan_report(report)
        assert "✗" in output
        assert "FAIL" in output
        assert "HIGH" in output

    def test_finding_with_file(self):
        report = ScanReport(
            scanner="test", passed=False,
            findings=[ScanFinding(
                severity="MEDIUM", category="test", message="Issue",
                file="app.py", line=5,
            )],
        )
        output = format_scan_report(report)
        assert "app.py" in output
        assert "5" in output
