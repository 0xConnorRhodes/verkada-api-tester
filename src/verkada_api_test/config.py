"""Region and base-URL selection for commercial and GovCloud deployments."""

from __future__ import annotations

from dataclasses import dataclass

REGIONS: dict[str, str] = {
    "us": "https://api.verkada.com",
    "us-oh": "https://api.oh.verkada.com",
    "eu": "https://api.eu.verkada.com",
    "au": "https://api.au.verkada.com",
    "gov": "https://api.verkadagov.com",
}

DEFAULT_REGION = "us"
DEFAULT_BASE_URL = REGIONS[DEFAULT_REGION]
GOV_BASE_URL = REGIONS["gov"]
REGION_PROBE_ORDER = ("us", "gov", "eu", "au", "us-oh")


@dataclass(frozen=True)
class ApiTarget:
    """Where requests should be sent."""

    region: str
    base_url: str

    @property
    def is_gov(self) -> bool:
        return self.base_url.rstrip("/").endswith("verkadagov.com")


def resolve_target(
    region: str | None = None,
    base_url: str | None = None,
) -> ApiTarget:
    """Resolve a commercial region or an explicit base URL.

    ``base_url`` wins when both are provided so GovCloud and private
    endpoints can be targeted without inventing a region name.
    """
    if base_url:
        cleaned = base_url.rstrip("/")
        matched = next((name for name, url in REGIONS.items() if url == cleaned), "custom")
        return ApiTarget(region=matched, base_url=cleaned)

    name = (region or DEFAULT_REGION).lower()
    if name not in REGIONS:
        known = ", ".join(sorted(REGIONS))
        raise ValueError(f"Unknown region {region!r}. Expected one of: {known}")
    return ApiTarget(region=name, base_url=REGIONS[name])
