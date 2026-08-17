from verkada_api_test.spec import OpenApiSpec
from verkada_api_test.suite import assert_suite_matches_spec, load_suites


CORE_OPS = {
    "postLoginApiKeyViewV2",
    "postUserViewV1",
    "getUserViewV1",
    "putUserViewV1",
    "deleteUserViewV1",
    "getAuditLogsViewV1",
}

ACCESS_PREFIXES = ("/access/", "/v2/access/", "/events/v1/access")


def test_bundled_suites_reference_real_operations():
    spec = OpenApiSpec.load()
    suites = load_suites()
    assert {suite.name for suite in suites} >= {"core", "access"}
    for suite in suites:
        assert suite.tests
        assert_suite_matches_spec(suite, spec)


def test_core_suite_covers_core_operations():
    suite = next(item for item in load_suites(["core"]))
    covered = {test.operation_id for test in suite.tests}
    missing = CORE_OPS - covered
    assert not missing, f"core suite missing {missing}"


def test_access_suite_covers_access_control_operations():
    spec = OpenApiSpec.load()
    suite = next(item for item in load_suites(["access"]))
    covered = {test.operation_id for test in suite.tests}
    required = {
        op.operation_id
        for op in spec.operations.values()
        if op.path.startswith(ACCESS_PREFIXES)
    }
    # Creating an access user is done through the Core user API.
    required.add("postUserViewV1")
    required.add("deleteUserViewV1")
    missing = required - covered
    assert not missing, f"access suite missing {sorted(missing)}"
