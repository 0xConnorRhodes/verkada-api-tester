"""Bulk-create access users through pykada."""

from __future__ import annotations

import builtins
import random
import time
from typing import Any

from verkada_api_tester.config import ApiTarget, resolve_target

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
    pause_seconds: float = 0.22,
) -> list[dict[str, Any]]:
    """Create ``count`` Core/Access users using pykada's CoreCommandClient.

    Creating a Core user is the documented way to add an Access user; the
    new identity then appears in GET /access/v1/access_users.
    """
    target = target or resolve_target(region=region, base_url=base_url)
    client = _core_client(api_key, target)
    run_id = time.strftime("%Y%m%d%H%M%S")
    created: list[dict[str, Any]] = []
    errors: list[str] = []
    with _suppress_pykada_auth_prints():
        for index in range(1, count + 1):
            payload = random_user(index, prefix, run_id)
            try:
                response = client.create_user(**payload)
            except Exception as exc:
                errors.append(f"{payload['external_id']}: {exc}")
                time.sleep(pause_seconds)
                continue
            if not isinstance(response, dict):
                errors.append(f"{payload['external_id']}: unexpected response {response!r}")
            else:
                created.append(response)
            if index % 50 == 0:
                print(f"Created {len(created)}/{count} users ({len(errors)} errors)")
            time.sleep(pause_seconds)
    if errors and not created:
        raise RuntimeError("No users created. First errors:\n" + "\n".join(errors[:5]))
    if errors:
        print(f"{len(errors)} create calls failed. First: {errors[0]}")
    return created


def _core_client(api_key: str, target: ApiTarget):
    try:
        from pykada.api_tokens import VerkadaTokenManager
        from pykada.core_command import CoreCommandClient
        import pykada.core_command as core_command
    except ImportError as exc:
        raise RuntimeError(
            "pykada is required for seed-users. Install with: uv sync --extra seed"
        ) from exc

    core_command.COMMAND_USER_ENDPOINT = f"{target.base_url}/core/v1/user"
    token_manager = VerkadaTokenManager(
        api_key=api_key,
        token_url=f"{target.base_url}/token",
    )
    return CoreCommandClient(token_manager=token_manager)


class _suppress_pykada_auth_prints:
    """pykada prints request headers (including the auth token) on every call."""

    def __enter__(self) -> _suppress_pykada_auth_prints:
        self._original = builtins.print

        def filtered(*args: object, **kwargs: object) -> None:
            if args and isinstance(args[0], dict) and "x-verkada-auth" in args[0]:
                return
            self._original(*args, **kwargs)

        builtins.print = filtered  # type: ignore[assignment]
        return self

    def __exit__(self, *exc: object) -> None:
        builtins.print = self._original
