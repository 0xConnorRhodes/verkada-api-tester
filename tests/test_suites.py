from verkada_api_tester.spec import OpenApiSpec
from verkada_api_tester.suite import assert_suite_matches_spec, load_suites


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


def test_access_suite_attaches_levels_and_calendars_to_a_door():
    # Empty site/door lists fail live: access-level create returns HTTP 500
    # ("No sites found"), and a doorless exception calendar returns HTTP 403
    # on its item endpoints for a site-scoped key, which also breaks cleanup.
    suite = next(item for item in load_suites(["access"]))
    by_id = {test.id: test for test in suite.tests}
    for test_id in ("create-access-level", "update-access-level"):
        assert by_id[test_id].json["sites"] == ["${site_id}"]
        assert by_id[test_id].json["doors"] == ["${door_id}"]
        assert not by_id[test_id].optional
    for test_id in ("create-exception-calendar", "update-exception-calendar"):
        assert by_id[test_id].json["doors"] == ["${door_id}"]


def test_profile_photo_fixture_is_a_large_enough_jpeg():
    # The API rejects a 1x1 JPEG as an invalid profile photo.
    from verkada_api_tester.spec import PACKAGE_ROOT

    data = (PACKAGE_ROOT / "fixtures" / "profile.jpg").read_bytes()
    assert data[:2] == b"\xff\xd8"
    index = 2
    while index < len(data) - 1:
        assert data[index] == 0xFF
        marker = data[index + 1]
        length = int.from_bytes(data[index + 2 : index + 4], "big")
        if marker in (0xC0, 0xC2):
            height = int.from_bytes(data[index + 5 : index + 7], "big")
            width = int.from_bytes(data[index + 7 : index + 9], "big")
            assert width >= 512 and height >= 512
            return
        index += 2 + length
    raise AssertionError("no JPEG start-of-frame marker found")
