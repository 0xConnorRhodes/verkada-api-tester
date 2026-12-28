"""${variable} substitution for declarative request payloads."""

from __future__ import annotations

import re
from typing import Any

PLACEHOLDER = re.compile(r"\$\{([a-zA-Z0-9_]+)\}")


class UnresolvedVariable(ValueError):
    """Raised when a placeholder has no value in the current context."""


def interpolate(value: Any, variables: dict[str, Any]) -> Any:
    if isinstance(value, str):
        return _interpolate_string(value, variables)
    if isinstance(value, list):
        return [interpolate(item, variables) for item in value]
    if isinstance(value, dict):
        return {key: interpolate(item, variables) for key, item in value.items()}
    return value


def missing_variables(value: Any, variables: dict[str, Any]) -> list[str]:
    names: list[str] = []
    _collect_missing(value, variables, names)
    return names


def _collect_missing(value: Any, variables: dict[str, Any], names: list[str]) -> None:
    if isinstance(value, str):
        for match in PLACEHOLDER.finditer(value):
            name = match.group(1)
            if name not in variables and name not in names:
                names.append(name)
    elif isinstance(value, list):
        for item in value:
            _collect_missing(item, variables, names)
    elif isinstance(value, dict):
        for item in value.values():
            _collect_missing(item, variables, names)


def _interpolate_string(value: str, variables: dict[str, Any]) -> Any:
    match = PLACEHOLDER.fullmatch(value)
    if match:
        name = match.group(1)
        if name not in variables:
            raise UnresolvedVariable(name)
        return variables[name]

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in variables:
            raise UnresolvedVariable(name)
        return str(variables[name])

    return PLACEHOLDER.sub(replace, value)
