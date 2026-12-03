"""Settings, read from environment variables so nothing secret lives in the code."""
import os


def _int(name, default):
    return int(os.environ.get(name, default))


def _list(name, default):
    raw = os.environ.get(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


class Config:
    # None: create_app() keeps a generated key in instance/secret_key, so open
    # tabs keep working across restarts.
    SECRET_KEY = os.environ.get("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")  # None: SQLite in instance/
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Which hosts the tool may send traffic to. "*" allows any host,
    # "*.example.com" allows example.com and its subdomains.
    ALLOWED_HOSTS = _list("ALLOWED_HOSTS", "localhost,127.0.0.1")

    MAX_REQUESTS = _int("MAX_REQUESTS", 1000)      # per test
    MAX_CONCURRENCY = _int("MAX_CONCURRENCY", 50)  # parallel virtual users
    MAX_URLS = _int("MAX_URLS", 10)                # per multi load test
    REQUEST_TIMEOUT = float(os.environ.get("REQUEST_TIMEOUT", 5))

    K6_MAX_STAGES = _int("K6_MAX_STAGES", 10)
    K6_MAX_VUS = _int("K6_MAX_VUS", 100)
    K6_BINARY = os.environ.get("K6_BINARY", "k6")

    # Servers the Health Check page polls. Empty: the two demo endpoints
    # this app serves itself (one healthy, one failing).
    HEALTH_CHECK_URLS = _list("HEALTH_CHECK_URLS", "")
