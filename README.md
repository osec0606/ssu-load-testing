# SSU Load Testing

A web app for load testing websites, written for people who are not
performance engineers. Point it at a URL, choose how many requests and how
many simultaneous users, and it reports how fast the site answered, how
consistently, and how often it failed — in numbers and in plain English.

Every result opens with a verdict (Fast, Good, Slow, Very slow or Failing),
then the numbers behind it and a chart of how long requests took.

Built with Flask. Results are stored in SQLite and can be exported as a PDF
report. A k6 Cloud integration runs larger, staged tests from k6's servers.

![Load test results](docs/screenshots/load-test.png)

## Features

| Page | What it does |
| --- | --- |
| **Quick Test** | Sends *N* requests to one URL from *C* parallel virtual users, with Light / Normal / Heavy presets. |
| **Compare Pages** | Runs the same test against several pages and ranks them in one comparison table. |
| **Simulate Visitors** | Simulates *U* users who each send *R* requests in a row, with a per-user breakdown. |
| **Server Health** | Polls a list of backend servers and reports Healthy, Unhealthy (with the HTTP status) or Unreachable. |
| **History** | Every stored test with its key numbers, searchable and sortable. |
| **Reports** | A PDF of every test run against a URL ([sample](docs/report-sample.pdf)). |
| **k6 Cloud Test** | Builds a staged k6 script (ramp up, hold, ramp down) and starts it on k6 Cloud. |

| Comparing endpoints | History |
| --- | --- |
| ![Multi load test](docs/screenshots/multi-load-test.png) | ![Previous scans](docs/screenshots/previous-scans.png) |

## How it measures

- **Real concurrency.** `C` virtual users run in parallel threads. Each user
  sends its share of the requests one after another over a kept-alive
  connection, like a visitor clicking through a site. One engine
  (`app/loadtest.py`) runs every test type, so their numbers are comparable.
- **Percentiles, not just the average.** Each test reports min, mean, p50,
  p90, p95, p99 and max response time (nearest-rank). The average hides the
  slow tail that users actually complain about; p95/p99 show it.
- **Throughput** is completed requests divided by the wall-clock time of the
  whole test.
- **Success** is any 2xx or 3xx response. Redirects are *not* followed,
  because a redirect could lead to a host outside the allowlist.
- Timeouts and connection errors are counted as failures, by type, instead
  of stopping the test.

## Quick start

Requires Python 3.12.

```bash
python3.12 -m venv venv
./venv/bin/pip install -r requirements-dev.txt
ALLOWED_HOSTS=localhost,127.0.0.1 PORT=5050 ./venv/bin/python run.py
```

Open <http://localhost:5050>. (On macOS, port 5000 is taken by AirPlay
Receiver, hence `PORT=5050`.)

### With Docker

```bash
docker build -t ssu-load-testing .
docker run -p 5050:5000 -e ALLOWED_HOSTS=example.com ssu-load-testing
```

The image runs gunicorn as a non-root user.

## Configuration

All settings are environment variables.

| Variable | Default | Meaning |
| --- | --- | --- |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Hosts the tool may send traffic to. `*.example.com` allows a domain and its subdomains; `*` allows anything. |
| `MAX_REQUESTS` | `1000` | Most requests in one test. |
| `MAX_CONCURRENCY` | `50` | Most parallel virtual users. |
| `MAX_URLS` | `10` | Most URLs in one multi load test. |
| `REQUEST_TIMEOUT` | `5` | Seconds before a request counts as failed. |
| `K6_MAX_STAGES` / `K6_MAX_VUS` | `10` / `100` | Limits on k6 Cloud tests. |
| `HEALTH_CHECK_URLS` | the two demo endpoints | Comma-separated URLs for the Health Check page. |
| `SECRET_KEY` | generated once, kept in `instance/secret_key` | Signs CSRF tokens. |
| `DATABASE_URL` | `sqlite:///instance/test_results.db` | Any SQLAlchemy URL. |

## Safety

A load tester is a traffic generator, so it is locked down by default:

- **Allowlist.** Only hosts in `ALLOWED_HOSTS` can be tested. Every URL of a
  multi test is checked before any request is sent.
- **Caps** on requests, users, URLs and k6 stages, enforced on the server.
- **No shell.** The k6 Cloud token is passed to k6 in an environment
  variable and the command is an argument list, so nothing typed into the
  form can run as a command. The target URL is embedded in the k6 script as
  a JSON string. The token is masked in any error shown back.
- **CSRF protection** on every form and API call.
- The debugger is off unless `FLASK_DEBUG=1`.

There is no login. Run it locally or behind your own authentication; do not
expose it to the internet as it is. Only test sites you own or have
permission to load test.

## Tests

```bash
./venv/bin/pytest
```

81 tests run against a real local HTTP server: they prove requests run in
parallel (10 × 200 ms requests finish in well under a second), check the
percentile maths, error handling, redirect handling, the allowlist and caps,
that k6 never receives the token on its command line, every page and API
route, CSRF rejection and the PDF export.

GitHub Actions runs the tests, then builds the Docker image and checks that
it serves the app.

## Project layout

```
app/
  __init__.py   create_app(): config, database, CSRF, routes
  config.py     settings from environment variables
  loadtest.py   the load-test engine and plain-English summary
  security.py   URL allowlist and input limits
  k6.py         k6 script builder and k6 Cloud runner
  reports.py    PDF report
  routes.py     pages and JSON endpoints
  models.py     stored test results
static/js/      one script per page, plus common.js
templates/      Jinja templates
tests/          pytest suite
run.py          local development server
```

---

Originally built as a University of Greenwich project (2024);
reworked in 2026 for real concurrency, percentile metrics, safety and tests.
