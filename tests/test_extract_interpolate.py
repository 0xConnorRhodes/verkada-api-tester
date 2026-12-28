import pytest

from verkada_api_tester.extract import ExtractError, extract
from verkada_api_tester.interpolate import UnresolvedVariable, interpolate, missing_variables


def test_extract_nested_and_index():
    payload = {"access_members": [{"user_id": "abc", "email": "a@b.c"}]}
    assert extract(payload, "$.access_members[0].user_id") == "abc"


def test_extract_missing_field():
    with pytest.raises(ExtractError):
        extract({"a": 1}, "$.b")


def test_interpolate_whole_value_preserves_type():
    assert interpolate("${count}", {"count": 3}) == 3
    assert interpolate("user-${id}", {"id": "x"}) == "user-x"


def test_interpolate_nested_structures():
    result = interpolate(
        {"query": {"user_id": "${user_id}"}, "ids": ["${user_id}"]},
        {"user_id": "u1"},
    )
    assert result == {"query": {"user_id": "u1"}, "ids": ["u1"]}


def test_missing_variables():
    assert missing_variables("hello ${a} ${b}", {"a": 1}) == ["b"]


def test_unresolved_variable_raises():
    with pytest.raises(UnresolvedVariable):
        interpolate("${missing}", {})
