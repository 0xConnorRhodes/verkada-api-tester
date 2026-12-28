from verkada_api_tester.seed import random_user

CREATE_USER_FIELDS = {
    "company_name",
    "department",
    "department_id",
    "email",
    "employee_id",
    "employee_title",
    "employee_type",
    "external_id",
    "first_name",
    "last_name",
    "middle_name",
    "phone",
}


def test_random_user_fills_every_create_user_field():
    payload = random_user(1, "vatest-bulk", "run")
    assert set(payload) == CREATE_USER_FIELDS
    for value in payload.values():
        assert isinstance(value, str) and value


def test_random_users_are_deterministic_per_index():
    first = random_user(3, "vatest-bulk", "run")
    second = random_user(3, "vatest-bulk", "run")
    other = random_user(4, "vatest-bulk", "run")
    assert first == second
    assert first["external_id"] != other["external_id"]
    assert first["external_id"].startswith("vatest-bulk-run-0003")


def test_seed_uses_pykada_core_client(monkeypatch):
    from verkada_api_tester.config import resolve_target
    from verkada_api_tester import seed as seed_mod

    created_payloads = []

    class FakeClient:
        def create_user(self, **payload):
            created_payloads.append(payload)
            return {"user_id": "u1", **payload}

    monkeypatch.setattr(seed_mod, "_core_client", lambda api_key, target: FakeClient())
    users = seed_mod.seed_access_users(
        "key",
        count=2,
        prefix="vatest-bulk",
        target=resolve_target(region="gov"),
        pause_seconds=0,
    )
    assert len(users) == 2
    assert created_payloads[0]["external_id"].endswith("0001")
    assert set(created_payloads[0]) == CREATE_USER_FIELDS
