from verkada_api_tester.client import VerkadaClient, VerkadaApiError
import httpx
import pytest


def test_login_sends_api_key_header():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/token"
        assert request.headers["x-api-key"] == "secret"
        return httpx.Response(200, json={"token": "tok"})

    with VerkadaClient("secret", base_url="https://api.verkada.com", transport=httpx.MockTransport(handler)) as client:
        assert client.login() == "tok"


def test_authenticated_request_uses_token_and_retries_429():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"token": "tok"})
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"retry-after": "0"})
        assert request.headers["x-verkada-auth"] == "tok"
        return httpx.Response(200, json={"access_members": []})

    with VerkadaClient("secret", base_url="https://api.verkada.com", transport=httpx.MockTransport(handler)) as client:
        response = client.request("GET", "/access/v1/access_users")
    assert response.status_code == 200
    assert calls["n"] == 2


def test_discover_target_picks_gov_when_commercial_rejects(respx_mock):
    from verkada_api_tester.client import discover_target

    respx_mock.post("https://api.verkada.com/token").mock(
        return_value=httpx.Response(409, json={"message": "Authentication error"})
    )
    respx_mock.post("https://api.verkadagov.com/token").mock(
        return_value=httpx.Response(200, json={"token": "gov-tok"})
    )
    target = discover_target("secret")
    assert target.region == "gov"
    assert target.is_gov


def test_login_error_includes_status():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "nope"})

    with VerkadaClient("secret", base_url="https://api.verkada.com", transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(VerkadaApiError) as exc:
            client.login()
    assert exc.value.status_code == 401
