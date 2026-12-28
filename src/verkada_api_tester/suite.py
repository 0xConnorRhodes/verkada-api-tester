"""Load declarative YAML suites that name Verkada operations to exercise."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from verkada_api_tester.spec import OpenApiSpec, PACKAGE_ROOT

DEFAULT_SUITES_DIR = PACKAGE_ROOT / "suites"


@dataclass(frozen=True)
class Expectation:
    # One status, or several when the API documents more than one success
    # status for an operation (for example 200 or 201, 200 or 204).
    status: int | tuple[int, ...] = 200
    schema: str | None = None
    fields: dict[str, Any] = field(default_factory=dict)
    nonempty: tuple[str, ...] = ()
    min_items: dict[str, int] = field(default_factory=dict)
    allow_empty: bool = True

    def __post_init__(self) -> None:
        statuses = (self.status,) if isinstance(self.status, int) else tuple(self.status)
        object.__setattr__(self, "status", tuple(int(code) for code in statuses))

    @property
    def statuses(self) -> tuple[int, ...]:
        return self.status  # type: ignore[return-value]


@dataclass(frozen=True)
class SuiteTest:
    id: str
    operation_id: str
    description: str = ""
    path_params: dict[str, Any] = field(default_factory=dict)
    query: dict[str, Any] = field(default_factory=dict)
    json: Any = None
    files: dict[str, str] = field(default_factory=dict)
    expect: Expectation = field(default_factory=Expectation)
    capture: dict[str, Any] = field(default_factory=dict)
    skip_if_missing: tuple[str, ...] = ()
    skip_if_empty: tuple[str, ...] = ()
    destructive: bool = False
    cleanup: bool = False
    optional: bool = False
    notes: str = ""


@dataclass(frozen=True)
class Suite:
    name: str
    description: str
    path: Path
    tests: tuple[SuiteTest, ...]


def load_suite(path: Path) -> Suite:
    with path.open() as handle:
        raw = yaml.safe_load(handle)
    if not isinstance(raw, dict):
        raise ValueError(f"Suite {path} must be a mapping")
    tests = tuple(_parse_test(item, index) for index, item in enumerate(raw.get("tests") or []))
    return Suite(
        name=str(raw.get("name") or path.stem),
        description=str(raw.get("description") or ""),
        path=path,
        tests=tests,
    )


def load_suites(
    names: list[str] | None = None,
    suites_dir: Path | None = None,
) -> list[Suite]:
    directory = suites_dir or DEFAULT_SUITES_DIR
    if names:
        paths = [_resolve_suite_path(directory, name) for name in names]
    else:
        paths = sorted(directory.glob("*.yaml"))
    return [load_suite(path) for path in paths]


def _resolve_suite_path(directory: Path, name: str) -> Path:
    candidate = Path(name)
    if candidate.exists():
        return candidate
    for option in (directory / name, directory / f"{name}.yaml"):
        if option.exists():
            return option
    raise FileNotFoundError(f"No suite named {name!r} in {directory}")


def _parse_test(raw: Any, index: int) -> SuiteTest:
    if not isinstance(raw, dict):
        raise ValueError(f"Test {index} must be a mapping")
    test_id = str(raw.get("id") or f"test-{index}")
    operation_id = raw.get("operationId") or raw.get("operation_id")
    if not operation_id:
        raise ValueError(f"Test {test_id} is missing operationId")
    expect_raw = raw.get("expect") or {}
    raw_status = expect_raw.get("status", 200)
    expect = Expectation(
        status=tuple(raw_status) if isinstance(raw_status, list) else int(raw_status),
        schema=expect_raw.get("schema"),
        fields=dict(expect_raw.get("fields") or {}),
        nonempty=tuple(expect_raw.get("nonempty") or ()),
        min_items={str(k): int(v) for k, v in (expect_raw.get("min_items") or {}).items()},
        allow_empty=bool(expect_raw.get("allow_empty", True)),
    )
    return SuiteTest(
        id=test_id,
        operation_id=str(operation_id),
        description=str(raw.get("description") or ""),
        path_params=dict(raw.get("path") or raw.get("path_params") or {}),
        query=dict(raw.get("query") or {}),
        json=raw.get("json"),
        files=dict(raw.get("files") or {}),
        expect=expect,
        capture=dict(raw.get("capture") or {}),
        skip_if_missing=tuple(raw.get("skip_if_missing") or ()),
        skip_if_empty=tuple(raw.get("skip_if_empty") or ()),
        destructive=bool(raw.get("destructive", False)),
        cleanup=bool(raw.get("cleanup", False)),
        optional=bool(raw.get("optional", False)),
        notes=str(raw.get("notes") or ""),
    )


def assert_suite_matches_spec(suite: Suite, spec: OpenApiSpec) -> None:
    unknown = [test.operation_id for test in suite.tests if test.operation_id not in spec.operations]
    if unknown:
        raise ValueError(f"Suite {suite.name} references unknown operations: {', '.join(unknown)}")
