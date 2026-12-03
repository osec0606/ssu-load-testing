import time

import pytest

from app.loadtest import RequestResult, build_report, percentile, run_load_test, verdict


def test_percentile_nearest_rank():
    values = list(range(1, 101))  # 1..100
    assert percentile(values, 50) == 50
    assert percentile(values, 95) == 95
    assert percentile(values, 99) == 99
    assert percentile(values, 100) == 100
    assert percentile([7], 99) == 7
    assert percentile([], 95) == 0.0
    assert percentile([3, 1, 2], 50) == 2  # unsorted input


def test_requests_really_run_in_parallel(server):
    # 10 requests that each take 0.2 s: one after another that is >= 2 s,
    # with 10 parallel users it should be about 0.2 s.
    start = time.perf_counter()
    report = run_load_test(f"{server}/slow", total_requests=10, concurrency=10)
    elapsed = time.perf_counter() - start
    assert report["success_count"] == 10
    assert elapsed < 1.0
    assert report["throughput_rps"] > 10


def test_one_user_runs_sequentially(server):
    start = time.perf_counter()
    run_load_test(f"{server}/slow", total_requests=4, concurrency=1)
    assert time.perf_counter() - start >= 0.8


def test_report_contents(server):
    report = run_load_test(f"{server}/ok", total_requests=20, concurrency=4)
    assert report["total_requests"] == 20
    assert report["concurrency"] == 4
    assert report["success_percentage"] == 100
    assert report["status_counts"] == {"200": 20}
    lat = report["latency"]
    assert lat["min"] <= lat["p50"] <= lat["p90"] <= lat["p95"] <= lat["p99"] <= lat["max"]
    assert [r["number"] for r in report["requests"]] == list(range(1, 21))
    assert {r["user"] for r in report["requests"]} == {0, 1, 2, 3}
    assert "p95" in report["summary_message"]


def test_server_errors_count_as_failures(server):
    report = run_load_test(f"{server}/error", total_requests=5, concurrency=2)
    assert report["success_count"] == 0
    assert report["status_counts"] == {"500": 5}


def test_redirects_are_not_followed(server):
    # Following a redirect could send traffic to a host outside the allowlist.
    report = run_load_test(f"{server}/redirect", total_requests=3, concurrency=1)
    assert report["status_counts"] == {"302": 3}
    assert report["success_percentage"] == 100


def test_unreachable_target_does_not_crash():
    # Port 9 (discard) is closed on test machines: every request fails fast.
    report = run_load_test("http://127.0.0.1:9/", total_requests=3, concurrency=3, timeout=1)
    assert report["success_count"] == 0
    assert report["status_counts"] == {"ConnectionError": 3}
    assert report["latency"]["p95"] == 0.0


def test_concurrency_never_exceeds_requests(server):
    report = run_load_test(f"{server}/ok", total_requests=2, concurrency=50)
    assert report["concurrency"] == 2


@pytest.mark.parametrize("p50,p99,warns", [(0.1, 0.5, True), (0.1, 0.2, False)])
def test_summary_flags_long_tail(p50, p99, warns):
    results = [RequestResult(i + 1, 0, 200, p50) for i in range(98)]
    results += [RequestResult(99, 0, 200, p99), RequestResult(100, 0, 200, p99)]
    report = build_report("http://x", results, 1, 1.0)
    assert ("much slower than the typical one" in report["summary_message"]) == warns


@pytest.mark.parametrize("success,p95,level,label", [
    (100, 0.2, "good", "Fast"), (100, 0.8, "good", "Good"), (100, 2.0, "warn", "Slow"),
    (100, 5.0, "bad", "Very slow"), (90, 0.1, "bad", "Failing")])
def test_verdict(success, p95, level, label):
    v = verdict(success, p95)
    assert (v["level"], v["label"]) == (level, label)
