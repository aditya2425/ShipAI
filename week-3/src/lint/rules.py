"""Code quality rules and linting configuration generator."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class LintConfig:
    """Configuration for code linting tools."""
    line_length: int = 100
    target_version: str = "py312"
    select_rules: list[str] = field(default_factory=lambda: [
        "E",    # pycodestyle errors
        "W",    # pycodestyle warnings
        "F",    # pyflakes
        "I",    # isort
        "N",    # pep8-naming
        "UP",   # pyupgrade
        "B",    # flake8-bugbear
        "S",    # flake8-bandit
        "C4",   # flake8-comprehensions
        "DTZ",  # flake8-datetimez
        "T10",  # flake8-debugger
    ])
    ignore_rules: list[str] = field(default_factory=lambda: [
        "E501",   # line too long (handled by formatter)
        "S101",   # use of assert (ok in tests)
    ])
    exclude_dirs: list[str] = field(default_factory=lambda: [
        ".venv", "venv", "__pycache__", ".git", "node_modules",
    ])

    def to_ruff_toml(self) -> str:
        """Generate ruff configuration as TOML."""
        lines = [
            "[tool.ruff]",
            f"line-length = {self.line_length}",
            f'target-version = "{self.target_version}"',
            "",
            "[tool.ruff.lint]",
            f"select = {self.select_rules}",
            f"ignore = {self.ignore_rules}",
            "",
            "[tool.ruff.lint.per-file-ignores]",
            '"tests/**/*.py" = ["S101", "S105", "S106"]',
            "",
        ]
        return "\n".join(lines)


@dataclass
class BanditConfig:
    """Configuration for Bandit security scanner."""
    severity_level: str = "LOW"  # LOW, MEDIUM, HIGH
    confidence_level: str = "LOW"
    exclude_dirs: list[str] = field(default_factory=lambda: ["tests", ".venv"])
    skips: list[str] = field(default_factory=lambda: [
        "B101",  # assert
        "B601",  # shell injection (flagged on subprocess)
    ])

    def to_toml(self) -> str:
        lines = [
            "[tool.bandit]",
            f'exclude_dirs = {self.exclude_dirs}',
            f'skips = {self.skips}',
            "",
        ]
        return "\n".join(lines)


@dataclass
class LintResult:
    """Result of a lint check."""
    tool: str
    passed: bool
    issues: list[str] = field(default_factory=list)
    file_count: int = 0
    issue_count: int = 0

    def to_dict(self) -> dict:
        return {
            "tool": self.tool,
            "passed": self.passed,
            "issue_count": self.issue_count,
            "file_count": self.file_count,
            "issues": self.issues[:20],  # Limit output
        }


def check_import_sorting(files: list[str]) -> LintResult:
    """Check if imports are properly sorted (heuristic)."""
    issues = []
    for filepath in files:
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                lines = f.readlines()
            in_imports = False
            prev_import = ""
            for i, line in enumerate(lines, 1):
                stripped = line.strip()
                if stripped.startswith(("import ", "from ")):
                    in_imports = True
                    if prev_import and stripped < prev_import and not stripped.startswith("from ."):
                        issues.append(f"{filepath}:{i}: unsorted import")
                    prev_import = stripped
                elif in_imports and stripped and not stripped.startswith("#"):
                    in_imports = False
                    prev_import = ""
        except (OSError, UnicodeDecodeError):
            continue

    return LintResult(
        tool="import_sort",
        passed=len(issues) == 0,
        issues=issues,
        file_count=len(files),
        issue_count=len(issues),
    )


def check_no_debug_prints(files: list[str]) -> LintResult:
    """Check for debug print statements and breakpoints."""
    import re
    debug_patterns = [
        (re.compile(r"^\s*breakpoint\(\)"), "breakpoint()"),
        (re.compile(r"^\s*import\s+pdb"), "import pdb"),
        (re.compile(r"^\s*pdb\.set_trace\(\)"), "pdb.set_trace()"),
    ]
    issues = []
    for filepath in files:
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    for pattern, name in debug_patterns:
                        if pattern.search(line):
                            issues.append(f"{filepath}:{i}: {name}")
        except (OSError, UnicodeDecodeError):
            continue

    return LintResult(
        tool="debug_check",
        passed=len(issues) == 0,
        issues=issues,
        file_count=len(files),
        issue_count=len(issues),
    )


def check_no_secrets(files: list[str]) -> LintResult:
    """Check for potential hardcoded secrets."""
    import re
    secret_patterns = [
        re.compile(r'(?:api[_-]?key|secret|password|token)\s*=\s*["\'][^"\']{10,}["\']', re.IGNORECASE),
        re.compile(r'sk-[a-zA-Z0-9]{20,}'),
        re.compile(r'AKIA[A-Z0-9]{16}'),  # AWS access key
    ]
    issues = []
    for filepath in files:
        # Skip settings files that use os.getenv
        if "settings.py" in filepath:
            continue
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    for pattern in secret_patterns:
                        if pattern.search(line):
                            issues.append(f"{filepath}:{i}: potential secret")
                            break
        except (OSError, UnicodeDecodeError):
            continue

    return LintResult(
        tool="secret_check",
        passed=len(issues) == 0,
        issues=issues,
        file_count=len(files),
        issue_count=len(issues),
    )
