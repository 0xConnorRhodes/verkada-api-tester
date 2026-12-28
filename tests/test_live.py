"""Live Verkada API checks. Skipped unless VERKADA_API_KEY is set."""

from __future__ import annotations

import os

import pytest

from verkada_api_tester.client import VerkadaClient, discover_target
from verkada_api_tester.config import resolve_target
from verkada_api_tester.runner import SuiteRunner
from verkada_api_tester.spec import OpenApiSpec
from verkada_api_tester.suite import assert_suite_matches_spec, load_suites

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def api_key() -> str:
    key = os.environ.get("VERKADA_API_KEY")
    if not key:
        pytest.skip("VERKADA_API_KEY is not set")
    return key


def test_live_core_and_access_suites(api_key: str) -> None:
    spec = OpenApiSpec.load()
    suites = load_suites(["core", "access"])
    for suite in suites:
        assert_suite_matches_spec(suite, spec)
    if os.environ.get("VERKADA_REGION") or os.environ.get("VERKADA_BASE_URL"):
        target = resolve_target(
            region=os.environ.get("VERKADA_REGION"),
            base_url=os.environ.get("VERKADA_BASE_URL"),
        )
    else:
        target = discover_target(api_key)
    with VerkadaClient(api_key, target=target) as client:
        report = SuiteRunner(client, spec).run(suites)
    failed = [result for result in report.results if result.failed]
    assert not failed, "\n".join(
        f"{item.suite}/{item.test_id}: {item.message}" for item in failed
    )
