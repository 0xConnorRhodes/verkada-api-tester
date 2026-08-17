"""Bulk-create access users through pykada."""

from __future__ import annotations

import random
import time
from typing import Any

from verkada_api_test.config import ApiTarget, resolve_target

FIRST_NAMES = [
    "Avery", "Blake", "Cameron", "Dana", "Ellis", "Finley", "Gray", "Harper",
    "Indigo", "Jordan", "Kai", "Logan", "Morgan", "Noel", "Oakley", "Parker",
    "Quinn", "Riley", "Sage", "Taylor", "Uma", "Val", "Xander", "Yael", "Zion",
]
LAST_NAMES = [
    "Adler", "Brooks", "Chen", "Dalton", "Ellis", "Foster", "Garcia", "Hayes",
    "Ibarra", "Jones", "Khan", "Lopez", "Martinez", "Nguyen", "Ortiz", "Patel",
    "Quinn", "Reed", "Singh", "Turner", "Underwood", "Vega", "Walsh", "Young",
]
MIDDLE_NAMES = ["A", "J", "M", "R", "T", "Lee", "Ann", "James"]
DEPARTMENTS = [
    "Engineering", "Facilities", "Finance", "Human Resources", "Legal",
    "Operations", "Product", "Sales", "Security", "Support",
]
TITLES = [
    "Analyst", "Associate", "Coordinator", "Director", "Engineer",
    "Manager", "Specialist", "Technician",
]
EMPLOYEE_TYPES = ["full_time", "part_time", "contractor", "intern", "temporary"]
COMPANIES = ["Northwind", "Contoso", "Initech", "Umbrella Lab", "Pioneer Works"]


def random_user(index: int, prefix: str, run_id: str) -> dict[str, str]:
    rng = random.Random(f"{run_id}-{index}")
    first = rng.choice(FIRST_NAMES)
    middle = rng.choice(MIDDLE_NAMES)
    last = rng.choice(LAST_NAMES)
    department = rng.choice(DEPARTMENTS)
    return {
        "external_id": f"{prefix}-{run_id}-{index:04d}",
        "first_name": first,
        "middle_name": middle,
        "last_name": last,
        "email": f"{prefix}.{run_id}.{index:04d}@example.invalid",
        "employee_id": f"E{rng.randint(100000, 999999)}",
        "department": department,
        "department_id": f"D{rng.randint(10, 99)}",
        "employee_title": rng.choice(TITLES),
        "employee_type": rng.choice(EMPLOYEE_TYPES),
        "company_name": rng.choice(COMPANIES),
        "phone": f"+1555{rng.randint(1000000, 9999999)}",
    }


def seed_access_users(
    api_key: str,
    *,
    count: int = 1000,
    prefix: str = "vatest-bulk",
    target: ApiTarget | None = None,
    region: str | None = None,
    base_url: str | None = None,
    pause_seconds: float = 0.25,
) -> list[dict[str, Any]]:
    """Create ``count`` Core/Access users using pykada's request manager.

    Creating a Core user is the documented way to add an Access user; the
    new identity then appears in GET /access/v1/access_users.
    """
    target = target or resolve_target(region=region, base_url=base_url)
    manager = _request_manager(api_key, target)
    run_id = time.strftime("%Y%m%d%H%M%S")
    created: list[dict[str, Any]] = []
    for index in range(1, count + 1):
        payload = random_user(index, prefix, run_id)
        response = _create_user(manager, target.base_url, payload)
        created.append(response)
        if index % 50 == 0:
            print(f"Created {index}/{count} users")
        time.sleep(pause_seconds)
    return created


def _request_manager(api_key: str, target: ApiTarget):
    try:
        from pykada.verkada_requests import RequestManager
    except ImportError as exc:
        raise RuntimeError(
            "pykada is required for seed-users. Install with: uv sync --extra seed"
        ) from exc

    kwargs: dict[str, Any] = {
        "api_key": api_key,
        "timeout_seconds": 30,
        "max_retries": 5,
        "backoff_factor": 0.5,
        "retry_delay_seconds": 1,
    }
    manager = RequestManager(**kwargs)
    _point_manager_at_target(manager, target)
    return manager


def _point_manager_at_target(manager: Any, target: ApiTarget) -> None:
    """Best-effort override so GovCloud/base URL selection still applies."""
    for attr in ("base_url", "api_base_url", "host", "url"):
        if hasattr(manager, attr):
            try:
                setattr(manager, attr, target.base_url)
            except Exception:
                pass
    if hasattr(manager, "region"):
        try:
            setattr(manager, "region", target.region)
        except Exception:
            pass


def _create_user(manager: Any, base_url: str, payload: dict[str, str]) -> dict[str, Any]:
    url = f"{base_url.rstrip('/')}/core/v1/user"
    response = manager.post(url=url, json=payload)
    if getattr(response, "status_code", 200) not in (200, 201):
        body = getattr(response, "text", response)
        raise RuntimeError(f"Create user failed ({getattr(response, 'status_code', '?')}): {body}")
    data = response.json() if hasattr(response, "json") else response
    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected create-user response: {data!r}")
    return data
