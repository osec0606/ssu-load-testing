import json
from unittest import mock

import pytest

from app import create_app
from app.models import TestResult


@pytest.mark.parametrize("path", ["/", "/base", "/load-test", "/multi-load-test", "/send_requests",
                                  "/health_check", "/previous_scans", "/generate_report",
                                  "/k6-load-test"])
def test_pages_render(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert b"SSU Load Testing" in response.data


def test_home_lists_recent_tests(client, server):
    assert b"No tests yet" in client.get("/").data
    client.post("/load-test", json={"url": f"{server}/ok", "num_requests": 3})
    page = client.get("/").data.decode()
    assert f"{server}/ok" in page and "Fast" in page


def test_forms_show_allowed_hosts_and_limits(client):
    page = client.get("/load-test").data.decode()
    assert "<code>127.0.0.1</code>" in page and 'max="100"' in page


def test_load_test_runs_and_is_stored(client, app, server):
    response = client.post("/load-test", json={
        "url": f"{server}/ok", "num_requests": 10, "concurrency": 3})
    assert response.status_code == 200
    report = response.get_json()
    assert report["total_requests"] == 10 and report["concurrency"] == 3
    assert set(report["latency"]) >= {"p50", "p95", "p99"}
    with app.app_context():
        row = TestResult.query.one()
        assert row.test_type == "load-test" and row.url == f"{server}/ok"
        assert "summary_message" not in json.loads(row.details)


@pytest.mark.parametrize("body,message", [
    ({"url": "https://example.com", "num_requests": 5}, "ALLOWED_HOSTS"),
    ({"url": "{server}/ok", "num_requests": 101}, "between 1 and 100"),
    ({"url": "{server}/ok", "num_requests": 5, "concurrency": 11}, "between 1 and 10"),
    ({"url": "ftp://127.0.0.1/", "num_requests": 5}, "http"),
])
def test_load_test_rejects_bad_input(client, app, server, body, message):
    body = {k: v.format(server=server) if isinstance(v, str) else v for k, v in body.items()}
    response = client.post("/load-test", json=body)
    assert response.status_code == 400
    assert message in response.get_json()["error"]
    with app.app_context():
        assert TestResult.query.count() == 0


def test_multi_load_test(client, server):
    response = client.post("/multi-load-test", json={
        "urls": [f"{server}/ok", f"{server}/error"], "num_requests": 4, "concurrency": 2})
    reports = response.get_json()
    assert [r["success_percentage"] for r in reports] == [100, 0]


def test_multi_load_test_checks_every_url_before_sending(client, server):
    with mock.patch("app.routes.run_load_test") as run:
        response = client.post("/multi-load-test", json={
            "urls": [f"{server}/ok", "https://not-allowed.example"], "num_requests": 4})
    assert response.status_code == 400
    run.assert_not_called()


def test_multi_load_test_needs_urls(client):
    response = client.post("/multi-load-test", json={"urls": [], "num_requests": 4})
    assert response.status_code == 400


def test_send_requests_users_in_parallel(client, server):
    response = client.post("/send_requests", json={
        "url": f"{server}/ok", "num_users": 4, "num_requests_per_user": 3})
    report = response.get_json()
    assert report["total_requests"] == 12 and report["concurrency"] == 4
    per_user = {}
    for r in report["requests"]:
        per_user[r["user"]] = per_user.get(r["user"], 0) + 1
    assert per_user == {0: 3, 1: 3, 2: 3, 3: 3}


def test_send_requests_total_is_capped(client, server):
    # 10 users x 11 requests = 110 > MAX_REQUESTS (100)
    response = client.post("/send_requests", json={
        "url": f"{server}/ok", "num_users": 10, "num_requests_per_user": 11})
    assert response.status_code == 400


def test_health_check_reports_failing_servers(client, app, server):
    app.config["HEALTH_CHECK_URLS"] = [f"{server}/ok", f"{server}/error", "http://127.0.0.1:9/"]
    response = client.get("/health_check", headers={"Accept": "application/json"})
    assert response.get_json() == {
        f"{server}/ok": "Healthy",
        f"{server}/error": "Unhealthy (HTTP 500)",
        "http://127.0.0.1:9/": "Unreachable",
    }
    with app.app_context():
        assert TestResult.query.one().message.startswith("1 of 3 server(s) healthy")
    assert "1/3 healthy" in client.get("/previous_scans").data.decode()


def test_previous_scans_lists_results(client, server):
    client.post("/load-test", json={"url": f"{server}/ok", "num_requests": 3})
    page = client.get("/previous_scans").data.decode()
    assert f"{server}/ok" in page and "Quick Test" in page and " ms" in page


def test_report_pdf(client, server):
    client.post("/load-test", json={"url": f"{server}/slow", "num_requests": 4, "concurrency": 2})
    client.post("/send_requests", json={
        "url": f"{server}/slow", "num_users": 2, "num_requests_per_user": 2})
    response = client.post("/generate_report", data={"url": f"{server}/slow"})
    assert response.status_code == 200
    assert response.headers["Content-Type"] == "application/pdf"
    assert response.data.startswith(b"%PDF")


def test_report_for_unknown_url(client):
    response = client.post("/generate_report", data={"url": "https://never-tested.example"})
    assert response.status_code == 404
    assert b"No stored tests" in response.data


def test_k6_form_validation_errors_are_shown(client):
    response = client.post("/k6-load-test", data={
        "api_key": "t", "url": "https://not-allowed.example", "stages_count": "1",
        "duration1": "10s", "target1": "1"})
    assert response.status_code == 400
    assert b"ALLOWED_HOSTS" in response.data


def test_k6_success_links_results(client, server):
    with mock.patch("app.routes.k6.run_cloud_test",
                    return_value=("https://app.k6.io/runs/1", None)) as run:
        response = client.post("/k6-load-test", data={
            "api_key": "tok", "url": f"{server}/ok", "stages_count": "1",
            "duration1": "10s", "target1": "5"})
    assert b"https://app.k6.io/runs/1" in response.data
    run.assert_called_once()


def test_csrf_blocks_posts_without_token(tmp_path, server):
    app = create_app({"TESTING": True, "ALLOWED_HOSTS": ["127.0.0.1"],
                      "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'csrf.db'}"})
    response = app.test_client().post("/load-test", json={
        "url": f"{server}/ok", "num_requests": 1})
    assert response.status_code == 400
    assert b"CSRF" in response.data
