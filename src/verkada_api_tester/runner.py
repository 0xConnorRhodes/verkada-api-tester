"""Execute declarative suites against a live or mocked Verkada API."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from verkada_api_tester.client import ApiResponse, VerkadaClient, VerkadaApiError
from verkada_api_tester.extract import ExtractError, extract
from verkada_api_tester.interpolate import UnresolvedVariable, interpolate, missing_variables
from verkada_api_tester.schema import SchemaError, validate_schema
from verkada_api_tester.spec import OpenApiSpec, Operation
from verkada_api_tester.suite import Expectation, Suite, SuiteTest

PACKAGE_ROOT = Path(__file__).resolve().parents[2]


@dataclass
class TestResult:
    suite: str
    test_id: str
    operation_id: str
    method: str
    path: str
    status: str = "pending"
    http_status: int | None = None
    elapsed_ms: float | None = None
    message: str = ""
    captured: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.status == "passed"

    @property
    def failed(self) -> bool:
        return self.status == "failed"


@dataclass
class RunReport:
    target: str
    results: list[TestResult] = field(default_factory=list)
    variables: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> int:
        return sum(1 for result in self.results if result.status == "passed")

    @property
    def failed(self) -> int:
        return sum(1 for result in self.results if result.status == "failed")

    @property
    def skipped(self) -> int:
        return sum(1 for result in self.results if result.status == "skipped")

    @property
    def ok(self) -> bool:
        return self.failed == 0


class SuiteRunner:
    def __init__(
        self,
        client: VerkadaClient,
        spec: OpenApiSpec,
        *,
        include_destructive: bool = False,
        include_cleanup: bool = True,
        fixtures_dir: Path | None = None,
        not_found_retry_delays: tuple[float, ...] = (1.0, 2.0, 3.0, 5.0, 8.0),
    ) -> None:
        self.client = client
        self.spec = spec
        self.include_destructive = include_destructive
        self.include_cleanup = include_cleanup
        self.not_found_retry_delays = not_found_retry_delays
        self.fixtures_dir = fixtures_dir or (PACKAGE_ROOT / "fixtures")
        self.variables = builtin_variables()

    def run(self, suites: list[Suite]) -> RunReport:
        report = RunReport(target=self.client.base_url, variables=self.variables)
        for suite in suites:
            for test in suite.tests:
                result = self._run_test(suite, test)
                report.results.append(result)
        report.variables = dict(self.variables)
        return report

    def _run_test(self, suite: Suite, test: SuiteTest) -> TestResult:
        operation = self.spec.get_operation(test.operation_id)
        path_template = operation.path
        result = TestResult(
            suite=suite.name,
            test_id=test.id,
            operation_id=test.operation_id,
            method=operation.method,
            path=path_template,
        )

        skip_reason = self._skip_reason(test)
        if skip_reason:
            result.status = "skipped"
            result.message = skip_reason
            return result

        try:
            path, params, json_body, files = self._prepare_request(operation, test)
        except UnresolvedVariable as exc:
            result.status = "skipped"
            result.message = f"unresolved variable {exc}"
            return result
        except Exception as exc:
            result.status = "failed"
            result.message = f"failed to build request: {exc}"
            return result

        result.path = path
        try:
            authenticate = not operation.uses_api_key_auth
            response = self.client.request(
                operation.method,
                path,
                params=params,
                json=json_body,
                files=files,
                authenticate=authenticate,
            )
            # A just-created user can 404 on the access-user read endpoints
            # for a few seconds. Retry GETs that expect success so that
            # provisioning lag does not read as an endpoint failure.
            for delay in self.not_found_retry_delays:
                if not (
                    operation.method == "GET"
                    and response.status_code == 404
                    and 404 not in test.expect.statuses
                    and all(200 <= code < 300 for code in test.expect.statuses)
                ):
                    break
                time.sleep(delay)
                response = self.client.request(
                    operation.method,
                    path,
                    params=params,
                    json=json_body,
                    files=files,
                    authenticate=authenticate,
                )
        except VerkadaApiError as exc:
            result.status = "failed"
            result.http_status = exc.status_code
            result.message = str(exc)
            return result

        result.http_status = response.status_code
        result.elapsed_ms = response.elapsed_ms
        if (
            response.status_code in {401, 403}
            and all(200 <= code < 300 for code in test.expect.statuses)
            and not operation.uses_api_key_auth
        ):
            result.status = "skipped"
            result.message = (
                f"API key is not authorized for this endpoint (HTTP {response.status_code})"
            )
            return result
        try:
            self._assert_response(test, operation, response)
            captured = self._capture(test, response)
            self.variables.update(captured)
            result.captured = captured
            result.status = "passed"
        except (AssertionError, SchemaError, ExtractError, UnresolvedVariable) as exc:
            if test.optional:
                result.status = "skipped"
                result.message = f"optional test failed: {exc}"
            else:
                result.status = "failed"
                result.message = str(exc)
        return result

    def _skip_reason(self, test: SuiteTest) -> str | None:
        if test.destructive and not self.include_destructive:
            return "destructive test skipped (pass --include-destructive to run)"
        if test.cleanup and not self.include_cleanup:
            return "cleanup skipped"
        for name in test.skip_if_missing:
            if name not in self.variables or self.variables[name] in (None, ""):
                return f"missing required variable {name}"
        for name in test.skip_if_empty:
            value = self.variables.get(name)
            if value in (None, "", [], {}):
                return f"empty required variable {name}"
        return None

    def _prepare_request(
        self,
        operation: Operation,
        test: SuiteTest,
    ) -> tuple[str, dict[str, Any] | None, Any, dict[str, Any] | None]:
        path_params = interpolate(test.path_params, self.variables)
        query = interpolate(test.query, self.variables)
        json_body = interpolate(test.json, self.variables) if test.json is not None else None
        path = operation.path
        for name, value in path_params.items():
            path = path.replace("{" + name + "}", str(value))
        files = None
        if test.files:
            files = {}
            resolved_files = interpolate(test.files, self.variables)
            for field_name, location in resolved_files.items():
                files[field_name] = _load_file(self.fixtures_dir, str(location))
        return path, query or None, json_body, files

    def _assert_response(
        self,
        test: SuiteTest,
        operation: Operation,
        response: ApiResponse,
    ) -> None:
        expect = test.expect
        if response.status_code not in expect.statuses:
            wanted = " or ".join(str(code) for code in expect.statuses)
            raise AssertionError(
                f"expected HTTP {wanted}, got {response.status_code}: {response.data!r}"
            )

        payload = response.data
        schema_name = expect.schema or operation.response_schema_ref(response.status_code)
        if schema_name and isinstance(payload, (dict, list)):
            validate_schema(self.spec, schema_name, payload)

        if expect.fields:
            expected_fields = interpolate(expect.fields, self.variables)
            _assert_fields(payload, expected_fields)

        for field_path in expect.nonempty:
            value = extract(payload, field_path)
            if value in (None, "", [], {}):
                raise AssertionError(f"{field_path} was empty")

        for field_path, minimum in expect.min_items.items():
            value = extract(payload, field_path)
            if not isinstance(value, list) or len(value) < minimum:
                actual = len(value) if isinstance(value, list) else type(value).__name__
                raise AssertionError(f"{field_path} expected >= {minimum} items, got {actual}")

    def _capture(self, test: SuiteTest, response: ApiResponse) -> dict[str, Any]:
        captured: dict[str, Any] = {}
        for name, path in test.capture.items():
            paths = path if isinstance(path, list) else [path]
            last_error: ExtractError | None = None
            for candidate in paths:
                try:
                    captured[name] = extract(response.data, candidate)
                    last_error = None
                    break
                except ExtractError as exc:
                    last_error = exc
            if last_error is not None:
                continue
        return captured


def builtin_variables() -> dict[str, Any]:
    now = int(time.time())
    run_id = f"{now}{random.randint(100, 999)}"
    suffix = run_id[-8:]
    return {
        "run_id": run_id,
        "unix_now": now,
        "unix_now_plus_day": now + 86400,
        "unix_now_minus_hour": now - 3600,
        "iso_date": time.strftime("%Y-%m-%d", time.gmtime(now + 14 * 86400)),
        "entry_code": f"4{suffix[-5:]}",
        "card_number": str(random.randint(1, 65535)),
        "facility_code": str(random.randint(1, 255)),
        "license_plate": f"VAT{suffix[-3:]}",
        "mfa_code": f"{random.randint(100000, 999999)}",
        "test_email": f"vatest.{run_id}@example.invalid",
        "test_group_name": f"vatest-group-{run_id}",
        "test_level_name": f"vatest-level-{run_id}",
        "test_calendar_name": f"vatest-calendar-{run_id}",
        "test_external_id": f"vatest-{run_id}",
    }


def _assert_fields(payload: Any, expected: Any, path: str = "$") -> None:
    if isinstance(expected, dict):
        if not isinstance(payload, dict):
            raise AssertionError(f"{path} expected object, got {type(payload).__name__}")
        for key, value in expected.items():
            if key not in payload:
                raise AssertionError(f"{path}.{key} missing from response")
            _assert_fields(payload[key], value, f"{path}.{key}")
        return
    if isinstance(expected, list):
        if not isinstance(payload, list):
            raise AssertionError(f"{path} expected list, got {type(payload).__name__}")
        if len(payload) < len(expected):
            raise AssertionError(f"{path} expected at least {len(expected)} items")
        for index, value in enumerate(expected):
            _assert_fields(payload[index], value, f"{path}[{index}]")
        return
    if payload != expected:
        raise AssertionError(f"{path} expected {expected!r}, got {payload!r}")


def _load_file(fixtures_dir: Path, location: str) -> tuple[str, bytes, str]:
    path = Path(location)
    if not path.is_absolute():
        path = fixtures_dir / location
    content = path.read_bytes()
    suffix = path.suffix.lower()
    content_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
    }.get(suffix, "application/octet-stream")
    return (path.name, content, content_type)
