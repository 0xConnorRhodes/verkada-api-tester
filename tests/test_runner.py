from pathlib import Path

import httpx
import respx

from verkada_api_tester.client import VerkadaClient
from verkada_api_tester.runner import SuiteRunner
from verkada_api_tester.spec import OpenApiSpec
from verkada_api_tester.suite import Expectation, Suite, SuiteTest


def _runner(spec: OpenApiSpec, transport: httpx.MockTransport) -> SuiteRunner:
    client = VerkadaClient(
        "test-key",
        base_url="https://api.verkada.com",
        transport=transport,
    )
    return SuiteRunner(client, spec, include_destructive=False)


def test_runner_logs_in_and_validates_token_schema():
    spec = OpenApiSpec.load()
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        assert request.headers.get("x-api-key") == "test-key"
        return httpx.Response(200, json={"token": "tok-1"})

    runner = _runner(spec, httpx.MockTransport(handler))
    suite = Suite(
        name="core",
        description="",
        path=Path("core.yaml"),
        tests=(
            SuiteTest(
                id="token",
                operation_id="postLoginApiKeyViewV2",
                expect=Expectation(status=200, schema="ApiLoginToken", nonempty=("$.token",)),
                capture={"token": "$.token"},
            ),
        ),
    )
    report = runner.run([suite])
    assert report.ok
    assert report.results[0].status == "passed"
    assert runner.variables["token"] == "tok-1"
    assert calls == [("POST", "https://api.verkada.com/token")]


def test_runner_skips_destructive_tests_by_default():
    spec = OpenApiSpec.load()

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"unexpected request {request.url}")

    runner = _runner(spec, httpx.MockTransport(handler))
    suite = Suite(
        name="access",
        description="",
        path=Path("access.yaml"),
        tests=(
            SuiteTest(
                id="unlock",
                operation_id="postAccessAdminAPIUnlockViewV1",
                json={"door_id": "x"},
                destructive=True,
            ),
        ),
    )
    report = runner.run([suite])
    assert report.results[0].status == "skipped"
    assert "destructive" in report.results[0].message


def test_runner_skips_unauthorized_endpoints(respx_mock: respx.MockRouter):
    spec = OpenApiSpec.load()
    respx_mock.post("https://api.verkada.com/token").mock(
        return_value=httpx.Response(200, json={"token": "tok"})
    )
    respx_mock.get("https://api.verkada.com/access/v1/door/access_level").mock(
        return_value=httpx.Response(401, json={"message": "Failed to authenticate request"})
    )
    client = VerkadaClient("test-key", base_url="https://api.verkada.com")
    runner = SuiteRunner(client, spec)
    suite = Suite(
        name="access",
        description="",
        path=Path("access.yaml"),
        tests=(
            SuiteTest(
                id="levels",
                operation_id="getAccessLevelView",
                expect=Expectation(status=200, schema="AccessLevelListResponseV1"),
            ),
        ),
    )
    report = runner.run([suite])
    assert report.results[0].status == "skipped"
    assert "not authorized" in report.results[0].message

    spec = OpenApiSpec.load()
    respx_mock.post("https://api.verkada.com/token").mock(
        return_value=httpx.Response(200, json={"token": "tok"})
    )
    respx_mock.get("https://api.verkada.com/core/v1/user").mock(
        return_value=httpx.Response(404, json={"message": "missing"})
    )
    client = VerkadaClient("test-key", base_url="https://api.verkada.com")
    runner = SuiteRunner(client, spec, not_found_retry_delays=(0, 0))
    runner.variables["user_id"] = "u1"
    suite = Suite(
        name="core",
        description="",
        path=Path("core.yaml"),
        tests=(
            SuiteTest(
                id="get-user",
                operation_id="getUserViewV1",
                query={"user_id": "${user_id}"},
                expect=Expectation(status=200, schema="GetUserResponse"),
            ),
        ),
    )
    report = runner.run([suite])
    assert report.failed == 1
    assert report.results[0].http_status == 404


def test_runner_accepts_any_expected_status():
    # Create access level documents 200 and 201 and returns 201 live;
    # delete profile photo documents 200 and 204 and returns 204 live.
    spec = OpenApiSpec.load()
    responses = iter(
        [
            httpx.Response(200, json={"token": "tok"}),
            httpx.Response(
                201,
                json={
                    "access_level_id": "lvl-1",
                    "name": "vatest-level",
                    "access_groups": [],
                    "sites": ["site-1"],
                    "doors": ["door-1"],
                    "access_schedule_events": [],
                    "last_updated_at": 1797884781,
                },
            ),
        ]
    )
    runner = _runner(spec, httpx.MockTransport(lambda request: next(responses)))
    suite = Suite(
        name="access",
        description="",
        path=Path("access.yaml"),
        tests=(
            SuiteTest(
                id="create-access-level",
                operation_id="postAccessLevelView",
                json={"name": "vatest-level"},
                expect=Expectation(status=(200, 201), schema="AccessLevelResponseV1"),
                capture={"access_level_id": "$.access_level_id"},
            ),
        ),
    )
    report = runner.run([suite])
    assert report.ok
    assert runner.variables["access_level_id"] == "lvl-1"


def test_runner_retries_get_404_until_new_user_appears():
    spec = OpenApiSpec.load()
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/token":
            return httpx.Response(200, json={"token": "tok"})
        if calls.count("/access/v1/access_users/user") < 3:
            return httpx.Response(404, json={"message": "No access user found."})
        return httpx.Response(200, json={"user_id": "u1"})

    client = VerkadaClient(
        "test-key",
        base_url="https://api.verkada.com",
        transport=httpx.MockTransport(handler),
    )
    runner = SuiteRunner(client, spec, not_found_retry_delays=(0, 0, 0))
    runner.variables["user_id"] = "u1"
    suite = Suite(
        name="access",
        description="",
        path=Path("access.yaml"),
        tests=(
            SuiteTest(
                id="get-access-user",
                operation_id="getAccessUserViewV1",
                query={"user_id": "${user_id}"},
                expect=Expectation(status=200),
            ),
        ),
    )
    report = runner.run([suite])
    assert report.ok
    assert calls.count("/access/v1/access_users/user") == 3
