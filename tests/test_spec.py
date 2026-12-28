from verkada_api_tester.spec import OpenApiSpec


def test_spec_loads_and_indexes_token_login():
    spec = OpenApiSpec.load()
    op = spec.get_operation("postLoginApiKeyViewV2")
    assert op.method == "POST"
    assert op.path == "/token"
    assert op.uses_api_key_auth
    assert op.response_schema_ref() == "ApiLoginToken"


def test_core_and_access_operations_are_present():
    spec = OpenApiSpec.load()
    for operation_id in (
        "postUserViewV1",
        "getUserViewV1",
        "putUserViewV1",
        "deleteUserViewV1",
        "getAuditLogsViewV1",
        "getAccessMembersViewV1",
        "getAccessDoorInformationViewV1",
        "postAccessGroupViewV1",
    ):
        spec.get_operation(operation_id)


def test_unknown_operation_raises():
    spec = OpenApiSpec.load()
    try:
        spec.get_operation("notARealOperation")
    except KeyError:
        return
    raise AssertionError("expected KeyError")
