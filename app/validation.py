"""Input validation helpers shared by the routes.

We validate explicitly here (rather than only via pydantic types) so we can
return precise 400s with clear messages, and so the set of reserved codes lives
in one place.
"""

import re
from urllib.parse import urlparse

# Codes we must never hand out because they collide with real API/app paths.
RESERVED_CODES = {
    "health",
    "api",
    "static",
    "docs",
    "redoc",
    "openapi.json",
    "favicon.ico",
    "",
}

_ALIAS_RE = re.compile(r"^[A-Za-z0-9_-]{3,16}$")
_MAX_URL_LEN = 2048


def validate_long_url(url: str) -> str:
    """Return a cleaned URL or raise ValueError with a human message."""
    url = (url or "").strip()
    if not url:
        raise ValueError("URL must not be empty.")
    if len(url) > _MAX_URL_LEN:
        raise ValueError(f"URL exceeds {_MAX_URL_LEN} characters.")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("URL must start with http:// or https://.")
    if not parsed.netloc:
        raise ValueError("URL must include a host, e.g. https://example.com.")
    return url


def validate_alias(alias: str) -> str:
    """Return a valid custom alias or raise ValueError."""
    alias = alias.strip()
    if not _ALIAS_RE.match(alias):
        raise ValueError(
            "Alias must be 3-16 chars using letters, digits, '_' or '-'."
        )
    if alias.lower() in RESERVED_CODES:
        raise ValueError(f"'{alias}' is reserved and cannot be used.")
    return alias
