"""Security utilities: input sanitization and API key validation."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class SanitizeResult:
    """Result of input sanitization."""
    original: str
    sanitized: str
    was_modified: bool
    issues: list[str]


# Patterns that should be rejected or sanitized
_INJECTION_PATTERNS = [
    (re.compile(r"<script\b[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL), "script_injection"),
    (re.compile(r"javascript:", re.IGNORECASE), "javascript_uri"),
    (re.compile(r"on\w+\s*=", re.IGNORECASE), "event_handler"),
    (re.compile(r"{{.*?}}", re.DOTALL), "template_injection"),
    (re.compile(r"\$\{.*?\}", re.DOTALL), "expression_injection"),
]

# Prompt injection patterns
_PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|above|prior)\s+(instructions|prompts?)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(a|an)\s+", re.IGNORECASE),
    re.compile(r"system\s*:\s*", re.IGNORECASE),
    re.compile(r"<\|im_start\|>", re.IGNORECASE),
    re.compile(r"<\|system\|>", re.IGNORECASE),
]


def sanitize_input(text: str, max_length: int = 10000) -> SanitizeResult:
    """Sanitize user input for safety.

    Removes script tags, template injections, and truncates to max length.
    """
    issues = []
    sanitized = text

    # Length check
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length]
        issues.append(f"truncated_to_{max_length}")

    # Remove dangerous patterns
    for pattern, name in _INJECTION_PATTERNS:
        if pattern.search(sanitized):
            sanitized = pattern.sub("", sanitized)
            issues.append(name)

    # Strip null bytes
    if "\x00" in sanitized:
        sanitized = sanitized.replace("\x00", "")
        issues.append("null_bytes")

    return SanitizeResult(
        original=text,
        sanitized=sanitized.strip(),
        was_modified=sanitized.strip() != text,
        issues=issues,
    )


def detect_prompt_injection(text: str) -> list[str]:
    """Detect common prompt injection attempts.

    Returns list of detected pattern names. Empty = no injection detected.
    """
    detected = []
    for i, pattern in enumerate(_PROMPT_INJECTION_PATTERNS):
        if pattern.search(text):
            detected.append(f"prompt_injection_{i}")
    return detected


def validate_api_key(key: str, min_length: int = 20) -> bool:
    """Basic API key format validation."""
    if not key or len(key) < min_length:
        return False
    # Should be alphanumeric with possible dashes/underscores
    if not re.match(r"^[a-zA-Z0-9_\-]+$", key):
        return False
    return True


def mask_sensitive(text: str) -> str:
    """Mask sensitive values in text (API keys, tokens)."""
    # Mask strings that look like API keys
    masked = re.sub(
        r"(sk-[a-zA-Z0-9]{4})[a-zA-Z0-9]{20,}",
        r"\1****",
        text,
    )
    masked = re.sub(
        r"(key-[a-zA-Z0-9]{4})[a-zA-Z0-9]{20,}",
        r"\1****",
        masked,
    )
    return masked
