from click.testing import CliRunner

from verkada_api_tester.cli import main


def test_list_endpoints_includes_token_and_access_users():
    result = CliRunner().invoke(main, ["list-endpoints", "--tag", "API Login", "--tag", "Access User Information"])
    assert result.exit_code == 0
    assert "postLoginApiKeyViewV2" in result.output
    assert "getAccessMembersViewV1" in result.output


def test_list_suites_prints_core_and_access():
    result = CliRunner().invoke(main, ["list-suites"])
    assert result.exit_code == 0
    assert "core:" in result.output
    assert "access:" in result.output
    assert "get-api-token" in result.output
    assert "list-access-users" in result.output
