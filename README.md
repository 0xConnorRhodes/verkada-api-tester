# Verkada API tester

Renamed from verkada-api-test on 2026-12-28. The old `verkada-api-test` command still works as an alias.

Declarative functional tests for the Verkada public API. You name the endpoints to exercise, pass an API key, and the runner checks that each call succeeds, matches the OpenAPI schema, and returns the data the docs describe.

Commercial orgs use `https://api.verkada.com` (or `api.eu`, `api.au`, `api.oh`). GovCloud orgs use `https://api.verkadagov.com`.

## Setup

```bash
uv sync --group dev
```

Copy `env.example` to `.env` and set `VERKADA_API_KEY`. The CLI also accepts `--api-key`. Do not commit the key.

## Run the suites

```bash
# Core + Access Control (default)
uv run verkada-api-tester run

# One suite
uv run verkada-api-tester run --suite core
uv run verkada-api-tester run --suite access

# GovCloud
uv run verkada-api-tester run --region gov
# or
uv run verkada-api-tester run --base-url https://api.verkadagov.com

# Door unlock, scenario activate/release, Pass invites, face-unlock emails
uv run verkada-api-tester run --include-destructive
```

Offline unit tests (no API key):

```bash
uv run pytest
```

Live API tests (same suites as the CLI):

```bash
uv run pytest -m live
```

## What the bundled suites cover

| Suite | Endpoints |
|---|---|
| `core` | `POST /token`, Core user CRUD, audit logs |
| `access` | Access users, groups, credentials, doors, access levels, exception calendars, scenarios, access events, profile photos. Door unlock / scenario activate / Pass invite / face-unlock invite are marked `destructive` and skipped unless you pass `--include-destructive`. |

Write tests create a throwaway user/group/calendar named `vatest-*` and delete them at the end of the run.

## Writing a suite

Add a YAML file under `suites/`. Each test names an OpenAPI `operationId`:

```yaml
name: core
description: Core API
tests:
  - id: get-api-token
    operationId: postLoginApiKeyViewV2
    expect:
      status: 200
      schema: ApiLoginToken
      nonempty: ["$.token"]
    capture:
      token: $.token
```

Useful keys:

- `query`, `path`, `json`, `files` - request inputs. `${variable}` is interpolated.
- `expect.status` / `expect.schema` / `expect.fields` / `expect.nonempty` / `expect.min_items`. `expect.status` also takes a list, for operations that document more than one success status, such as `status: [200, 201]`.
- A `GET` that expects success and returns 404 is retried for a few seconds, because a just-created user can lag on the access-user read endpoints.
- `capture` - JSON paths (`$.user_id` or a list of fallbacks) stored for later tests
- `skip_if_missing` - skip when a captured value is absent (for example no doors in the org)
- `destructive` - skipped unless `--include-destructive`
- `optional` - failures become skips (used for face-unlock quality checks)

Built-in variables include `run_id`, `unix_now`, `test_external_id`, `entry_code`, `card_number`, `license_plate`, and `mfa_code`.

List what the spec and suites know about:

```bash
uv run verkada-api-tester list-endpoints
uv run verkada-api-tester list-suites
```

The OpenAPI document is vendored at `specs/openapi.json` (fetched from `https://api.verkada.com/admin/openapi/openapi.json`).

## Seed a large org, then retest

After the suites pass on an empty-ish org, you can create 1,000 random Access users (every Core create-user field populated) with [pykada](https://pypi.org/project/pykada/1.1.3/):

```bash
uv sync --extra seed --group dev
uv run verkada-api-tester seed-users --count 1000
uv run verkada-api-tester run --suite core --suite access
```

Users are tagged with external IDs like `vatest-bulk-<timestamp>-0001` so they are easy to find later. Creation is throttled to stay under the 300 requests/minute org limit.

## Regions

| `--region` | Base URL |
|---|---|
| `us` (default) | `https://api.verkada.com` |
| `us-oh` | `https://api.oh.verkada.com` |
| `eu` | `https://api.eu.verkada.com` |
| `au` | `https://api.au.verkada.com` |
| `gov` | `https://api.verkadagov.com` |

If `--region` and `--base-url` are omitted, the CLI probes commercial and GovCloud token endpoints until the key is accepted.
