# Verkada API tester

Functional tests for the Verkada public API. Tests are YAML files. Each test names an endpoint from the OpenAPI spec. The runner calls the endpoint with your API key. It checks the status code, the response schema, and the fields the spec documents.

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

Offline unit tests. No API key needed:

```bash
uv run pytest
```

Live API tests. These run the same suites as the CLI:

```bash
uv run pytest -m live
```

## Suites

| Suite | Endpoints |
|---|---|
| `core` | `POST /token`, Core user CRUD, audit logs |
| `access` | Access users, groups, credentials, doors, access levels, exception calendars, scenarios, access events, profile photos |

Door unlock, scenario activate, Pass invite, and face-unlock invite are marked `destructive`. The runner skips them unless you pass `--include-destructive`.

Write tests create a user, group, and calendar named `vatest-*`. The runner deletes them at the end of the run.

## Write a suite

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

Keys:

- `query`, `path`, `json`, `files`: request inputs. `${variable}` is replaced before the call.
- `expect.status`, `expect.schema`, `expect.fields`, `expect.nonempty`, `expect.min_items`: what the response must match. `expect.status` also takes a list, for operations that document more than one success status, such as `status: [200, 201]`.
- `capture`: JSON paths (`$.user_id`, or a list of fallbacks) saved for later tests.
- `skip_if_missing`: skip the test when a captured value is absent, for example when the org has no doors.
- `destructive`: the runner skips the test unless you pass `--include-destructive`.
- `optional`: a failure counts as a skip. The face-unlock quality checks use this.

A `GET` that should succeed and returns 404 is retried for a few seconds. A user created in one test can take a few seconds to appear on the access-user read endpoints.

Built-in variables: `run_id`, `unix_now`, `test_external_id`, `entry_code`, `card_number`, `license_plate`, `mfa_code`.

List the endpoints and suites the spec and the YAML files define:

```bash
uv run verkada-api-tester list-endpoints
uv run verkada-api-tester list-suites
```

The OpenAPI spec is vendored at `specs/openapi.json`. It came from `https://api.verkada.com/admin/openapi/openapi.json`.

## Seed an org

The seed command creates random Access users with every Core create-user field populated. It uses [pykada](https://pypi.org/project/pykada/1.1.3/). Run the suites again after seeding to test against a populated org.

```bash
uv sync --extra seed --group dev
uv run verkada-api-tester seed-users --count 1000
uv run verkada-api-tester run --suite core --suite access
```

External IDs look like `vatest-bulk-<timestamp>-0001`, so seeded users are easy to find later. Creation is throttled to stay under the org limit of 300 requests per minute.

## Regions

| `--region` | Base URL |
|---|---|
| `us` (default) | `https://api.verkada.com` |
| `us-oh` | `https://api.oh.verkada.com` |
| `eu` | `https://api.eu.verkada.com` |
| `au` | `https://api.au.verkada.com` |
| `gov` | `https://api.verkadagov.com` |

With no `--region` and no `--base-url`, the CLI probes the commercial and GovCloud token endpoints until the key is accepted.
