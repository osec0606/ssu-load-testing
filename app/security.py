"""Checks on what users may ask the tool to do.

A load tester sends a lot of traffic wherever it is pointed, so every
target URL must be on the allowlist and every number must stay under
the configured caps.
"""
from urllib.parse import urlsplit


class ValidationError(ValueError):
    """Bad input from the user; the message is safe to show them."""


def normalize_url(raw):
    """Return the URL with a scheme, or raise ValidationError."""
    url = (raw or "").strip()
    if not url:
        raise ValidationError("Enter a URL.")
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise ValidationError("Only http:// and https:// URLs can be tested.")
    try:
        parts.port  # "javascript:alert(1)" becomes host "javascript", port "alert(1)"
    except ValueError:
        raise ValidationError(f"'{raw}' is not a valid URL.") from None
    if not parts.hostname:
        raise ValidationError(f"'{raw}' is not a valid URL.")
    if parts.username or parts.password:
        raise ValidationError("URLs with a username or password are not allowed.")
    return url


def host_allowed(host, allowed_hosts):
    host = host.lower().rstrip(".")
    for pattern in allowed_hosts:
        pattern = pattern.lower().rstrip(".")
        if pattern == "*" or host == pattern:
            return True
        if pattern.startswith("*.") and (host == pattern[2:] or host.endswith(pattern[1:])):
            return True
    return False


def check_target(raw, allowed_hosts):
    """Normalize a URL and make sure its host is on the allowlist."""
    url = normalize_url(raw)
    host = urlsplit(url).hostname
    if not host_allowed(host, allowed_hosts):
        raise ValidationError(
            f"{host} is not on this tool's list of sites it may test "
            f"({', '.join(allowed_hosts) or 'none'}). Load testing sends a lot of traffic, so "
            f"only sites you own are allowed. If {host} is yours, add it to ALLOWED_HOSTS "
            "when you start the app."
        )
    return url


def bounded_int(value, name, minimum, maximum):
    """Parse a whole number and keep it within [minimum, maximum]."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{name} must be a whole number.") from None
    if not minimum <= number <= maximum:
        raise ValidationError(f"{name} must be between {minimum} and {maximum}.")
    return number
