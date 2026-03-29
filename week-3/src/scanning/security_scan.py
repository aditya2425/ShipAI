"""Security scanning utilities for CI/CD pipelines."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class ScanFinding:
    """A single security finding."""
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW, INFO
    category: str
    message: str
    file: str = ""
    line: int = 0

    def to_dict(self) -> dict:
        d: dict = {
            "severity": self.severity,
            "category": self.category,
            "message": self.message,
        }
        if self.file:
            d["file"] = self.file
        if self.line:
            d["line"] = self.line
        return d


@dataclass
class ScanReport:
    """Complete security scan report."""
    scanner: str
    passed: bool
    findings: list[ScanFinding] = field(default_factory=list)
    summary: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "scanner": self.scanner,
            "passed": self.passed,
            "findings": [f.to_dict() for f in self.findings],
            "summary": self.summary,
            "total_findings": len(self.findings),
        }


# ── Dependency scanning ────────────────────────────────────────

# Known vulnerable packages (simplified for demonstration)
KNOWN_VULNERABILITIES: dict[str, list[dict]] = {
    "flask": [
        {"below": "2.3.2", "severity": "HIGH", "cve": "CVE-2023-30861",
         "description": "Session cookie vulnerability"},
    ],
    "requests": [
        {"below": "2.31.0", "severity": "MEDIUM", "cve": "CVE-2023-32681",
         "description": "Proxy-Authorization header leak"},
    ],
    "django": [
        {"below": "4.2.4", "severity": "HIGH", "cve": "CVE-2023-41164",
         "description": "Potential DoS in URI validation"},
    ],
    "pillow": [
        {"below": "10.0.1", "severity": "HIGH", "cve": "CVE-2023-44271",
         "description": "Denial of service via large image"},
    ],
    "urllib3": [
        {"below": "2.0.6", "severity": "MEDIUM", "cve": "CVE-2023-43804",
         "description": "Cookie leak on cross-origin redirect"},
    ],
    "cryptography": [
        {"below": "41.0.4", "severity": "HIGH", "cve": "CVE-2023-49083",
         "description": "NULL pointer dereference in PKCS12"},
    ],
    "jinja2": [
        {"below": "3.1.3", "severity": "MEDIUM", "cve": "CVE-2024-22195",
         "description": "XSS via xmlattr filter"},
    ],
}


def _parse_version(version_str: str) -> tuple[int, ...]:
    """Parse a version string into a tuple of ints for comparison."""
    parts = []
    for part in version_str.strip().split("."):
        # Extract leading digits
        match = re.match(r"(\d+)", part)
        if match:
            parts.append(int(match.group(1)))
    return tuple(parts) if parts else (0,)


def _version_below(current: str, threshold: str) -> bool:
    """Check if current version is below threshold."""
    return _parse_version(current) < _parse_version(threshold)


def parse_requirements(content: str) -> list[tuple[str, str]]:
    """Parse requirements.txt content into (package, version) pairs."""
    packages = []
    for line in content.strip().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        # Handle ==, >=, <=, ~=, !=
        for op in ("==", ">=", "<=", "~=", "!="):
            if op in line:
                name, version = line.split(op, 1)
                packages.append((name.strip().lower(), version.strip()))
                break
        else:
            # No version specifier
            packages.append((line.lower(), ""))
    return packages


def scan_dependencies(requirements_content: str) -> ScanReport:
    """Scan requirements for known vulnerabilities."""
    packages = parse_requirements(requirements_content)
    findings: list[ScanFinding] = []
    severity_counts: dict[str, int] = {}

    for pkg_name, pkg_version in packages:
        if pkg_name in KNOWN_VULNERABILITIES and pkg_version:
            for vuln in KNOWN_VULNERABILITIES[pkg_name]:
                if _version_below(pkg_version, vuln["below"]):
                    finding = ScanFinding(
                        severity=vuln["severity"],
                        category="dependency_vulnerability",
                        message=f"{pkg_name}=={pkg_version}: {vuln['cve']} — {vuln['description']}",
                    )
                    findings.append(finding)
                    severity_counts[vuln["severity"]] = severity_counts.get(vuln["severity"], 0) + 1

    has_critical = severity_counts.get("CRITICAL", 0) > 0
    has_high = severity_counts.get("HIGH", 0) > 0

    return ScanReport(
        scanner="dependency_scan",
        passed=not has_critical and not has_high,
        findings=findings,
        summary=severity_counts,
    )


# ── Dockerfile scanning ───────────────────────────────────────

DOCKERFILE_CHECKS = [
    {
        "pattern": re.compile(r"^\s*FROM\s+\S+\s*$", re.MULTILINE),
        "check": "no_tag",
        "severity": "MEDIUM",
        "message": "Base image without explicit tag (avoid using implicit :latest)",
    },
    {
        "pattern": re.compile(r"^\s*USER\s+root\s*$", re.MULTILINE),
        "check": "root_user",
        "severity": "HIGH",
        "message": "Container runs as root user",
    },
    {
        "pattern": re.compile(r"^\s*COPY\s+\.\s+\.\s*$", re.MULTILINE),
        "check": "copy_all",
        "severity": "LOW",
        "message": "COPY . . may include sensitive files; use .dockerignore",
    },
    {
        "pattern": re.compile(r"^\s*ENV\s+\S*(PASSWORD|SECRET|KEY|TOKEN)\s*=\s*\S+", re.MULTILINE | re.IGNORECASE),
        "check": "hardcoded_secret",
        "severity": "CRITICAL",
        "message": "Potential hardcoded secret in ENV directive",
    },
    {
        "pattern": re.compile(r"^\s*EXPOSE\s+22\s*$", re.MULTILINE),
        "check": "ssh_exposed",
        "severity": "HIGH",
        "message": "SSH port exposed in container",
    },
    {
        "pattern": re.compile(r"^\s*RUN\s+.*curl\s+.*\|\s*sh", re.MULTILINE),
        "check": "curl_pipe_sh",
        "severity": "HIGH",
        "message": "Piping curl to shell is risky; download and verify first",
    },
    {
        "pattern": re.compile(r"^\s*ADD\s+https?://", re.MULTILINE),
        "check": "add_remote",
        "severity": "MEDIUM",
        "message": "ADD from URL; prefer COPY with explicit download and verification",
    },
]


def _has_healthcheck(content: str) -> bool:
    """Check if Dockerfile has a HEALTHCHECK instruction."""
    return bool(re.search(r"^\s*HEALTHCHECK\s+", content, re.MULTILINE))


def _has_non_root_user(content: str) -> bool:
    """Check if Dockerfile switches to a non-root user."""
    users = re.findall(r"^\s*USER\s+(\S+)", content, re.MULTILINE)
    for user in users:
        if user.lower() not in ("root", "0"):
            return True
    return False


def scan_dockerfile(content: str, filename: str = "Dockerfile") -> ScanReport:
    """Scan a Dockerfile for security issues."""
    findings: list[ScanFinding] = []
    severity_counts: dict[str, int] = {}

    # Run pattern-based checks
    for check in DOCKERFILE_CHECKS:
        if check["pattern"].search(content):
            finding = ScanFinding(
                severity=check["severity"],
                category=f"dockerfile_{check['check']}",
                message=check["message"],
                file=filename,
            )
            findings.append(finding)
            sev = check["severity"]
            severity_counts[sev] = severity_counts.get(sev, 0) + 1

    # Check for missing HEALTHCHECK
    if not _has_healthcheck(content):
        findings.append(ScanFinding(
            severity="LOW",
            category="dockerfile_no_healthcheck",
            message="No HEALTHCHECK instruction found",
            file=filename,
        ))
        severity_counts["LOW"] = severity_counts.get("LOW", 0) + 1

    # Check for missing non-root user
    if not _has_non_root_user(content):
        findings.append(ScanFinding(
            severity="MEDIUM",
            category="dockerfile_no_user",
            message="No non-root USER specified; container will run as root",
            file=filename,
        ))
        severity_counts["MEDIUM"] = severity_counts.get("MEDIUM", 0) + 1

    has_critical = severity_counts.get("CRITICAL", 0) > 0
    has_high = severity_counts.get("HIGH", 0) > 0

    return ScanReport(
        scanner="dockerfile_scan",
        passed=not has_critical and not has_high,
        findings=findings,
        summary=severity_counts,
    )


# ── Compose file scanning ─────────────────────────────────────

def scan_compose(content: str) -> ScanReport:
    """Scan docker-compose content for security issues."""
    findings: list[ScanFinding] = []
    severity_counts: dict[str, int] = {}

    # Check for privileged mode
    if re.search(r"privileged:\s*true", content, re.IGNORECASE):
        findings.append(ScanFinding(
            severity="CRITICAL",
            category="compose_privileged",
            message="Service running in privileged mode",
        ))
        severity_counts["CRITICAL"] = severity_counts.get("CRITICAL", 0) + 1

    # Check for host network mode
    if re.search(r"network_mode:\s*[\"']?host[\"']?", content, re.IGNORECASE):
        findings.append(ScanFinding(
            severity="MEDIUM",
            category="compose_host_network",
            message="Service using host network mode",
        ))
        severity_counts["MEDIUM"] = severity_counts.get("MEDIUM", 0) + 1

    # Check for sensitive env vars inline
    if re.search(r"(PASSWORD|SECRET|TOKEN|API_KEY)\s*[:=]\s*\S+", content, re.IGNORECASE):
        # Make sure it's not a reference like ${SECRET}
        matches = re.findall(
            r"(PASSWORD|SECRET|TOKEN|API_KEY)\s*[:=]\s*(\S+)", content, re.IGNORECASE
        )
        for _, value in matches:
            if not value.startswith("${") and not value.startswith('"${'):
                findings.append(ScanFinding(
                    severity="HIGH",
                    category="compose_hardcoded_secret",
                    message="Potential hardcoded secret in compose file",
                ))
                severity_counts["HIGH"] = severity_counts.get("HIGH", 0) + 1
                break

    # Check for exposed ports on all interfaces
    port_bindings = re.findall(r"[\"']?(\d+:\d+)[\"']?", content)
    for binding in port_bindings:
        host_port = binding.split(":")[0]
        if int(host_port) < 1024 and int(host_port) not in (80, 443):
            findings.append(ScanFinding(
                severity="LOW",
                category="compose_privileged_port",
                message=f"Binding to privileged port {host_port}",
            ))
            severity_counts["LOW"] = severity_counts.get("LOW", 0) + 1

    # Check for missing restart policy
    if "restart:" not in content and "restart_policy" not in content:
        findings.append(ScanFinding(
            severity="LOW",
            category="compose_no_restart",
            message="No restart policy defined for services",
        ))
        severity_counts["LOW"] = severity_counts.get("LOW", 0) + 1

    has_critical = severity_counts.get("CRITICAL", 0) > 0
    has_high = severity_counts.get("HIGH", 0) > 0

    return ScanReport(
        scanner="compose_scan",
        passed=not has_critical and not has_high,
        findings=findings,
        summary=severity_counts,
    )


# ── Full security scan ────────────────────────────────────────

def run_full_scan(
    requirements_content: str = "",
    dockerfile_content: str = "",
    compose_content: str = "",
) -> list[ScanReport]:
    """Run all security scans and return reports."""
    reports = []
    if requirements_content:
        reports.append(scan_dependencies(requirements_content))
    if dockerfile_content:
        reports.append(scan_dockerfile(dockerfile_content))
    if compose_content:
        reports.append(scan_compose(compose_content))
    return reports


def format_scan_report(report: ScanReport) -> str:
    """Format a scan report for terminal output."""
    icon = "✓" if report.passed else "✗"
    lines = [f"[{icon}] {report.scanner} — {'PASS' if report.passed else 'FAIL'}"]
    if report.summary:
        parts = [f"{k}: {v}" for k, v in sorted(report.summary.items())]
        lines.append(f"    Summary: {', '.join(parts)}")
    for finding in report.findings[:15]:
        prefix = {"CRITICAL": "!!!", "HIGH": "!!", "MEDIUM": "!", "LOW": "~", "INFO": "-"}.get(
            finding.severity, "?"
        )
        loc = f" ({finding.file}:{finding.line})" if finding.file and finding.line else (
            f" ({finding.file})" if finding.file else ""
        )
        lines.append(f"    [{prefix}] {finding.severity}: {finding.message}{loc}")
    return "\n".join(lines)
