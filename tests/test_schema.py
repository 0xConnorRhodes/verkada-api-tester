import pytest

from verkada_api_tester.schema import SchemaError, validate_schema
from verkada_api_tester.spec import OpenApiSpec


@pytest.fixture
def spec() -> OpenApiSpec:
    return OpenApiSpec.load()


def test_token_schema_accepts_token_string(spec: OpenApiSpec):
    validate_schema(spec, "ApiLoginToken", {"token": "abc"})


def test_token_schema_rejects_missing_wrong_type(spec: OpenApiSpec):
    with pytest.raises(SchemaError):
        validate_schema(spec, "ApiLoginToken", {"token": 12})


def test_user_list_schema_accepts_empty_members(spec: OpenApiSpec):
    validate_schema(spec, "BaseAccessMemberResponseListV1", {"access_members": []})


def test_user_list_schema_rejects_bad_member(spec: OpenApiSpec):
    with pytest.raises(SchemaError):
        validate_schema(
            spec,
            "BaseAccessMemberResponseListV1",
            {"access_members": ["not-an-object"]},
        )


def test_optional_null_fields_are_allowed(spec: OpenApiSpec):
    validate_schema(
        spec,
        "AuditLogResponseV1",
        {"audit_logs": [], "next_page_token": None},
    )

    validate_schema(
        spec,
        "ApiLoginToken",
        {"token": "abc", "expires_in": 1800},
    )


def test_strict_additional_properties_can_be_enabled(spec: OpenApiSpec):
    with pytest.raises(SchemaError):
        validate_schema(
            spec,
            "ApiLoginToken",
            {"token": "abc", "expires_in": 1800},
            strict_additional=True,
        )
