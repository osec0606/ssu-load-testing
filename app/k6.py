"""Runs a staged load test on k6 Cloud.

The user's token goes to k6 in an environment variable and the command is
an argument list, never a shell string, so nothing typed into the form can
run as a command. The target URL is written into the script as a JSON
string, so it cannot break out of the script either.
"""
import json
import os
import re
import subprocess
import tempfile

from .security import ValidationError, bounded_int

DURATION = re.compile(r"^\d{1,5}(ms|s|m|h)$")
CLOUD_URL = re.compile(r"https://\S+")


def parse_stages(form, max_stages, max_vus):
    count = bounded_int(form.get("stages_count"), "Number of stages", 1, max_stages)
    stages = []
    for i in range(1, count + 1):
        duration = (form.get(f"duration{i}") or "").strip()
        if not DURATION.match(duration):
            raise ValidationError(
                f"Duration for stage {i} must look like 30s, 2m or 1h (got '{duration}').")
        target = bounded_int(form.get(f"target{i}"), f"Target VUs for stage {i}", 0, max_vus)
        stages.append({"duration": duration, "target": target})
    return stages


def build_script(url, stages):
    options = {"stages": stages, "thresholds": {"http_req_duration": ["p(95)<500"]}}
    return (
        "import http from 'k6/http';\n"
        "import { sleep } from 'k6';\n\n"
        f"export const options = {json.dumps(options)};\n\n"
        "export default function () {\n"
        f"  http.get({json.dumps(url)});\n"
        "  sleep(1);\n"
        "}\n"
    )


def run_cloud_test(url, stages, token, binary="k6", timeout=300):
    """Start the test on k6 Cloud. Returns (analysis_url or None, error or None)."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "script.js")
        with open(path, "w") as fh:
            fh.write(build_script(url, stages))
        env = {**os.environ, "K6_CLOUD_TOKEN": token}
        try:
            # --exit-on-running: return once the cloud run has started instead
            # of holding the web request open for the whole test.
            proc = subprocess.run([binary, "cloud", "--exit-on-running", path],
                                  capture_output=True, text=True, env=env, timeout=timeout)
        except FileNotFoundError:
            return None, "k6 is not installed on the server."
        except subprocess.TimeoutExpired:
            return None, "k6 did not start the cloud test in time."

    output = proc.stdout + proc.stderr
    if proc.returncode != 0:
        return None, _scrub(output, token).strip() or "k6 Cloud refused the test."
    match = CLOUD_URL.search(output)
    return (match.group(0) if match else None), None


def _scrub(text, token):
    return text.replace(token, "***") if token else text
