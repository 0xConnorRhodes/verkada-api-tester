from verkada_api_tester.config import GOV_BASE_URL, REGIONS, resolve_target


def test_default_region_is_us_commercial():
    target = resolve_target()
    assert target.region == "us"
    assert target.base_url == "https://api.verkada.com"
    assert not target.is_gov


def test_gov_region_uses_verkadagov_host():
    target = resolve_target(region="gov")
    assert target.base_url == GOV_BASE_URL
    assert target.is_gov


def test_explicit_base_url_wins_over_region():
    target = resolve_target(region="us", base_url="https://api.verkadagov.com")
    assert target.base_url == "https://api.verkadagov.com"
    assert target.is_gov


def test_unknown_region_raises():
    try:
        resolve_target(region="mars")
    except ValueError as exc:
        assert "mars" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_all_documented_commercial_regions_are_present():
    assert set(REGIONS) >= {"us", "us-oh", "eu", "au", "gov"}
    assert REGIONS["eu"] == "https://api.eu.verkada.com"
    assert REGIONS["au"] == "https://api.au.verkada.com"
    assert REGIONS["us-oh"] == "https://api.oh.verkada.com"
