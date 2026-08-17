"""JSONPath-lite extraction used by declarative capture rules."""

from __future__ import annotations

from typing import Any


class ExtractError(ValueError):
    """Raised when a capture path cannot be resolved."""


def extract(document: Any, path: str) -> Any:
    """Resolve a dotted JSON path such as ``$.access_members[0].user_id``."""
    if path in {"$", ""}:
        return document

    if not path.startswith("$"):
        raise ExtractError(f"Capture path must start with '$': {path!r}")

    current = document
    remainder = path[1:]
    i = 0
    while i < len(remainder):
        if remainder[i] == ".":
            i += 1
            name, i = _read_name(remainder, i)
            current = _child(current, name, path)
        elif remainder[i] == "[":
            i += 1
            index_text, i = _read_index(remainder, i)
            current = _index(current, index_text, path)
        else:
            raise ExtractError(f"Invalid capture path {path!r}")
    return current


def _read_name(text: str, start: int) -> tuple[str, int]:
    i = start
    while i < len(text) and text[i] not in ".[":
        i += 1
    name = text[start:i]
    if not name:
        raise ExtractError("Empty field name in capture path")
    return name, i


def _read_index(text: str, start: int) -> tuple[str, int]:
    end = text.find("]", start)
    if end < 0:
        raise ExtractError("Unclosed [ in capture path")
    return text[start:end], end + 1


def _child(current: Any, name: str, path: str) -> Any:
    if not isinstance(current, dict):
        raise ExtractError(f"Cannot read field {name!r} from {type(current).__name__} at {path}")
    if name not in current:
        raise ExtractError(f"Missing field {name!r} at {path}")
    return current[name]


def _index(current: Any, index_text: str, path: str) -> Any:
    if not isinstance(current, list):
        raise ExtractError(f"Cannot index {type(current).__name__} at {path}")
    try:
        index = int(index_text)
    except ValueError as exc:
        raise ExtractError(f"Invalid list index {index_text!r} at {path}") from exc
    try:
        return current[index]
    except IndexError as exc:
        raise ExtractError(f"Index {index} out of range at {path}") from exc
