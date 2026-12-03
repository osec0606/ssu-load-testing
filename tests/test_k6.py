import json
import subprocess
from unittest import mock

import pytest

from app import k6
from app.security import ValidationError


def stage_form(**extra):
    form = {"stages_count": "2", "duration1": "30s", "target1": "10",
            "duration2": "1m", "target2": "0"}
    form.update(extra)
    return form


def test_parse_stages():
    assert k6.parse_stages(stage_form(), 10, 100) == [
        {"duration": "30s", "target": 10}, {"duration": "1m", "target": 0}]


@pytest.mark.parametrize("field,value", [
    ("duration1", "30 seconds"), ("duration1", "1s; rm -rf /"), ("target1", "1000"),
    ("target1", "-1"), ("stages_count", "11"), ("stages_count", "0")])
def test_parse_stages_rejects(field, value):
    with pytest.raises(ValidationError):
        k6.parse_stages(stage_form(**{field: value}), 10, 100)


def test_url_cannot_break_out_of_the_script():
    url = "https://example.com/');import('evil"
    script = k6.build_script(url, [{"duration": "1s", "target": 1}])
    assert f"http.get({json.dumps(url)});" in script
    assert "http.get('" not in script


def fake_run(returncode=0, stdout="", stderr=""):
    return mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
        [], returncode, stdout=stdout, stderr=stderr))


def test_token_goes_in_env_not_command_line():
    token = "tok'; touch /tmp/pwned; '"
    with fake_run(stdout="output: https://app.k6.io/runs/123\n") as run:
        url, error = k6.run_cloud_test("https://example.com", [], token)
    args, kwargs = run.call_args
    command = args[0]
    assert isinstance(command, list) and command[:3] == ["k6", "cloud", "--exit-on-running"]
    assert token not in " ".join(command)
    assert kwargs["env"]["K6_CLOUD_TOKEN"] == token
    assert "shell" not in kwargs
    assert (url, error) == ("https://app.k6.io/runs/123", None)


def test_failure_is_reported_without_leaking_the_token():
    with fake_run(returncode=1, stderr="invalid token secret-123"):
        url, error = k6.run_cloud_test("https://example.com", [], "secret-123")
    assert url is None
    assert "secret-123" not in error and "invalid token" in error


def test_missing_k6_binary():
    url, error = k6.run_cloud_test("https://example.com", [], "t", binary="/nonexistent/k6")
    assert url is None and "not installed" in error
