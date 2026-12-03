"""The load-test engine.

`concurrency` virtual users run at the same time; each sends its share of
the requests one after another, the way a real visitor clicks through a
site. Every test type in the app (single, multi-URL, multi-user) runs
through `run_load_test`, so they all measure the same way.
"""
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass

import requests

PERCENTILES = (50, 90, 95, 99)


@dataclass
class RequestResult:
    number: int            # 1-based, in the order requests were planned
    user: int              # 0-based virtual user that sent it
    status: int | None     # None when no HTTP response came back
    seconds: float
    error: str | None = None

    @property
    def ok(self):
        # Redirects are not followed (they could lead off the allowlist),
        # so a 3xx is a valid answer from the server under test.
        return self.status is not None and 200 <= self.status < 400


def percentile(values, pct):
    """Nearest-rank percentile of an unsorted list; 0.0 for an empty list."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return ordered[rank - 1]


def _send(session, url, number, user, timeout):
    start = time.perf_counter()
    try:
        response = session.get(url, timeout=timeout, allow_redirects=False)
        response.close()
        return RequestResult(number, user, response.status_code, time.perf_counter() - start)
    except requests.RequestException as exc:
        return RequestResult(number, user, None, time.perf_counter() - start,
                             error=type(exc).__name__)


def run_load_test(url, total_requests, concurrency, timeout=5.0):
    """Send `total_requests` GETs to `url` from `concurrency` parallel users."""
    concurrency = max(1, min(concurrency, total_requests))
    # Spread requests as evenly as possible: user i gets every i-th request.
    plan = [list(range(user, total_requests, concurrency)) for user in range(concurrency)]

    local = threading.local()

    def user_session():
        if not hasattr(local, "session"):
            local.session = requests.Session()
        return local.session

    def virtual_user(user):
        session = user_session()
        return [_send(session, url, index + 1, user, timeout) for index in plan[user]]

    wall_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        batches = list(pool.map(virtual_user, range(concurrency)))
    wall_seconds = time.perf_counter() - wall_start

    results = sorted((r for batch in batches for r in batch), key=lambda r: r.number)
    return build_report(url, results, concurrency, wall_seconds)


def build_report(url, results, concurrency, wall_seconds):
    answered = [r.seconds for r in results if r.status is not None]
    successes = sum(r.ok for r in results)
    status_counts = {}
    for r in results:
        key = str(r.status) if r.status is not None else (r.error or "Error")
        status_counts[key] = status_counts.get(key, 0) + 1

    mean = sum(answered) / len(answered) if answered else 0.0
    latency = {
        "min": min(answered, default=0.0),
        "mean": mean,
        **{f"p{p}": percentile(answered, p) for p in PERCENTILES},
        "max": max(answered, default=0.0),
    }
    slow = [r for r in results if r.status is not None and r.seconds > mean]

    report = {
        "url": url,
        "total_requests": len(results),
        "concurrency": concurrency,
        "duration_seconds": wall_seconds,
        "throughput_rps": len(results) / wall_seconds if wall_seconds > 0 else 0.0,
        "success_count": successes,
        "success_percentage": 100 * successes / len(results) if results else 0.0,
        "status_counts": status_counts,
        "latency": latency,
        "slow_requests": [asdict(r) for r in slow],
        "requests": [asdict(r) for r in results],
    }
    report["verdict"] = verdict(report["success_percentage"], latency["p95"])
    report["summary_message"] = summarize(report)
    return report


def verdict(success_percentage, p95):
    """One-word grade plus a sentence a non-expert can act on."""
    if success_percentage < 95:
        return {"level": "bad", "label": "Failing",
                "headline": f"{100 - success_percentage:.0f}% of requests failed. "
                            "The site is struggling or returning errors under this load."}
    if p95 <= 0.5:
        level, label, tail = "good", "Fast", "Visitors would not notice any delay."
    elif p95 <= 1:
        level, label, tail = "good", "Good", "Fast enough that visitors are unlikely to notice."
    elif p95 <= 3:
        level, label, tail = "warn", "Slow", "Visitors will notice the wait; worth improving."
    else:
        level, label, tail = "bad", "Very slow", "Many visitors give up after waiting this long."
    return {"level": level, "label": label,
            "headline": f"95% of requests were answered within {_human(p95)}. {tail}"}


def _human(seconds):
    return f"{seconds * 1000:.0f} ms" if seconds < 1 else f"{seconds:.1f} s"


def _verdict(seconds):
    if seconds <= 0.1:
        return "feels instant to users — the ideal"
    if seconds <= 1:
        return "is acceptable; users will not notice a delay"
    if seconds <= 10:
        return "is slow enough that users notice the delay; this needs improving"
    return "is far too slow; most users will give up"


def summarize(report):
    lat = report["latency"]
    failures = report["total_requests"] - report["success_count"]
    lines = [
        f"Load test for {report['url']}: {report['total_requests']} requests from "
        f"{report['concurrency']} parallel user(s) in {report['duration_seconds']:.2f} s.",
        f"- Typical response (median, p50): {lat['p50']:.3f} s, which {_verdict(lat['p50'])}.",
        f"- 95% of responses arrived within {lat['p95']:.3f} s (p95), which "
        f"{_verdict(lat['p95'])}. The slowest 1% took up to {lat['p99']:.3f} s (p99).",
        f"- Success rate: {report['success_percentage']:.0f}% "
        f"({failures} failed or error response(s)).",
        f"- Throughput: {report['throughput_rps']:.2f} requests per second. "
        "Compare it across runs to see the effect of more users or a change on the server.",
    ]
    if lat["p99"] > 3 * lat["p50"] > 0:
        lines.append("- The slowest requests are much slower than the typical one; "
                     "repeat the test, and if it keeps happening, look for a bottleneck.")
    return "\n".join(lines)
