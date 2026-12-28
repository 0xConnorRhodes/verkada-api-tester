"""HTTP client for the Verkada public API."""

from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from verkada_api_tester.config import (
    REGION_PROBE_ORDER,
    REGIONS,
    ApiTarget,
    resolve_target,
)

TOKEN_PATH = "/token"
DEFAULT_TIMEOUT = 30.0
MAX_RETRIES = 6


class VerkadaApiError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, body: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


@dataclass(frozen=True)
class ApiResponse:
    status_code: int
    headers: dict[str, str]
    data: Any
    text: str
    elapsed_ms: float


class VerkadaClient:
    def __init__(
        self,
        api_key: str,
        *,
        target: ApiTarget | None = None,
        region: str | None = None,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("An API key is required")
        self.api_key = api_key
        self.target = target or resolve_target(region=region, base_url=base_url)
        self._token: str | None = None
        self._token_fetched_at = 0.0
        self._client = httpx.Client(
            base_url=self.target.base_url,
            timeout=timeout,
            transport=transport,
            headers={"accept": "application/json"},
        )

    @property
    def base_url(self) -> str:
        return self.target.base_url

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> VerkadaClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def login(self) -> str:
        response = self._send(
            "POST",
            TOKEN_PATH,
            headers={"x-api-key": self.api_key},
            authenticate=False,
        )
        if response.status_code != 200 or not isinstance(response.data, dict):
            raise VerkadaApiError(
                f"Token request failed with HTTP {response.status_code}",
                status_code=response.status_code,
                body=response.data or response.text,
            )
        token = response.data.get("token")
        if not isinstance(token, str) or not token:
            raise VerkadaApiError("Token response did not include a token", body=response.data)
        self._token = token
        self._token_fetched_at = time.monotonic()
        return token

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Any = None,
        files: Mapping[str, Path | bytes | tuple[str, bytes, str]] | None = None,
        headers: Mapping[str, str] | None = None,
        authenticate: bool = True,
        expected_status: int | None = None,
    ) -> ApiResponse:
        response = self._send(
            method,
            path,
            params=params,
            json=json,
            files=files,
            headers=headers,
            authenticate=authenticate,
        )
        if expected_status is not None and response.status_code != expected_status:
            raise VerkadaApiError(
                f"{method} {path} returned HTTP {response.status_code}, expected {expected_status}",
                status_code=response.status_code,
                body=response.data or response.text,
            )
        return response

    def _send(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Any = None,
        files: Mapping[str, Path | bytes | tuple[str, bytes, str]] | None = None,
        headers: Mapping[str, str] | None = None,
        authenticate: bool = True,
    ) -> ApiResponse:
        last_error: Exception | None = None
        refreshed = False
        for attempt in range(MAX_RETRIES):
            request_headers = dict(headers or {})
            if authenticate:
                request_headers["x-verkada-auth"] = self._ensure_token()
            else:
                request_headers.setdefault("x-api-key", self.api_key)
            try:
                started = time.perf_counter()
                http_response = self._client.request(
                    method,
                    path,
                    params=_clean_params(params),
                    json=json if files is None else None,
                    files=_prepare_files(files) if files else None,
                    headers=request_headers,
                )
                elapsed_ms = (time.perf_counter() - started) * 1000
            except httpx.HTTPError as exc:
                last_error = exc
                time.sleep(_backoff(attempt))
                continue

            if http_response.status_code == 401 and authenticate and not refreshed:
                self._token = None
                refreshed = True
                continue
            if http_response.status_code == 429:
                time.sleep(_retry_after(http_response, attempt))
                continue

            return ApiResponse(
                status_code=http_response.status_code,
                headers=dict(http_response.headers),
                data=_decode_body(http_response),
                text=http_response.text,
                elapsed_ms=elapsed_ms,
            )

        raise VerkadaApiError(f"Request failed after retries: {last_error}")

    def _ensure_token(self) -> str:
        # Tokens last 30 minutes; refresh a little early.
        if self._token and (time.monotonic() - self._token_fetched_at) < 25 * 60:
            return self._token
        return self.login()


def discover_target(api_key: str, *, timeout: float = 10.0) -> ApiTarget:
    """POST /token against known regions until one accepts the key."""
    failures: list[str] = []
    for name in REGION_PROBE_ORDER:
        base_url = REGIONS[name]
        try:
            response = httpx.post(
                f"{base_url}/token",
                headers={"accept": "application/json", "x-api-key": api_key},
                timeout=timeout,
            )
        except httpx.HTTPError as exc:
            failures.append(f"{name}: {exc}")
            continue
        if response.status_code == 200:
            data = response.json() if response.content else {}
            if isinstance(data, dict) and data.get("token"):
                return ApiTarget(region=name, base_url=base_url)
        failures.append(f"{name}: HTTP {response.status_code}")
    raise VerkadaApiError(
        "API key was not accepted by any known region. Tried: " + "; ".join(failures)
    )


def _clean_params(params: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if params is None:
        return None
    cleaned: dict[str, Any] = {}
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, bool):
            cleaned[key] = "true" if value else "false"
        else:
            cleaned[key] = value
    return cleaned


def _prepare_files(
    files: Mapping[str, Path | bytes | tuple[str, bytes, str]],
) -> dict[str, tuple[str, bytes, str]]:
    prepared: dict[str, tuple[str, bytes, str]] = {}
    for field, value in files.items():
        if isinstance(value, Path):
            prepared[field] = (value.name, value.read_bytes(), "application/octet-stream")
        elif isinstance(value, bytes):
            prepared[field] = (field, value, "application/octet-stream")
        else:
            prepared[field] = value
    return prepared


def _decode_body(response: httpx.Response) -> Any:
    if not response.content:
        return None
    content_type = response.headers.get("content-type", "")
    if "json" in content_type:
        try:
            return response.json()
        except ValueError:
            return response.text
    try:
        return response.json()
    except ValueError:
        return response.content if "image" in content_type else response.text


def _retry_after(response: httpx.Response, attempt: int) -> float:
    header = response.headers.get("retry-after")
    if header:
        try:
            return max(float(header), 0.0)
        except ValueError:
            pass
    return max(5.0, _backoff(attempt))


def _backoff(attempt: int) -> float:
    return min(20.0, 0.5 * (2**attempt))
