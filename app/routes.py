import json

import requests
from flask import Blueprint, current_app, jsonify, make_response, render_template, request

from . import k6
from .loadtest import run_load_test, verdict
from .models import TestResult, db
from .reports import build_pdf
from .security import ValidationError, bounded_int, check_target

bp = Blueprint("main", __name__)


@bp.errorhandler(ValidationError)
def bad_input(exc):
    return jsonify(error=str(exc)), 400


def _cfg(key):
    return current_app.config[key]


@bp.app_context_processor
def page_settings():
    """Limits and allowed hosts, so forms can show them up front."""
    cfg = current_app.config
    return {"allowed_hosts": cfg["ALLOWED_HOSTS"],
            "limits": {"requests": cfg["MAX_REQUESTS"], "users": cfg["MAX_CONCURRENCY"],
                       "urls": cfg["MAX_URLS"], "stages": cfg["K6_MAX_STAGES"],
                       "vus": cfg["K6_MAX_VUS"]}}


TEST_NAMES = {"load-test": "Quick Test", "multi-load-test": "Compare Pages",
              "send_requests": "Simulate Visitors", "health-check": "Server Health"}


def _health_verdict(details):
    healthy = sum(v == "Healthy" for v in details.values())
    total = len(details)
    return {"level": "good" if healthy == total else "bad", "label": f"{healthy}/{total} healthy"}


def _scan_rows(limit=None):
    query = TestResult.query.order_by(TestResult.created_at.desc())
    rows = query.limit(limit).all() if limit else query.all()
    scans = []
    for row in rows:
        details = json.loads(row.details)
        latency = details.get("latency")
        if latency:
            grade = verdict(details["success_percentage"], latency["p95"])
        elif row.test_type == "health-check":
            grade = _health_verdict(details)
        else:
            grade = None
        scans.append({
            "row": row, "latency": latency, "name": TEST_NAMES.get(row.test_type, row.test_type),
            "requests": details.get("total_requests"), "users": details.get("concurrency"),
            "success": details.get("success_percentage"),
            "verdict": grade,
        })
    return scans


def _payload():
    """JSON body from the page's scripts, or form fields from a plain POST."""
    return request.get_json(silent=True) or request.form


def _requests_and_users(data, requests_key="num_requests"):
    total = bounded_int(data.get(requests_key), "Number of requests", 1, _cfg("MAX_REQUESTS"))
    users = bounded_int(data.get("concurrency", 1), "Concurrent users", 1, _cfg("MAX_CONCURRENCY"))
    return total, users


def _run(url, total, users):
    return run_load_test(url, total, users, timeout=_cfg("REQUEST_TIMEOUT"))


# ---------------------------------------------------------------- pages

@bp.route("/")
@bp.route("/base")
def index():
    return render_template("home.html", recent=_scan_rows(limit=5))


@bp.route("/load-test", methods=["GET", "POST"])
def load_test():
    if request.method == "GET":
        return render_template("load_test.html")
    data = _payload()
    url = check_target(data.get("url"), _cfg("ALLOWED_HOSTS"))
    total, users = _requests_and_users(data)
    report = _run(url, total, users)
    TestResult.record("load-test", url, report)
    db.session.commit()
    return jsonify(report)


@bp.route("/multi-load-test", methods=["GET", "POST"])
def multi_load_test():
    if request.method == "GET":
        return render_template("multiload_test.html")
    data = _payload()
    raw_urls = data.get("urls") or []
    if isinstance(raw_urls, str):
        raw_urls = raw_urls.splitlines()
    raw_urls = [u for u in raw_urls if str(u).strip()]
    if not raw_urls:
        raise ValidationError("Add at least one URL.")
    if len(raw_urls) > _cfg("MAX_URLS"):
        raise ValidationError(f"At most {_cfg('MAX_URLS')} URLs per test.")
    # Check every URL before sending any traffic.
    urls = [check_target(u, _cfg("ALLOWED_HOSTS")) for u in raw_urls]
    total, users = _requests_and_users(data)

    reports = []
    for url in urls:
        report = _run(url, total, users)
        TestResult.record("multi-load-test", url, report)
        reports.append(report)
    db.session.commit()
    return jsonify(reports)


@bp.route("/send_requests", methods=["GET", "POST"])
def send_requests():
    if request.method == "GET":
        return render_template("send_requests.html")
    data = _payload()
    url = check_target(data.get("url"), _cfg("ALLOWED_HOSTS"))
    users = bounded_int(data.get("num_users"), "Number of users", 1, _cfg("MAX_CONCURRENCY"))
    per_user = bounded_int(data.get("num_requests_per_user"), "Requests per user",
                           1, max(1, _cfg("MAX_REQUESTS") // users))
    report = _run(url, users * per_user, users)
    TestResult.record("send_requests", url, report)
    db.session.commit()
    return jsonify(report)


# ---------------------------------------------------------- health check

@bp.route("/backend1/health")
def backend1_health():
    return "", 200


@bp.route("/backend2/health")
def backend2_health():
    return "", 500


def check_server(url, timeout):
    try:
        status = requests.get(url, timeout=timeout).status_code
    except requests.RequestException:
        return "Unreachable"
    return "Healthy" if 200 <= status < 300 else f"Unhealthy (HTTP {status})"


def _health_servers():
    return _cfg("HEALTH_CHECK_URLS") or [
        request.url_root + "backend1/health", request.url_root + "backend2/health"]


@bp.route("/health_check")
def health_check():
    servers = _health_servers()
    # The page itself is HTML; its button asks for JSON to run the check.
    if request.accept_mimetypes.best_match(["text/html", "application/json"]) != "application/json":
        return render_template("health_check.html", servers=servers)
    results = {server: check_server(server, _cfg("REQUEST_TIMEOUT")) for server in servers}
    healthy = sum(status == "Healthy" for status in results.values())
    message = f"{healthy} of {len(results)} server(s) healthy. " + " | ".join(
        f"{server}: {status}" for server, status in results.items())
    TestResult.record("health-check", ",".join(servers), {**results, "summary_message": message})
    db.session.commit()
    return jsonify(results)


# ------------------------------------------------------- stored results

@bp.route("/previous_scans")
def previous_scans():
    return render_template("previous_scans.html", scans=_scan_rows())


@bp.route("/generate_report", methods=["GET", "POST"])
def generate_report():
    known_urls = [u for (u,) in db.session.query(TestResult.url).distinct()]
    if request.method == "GET":
        return render_template("generate.html", known_urls=known_urls)
    url = (request.form.get("url") or "").strip()
    results = TestResult.query.filter_by(url=url).order_by(TestResult.created_at).all()
    if not results:
        return render_template("generate.html", known_urls=known_urls,
                               error=f"No stored tests for '{url}'. Pick a URL from the list."), 404
    response = make_response(build_pdf(url, results))
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = "attachment; filename=report.pdf"
    return response


# ------------------------------------------------------------------- k6

@bp.route("/k6-load-test", methods=["GET", "POST"])
def k6_load_test():
    if request.method == "GET":
        return render_template("load_test_form.html")
    try:
        token = (request.form.get("api_key") or "").strip()
        if not token:
            raise ValidationError("Enter your k6 Cloud API token.")
        url = check_target(request.form.get("url"), _cfg("ALLOWED_HOSTS"))
        stages = k6.parse_stages(request.form, _cfg("K6_MAX_STAGES"), _cfg("K6_MAX_VUS"))
    except ValidationError as exc:
        return render_template("load_test_form.html", error=str(exc)), 400

    analysis_url, error = k6.run_cloud_test(url, stages, token, binary=_cfg("K6_BINARY"))
    return render_template("load_test_output.html", analysis_url=analysis_url, error=error)
