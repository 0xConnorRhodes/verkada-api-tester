"""Lenient OpenAPI 3 schema checks for live API payloads."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from verkada_api_tester.spec import OpenApiSpec


@dataclass(frozen=True)
class SchemaIssue:
    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


class SchemaError(ValueError):
    def __init__(self, issues: list[SchemaIssue]) -> None:
        self.issues = issues
        super().__init__("; ".join(str(issue) for issue in issues))


def validate_schema(
    spec: OpenApiSpec,
    schema_name: str,
    payload: Any,
    *,
    strict_additional: bool = False,
) -> None:
    schema = spec.schema(schema_name)
    issues = _validate(spec, schema, payload, "$", strict_additional)
    if issues:
        raise SchemaError(issues)


def _validate(
    spec: OpenApiSpec,
    schema: dict[str, Any],
    value: Any,
    path: str,
    strict_additional: bool,
) -> list[SchemaIssue]:
    schema = _resolve(spec, schema)
    issues: list[SchemaIssue] = []

    if "allOf" in schema:
        merged = _merge_object_parts(spec, schema)
        remaining = {key: item for key, item in merged.items() if key != "allOf"}
        return _validate(spec, remaining, value, path, strict_additional)

    if "anyOf" in schema:
        nested = [
            _validate(spec, option, value, path, strict_additional) for option in schema["anyOf"]
        ]
        if all(nested):
            issues.append(
                SchemaIssue(path, "value did not match any anyOf option")
            )
        return issues

    if "oneOf" in schema:
        matches = [
            not _validate(spec, option, value, path, strict_additional)
            for option in schema["oneOf"]
        ]
        if sum(bool(match) for match in matches) == 0:
            issues.append(SchemaIssue(path, "value did not match any oneOf option"))
        return issues

    if value is None:
        if schema.get("nullable") or _allows_null(schema):
            return issues
        if schema.get("type") and schema.get("type") != "null":
            issues.append(SchemaIssue(path, "unexpected null"))
        return issues

    expected = schema.get("type")
    types = _as_list(expected)
    if types and not _matches_type(value, types):
        issues.append(
            SchemaIssue(path, f"expected {expected}, got {type(value).__name__}")
        )
        return issues

    if (not types or "object" in types) and isinstance(value, dict) and (
        "properties" in schema or schema.get("type") == "object"
    ):
        issues.extend(_validate_object(spec, schema, value, path, strict_additional))

    if (not types or "array" in types) and isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            issues.extend(
                _validate(spec, schema["items"], item, f"{path}[{index}]", strict_additional)
            )

    if "enum" in schema and value not in schema["enum"]:
        issues.append(SchemaIssue(path, f"value {value!r} is not one of {schema['enum']}"))

    return issues


def _validate_object(
    spec: OpenApiSpec,
    schema: dict[str, Any],
    value: Any,
    path: str,
    strict_additional: bool,
) -> list[SchemaIssue]:
    issues: list[SchemaIssue] = []
    if not isinstance(value, dict):
        issues.append(SchemaIssue(path, f"expected object, got {type(value).__name__}"))
        return issues

    properties = schema.get("properties") or {}
    required = schema.get("required") or []
    for name in required:
        if name not in value or value[name] is None:
            issues.append(SchemaIssue(f"{path}.{name}", "required field missing"))

    for name, child_schema in properties.items():
        if name not in value:
            continue
        if value[name] is None and name not in required:
            continue
        issues.extend(
            _validate(spec, child_schema, value[name], f"{path}.{name}", strict_additional)
        )

    if strict_additional and schema.get("additionalProperties") is False:
        extra = [name for name in value if name not in properties]
        if extra:
            issues.append(SchemaIssue(path, f"unexpected fields: {', '.join(extra)}"))
    return issues


def _resolve(spec: OpenApiSpec, schema: dict[str, Any]) -> dict[str, Any]:
    ref = schema.get("$ref")
    if not isinstance(ref, str):
        return schema
    if not ref.startswith("#/components/schemas/"):
        raise ValueError(f"Unsupported $ref {ref}")
    resolved = dict(spec.schema(ref.rsplit("/", 1)[-1]))
    extras = {key: value for key, value in schema.items() if key != "$ref"}
    resolved.update(extras)
    return resolved


def _merge_object_parts(spec: OpenApiSpec, schema: dict[str, Any]) -> dict[str, Any]:
    properties: dict[str, Any] = dict(schema.get("properties") or {})
    required: list[str] = list(schema.get("required") or [])
    for part in schema.get("allOf") or []:
        resolved = _resolve(spec, part)
        properties.update(resolved.get("properties") or {})
        for name in resolved.get("required") or []:
            if name not in required:
                required.append(name)
    if not properties:
        return schema
    merged = dict(schema)
    merged["properties"] = properties
    merged["required"] = required
    merged["type"] = merged.get("type") or "object"
    return merged


def _as_list(expected: Any) -> list[str]:
    if expected is None:
        return []
    if isinstance(expected, list):
        return [str(item) for item in expected]
    return [str(expected)]


def _allows_null(schema: dict[str, Any]) -> bool:
    return "null" in _as_list(schema.get("type"))


def _matches_type(value: Any, types: list[str]) -> bool:
    for expected in types:
        if expected == "string" and isinstance(value, str):
            return True
        if expected == "integer" and isinstance(value, int) and not isinstance(value, bool):
            return True
        if expected == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
            return True
        if expected == "boolean" and isinstance(value, bool):
            return True
        if expected == "object" and isinstance(value, dict):
            return True
        if expected == "array" and isinstance(value, list):
            return True
        if expected == "null" and value is None:
            return True
    return False
