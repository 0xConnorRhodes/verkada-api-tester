from verkada_api_test.seed import random_user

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
