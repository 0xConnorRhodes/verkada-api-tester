"""Load the vendored Verkada OpenAPI document and look up operations."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete", "head", "options"})

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = PACKAGE_ROOT / "specs" / "openapi.json"


@dataclass(frozen=True)
class Operation:
    operation_id: str
    method: str
    path: str
    summary: str
    tags: tuple[str, ...]
    parameters: tuple[dict[str, Any], ...]
    request_body: dict[str, Any] | None
    responses: dict[str, Any]

    @property
    def uses_api_key_auth(self) -> bool:
        return self.operation_id == "postLoginApiKeyViewV2" or self.path == "/token"

    def response_schema_ref(self, status: int | str = 200) -> str | None:
        response = self.responses.get(str(status)) or self.responses.get("default")
        if not response:
            return None
        content = (response.get("content") or {}).get("application/json") or {}
        schema = content.get("schema") or {}
        ref = schema.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            return ref.rsplit("/", 1)[-1]
        return None


class OpenApiSpec:
    def __init__(self, document: dict[str, Any], path: Path | None = None) -> None:
        self.document = document
        self.path = path

    @classmethod
    def load(cls, path: Path | None = None) -> OpenApiSpec:
        spec_path = path or DEFAULT_SPEC_PATH
        with spec_path.open() as handle:
            return cls(json.load(handle), path=spec_path)

    @cached_property
    def operations(self) -> dict[str, Operation]:
        found: dict[str, Operation] = {}
        for path, methods in self.document.get("paths", {}).items():
            if not isinstance(methods, dict):
                continue
            for method, op in methods.items():
                if method not in HTTP_METHODS or not isinstance(op, dict):
                    continue
                operation_id = op.get("operationId")
                if not operation_id:
                    continue
                found[operation_id] = Operation(
                    operation_id=operation_id,
                    method=method.upper(),
                    path=path,
                    summary=op.get("summary") or "",
                    tags=tuple(op.get("tags") or ()),
                    parameters=tuple(op.get("parameters") or ()),
                    request_body=op.get("requestBody"),
                    responses=op.get("responses") or {},
                )
        return found

    def get_operation(self, operation_id: str) -> Operation:
        try:
            return self.operations[operation_id]
        except KeyError as exc:
            raise KeyError(f"Unknown operationId {operation_id!r}") from exc

    def schema(self, name: str) -> dict[str, Any]:
        schemas = self.document.get("components", {}).get("schemas", {})
        if name not in schemas:
            raise KeyError(f"Unknown schema {name!r}")
        return schemas[name]

    def operations_for_tags(self, *tags: str) -> list[Operation]:
        wanted = {tag.lower() for tag in tags}
        return [
            op
            for op in self.operations.values()
            if any(tag.lower() in wanted for tag in op.tags)
            or (not op.tags and op.path.startswith("/core"))
        ]
