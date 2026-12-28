"""Command-line entry point."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import click

from verkada_api_tester.client import VerkadaClient, discover_target
from verkada_api_tester.config import REGIONS, resolve_target
from verkada_api_tester.runner import RunReport, SuiteRunner
from verkada_api_tester.spec import OpenApiSpec
from verkada_api_tester.suite import assert_suite_matches_spec, load_suites


def _load_dotenv() -> None:
    env_path = Path.cwd() / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        os.environ.setdefault(key, value)


@click.group()
def main() -> None:
    """Declarative tests for the Verkada public API."""
    _load_dotenv()


@main.command("list-endpoints")
@click.option("--spec", "spec_path", type=click.Path(path_type=Path), default=None)
@click.option("--tag", "tags", multiple=True, help="Filter by OpenAPI tag")
def list_endpoints(spec_path: Path | None, tags: tuple[str, ...]) -> None:
    spec = OpenApiSpec.load(spec_path)
    operations = spec.operations.values()
    if tags:
        wanted = {tag.lower() for tag in tags}
        operations = [op for op in operations if any(tag.lower() in wanted for tag in op.tags)]
    for op in sorted(operations, key=lambda item: (item.path, item.method)):
        tag = ",".join(op.tags) or "-"
        click.echo(f"{op.method:6} {op.path:70} {op.operation_id:40} {tag}")


@main.command("list-suites")
@click.option("--suites-dir", type=click.Path(path_type=Path), default=None)
def list_suites(suites_dir: Path | None) -> None:
    spec = OpenApiSpec.load()
    for suite in load_suites(suites_dir=suites_dir):
        assert_suite_matches_spec(suite, spec)
        click.echo(f"{suite.name}: {len(suite.tests)} tests - {suite.description}")
        for test in suite.tests:
            flags = []
            if test.destructive:
                flags.append("destructive")
            if test.cleanup:
                flags.append("cleanup")
            suffix = f" [{', '.join(flags)}]" if flags else ""
            click.echo(f"  {test.id:40} {test.operation_id}{suffix}")


@main.command("run")
@click.option("--api-key", envvar="VERKADA_API_KEY", required=True)
@click.option("--region", envvar="VERKADA_REGION", default=None, type=click.Choice(sorted(REGIONS)))
@click.option("--base-url", envvar="VERKADA_BASE_URL", default=None)
@click.option("--suite", "suite_names", multiple=True, help="Suite name or path. Repeatable.")
@click.option("--include-destructive", is_flag=True, default=False)
@click.option("--skip-cleanup", is_flag=True, default=False)
@click.option("--json-report", type=click.Path(path_type=Path), default=None)
def run_suites(
    api_key: str,
    region: str | None,
    base_url: str | None,
    suite_names: tuple[str, ...],
    include_destructive: bool,
    skip_cleanup: bool,
    json_report: Path | None,
) -> None:
    spec = OpenApiSpec.load()
    names = list(suite_names) or None
    suites = load_suites(names)
    for suite in suites:
        assert_suite_matches_spec(suite, spec)

    if region or base_url:
        target = resolve_target(region=region, base_url=base_url)
    else:
        click.echo("Discovering API region from the key...")
        target = discover_target(api_key)
    click.echo(f"Target: {target.base_url} ({target.region})")
    click.echo(f"Suites: {', '.join(suite.name for suite in suites)}")

    with VerkadaClient(api_key, target=target) as client:
        runner = SuiteRunner(
            client,
            spec,
            include_destructive=include_destructive,
            include_cleanup=not skip_cleanup,
        )
        report = runner.run(suites)

    _print_report(report)
    if json_report:
        json_report.write_text(json.dumps(_report_dict(report), indent=2))
        click.echo(f"Wrote {json_report}")
    sys.exit(0 if report.ok else 1)


def _print_report(report: RunReport) -> None:
    click.echo("")
    for result in report.results:
        marker = {"passed": "PASS", "failed": "FAIL", "skipped": "SKIP"}[result.status]
        extra = f" HTTP {result.http_status}" if result.http_status else ""
        click.echo(f"[{marker}] {result.suite}/{result.test_id} {result.method} {result.path}{extra}")
        if result.message:
            click.echo(f"       {result.message}")
    click.echo("")
    click.echo(
        f"{report.passed} passed, {report.failed} failed, {report.skipped} skipped"
    )


def _report_dict(report: RunReport) -> dict[str, object]:
    return {
        "target": report.target,
        "passed": report.passed,
        "failed": report.failed,
        "skipped": report.skipped,
        "results": [
            {
                "suite": result.suite,
                "id": result.test_id,
                "operation_id": result.operation_id,
                "method": result.method,
                "path": result.path,
                "status": result.status,
                "http_status": result.http_status,
                "elapsed_ms": result.elapsed_ms,
                "message": result.message,
            }
            for result in report.results
        ],
    }


@main.command("seed-users")
@click.option("--api-key", envvar="VERKADA_API_KEY", required=True)
@click.option("--region", envvar="VERKADA_REGION", default=None, type=click.Choice(sorted(REGIONS)))
@click.option("--base-url", envvar="VERKADA_BASE_URL", default=None)
@click.option("--count", default=1000, show_default=True)
@click.option("--prefix", default="vatest-bulk", show_default=True)
@click.option("--output", type=click.Path(path_type=Path), default=Path("seed-output/users.json"))
def seed_users(
    api_key: str,
    region: str | None,
    base_url: str | None,
    count: int,
    prefix: str,
    output: Path,
) -> None:
    from verkada_api_tester.seed import seed_access_users

    if region or base_url:
        target = resolve_target(region=region, base_url=base_url)
    else:
        click.echo("Discovering API region from the key...")
        target = discover_target(api_key)
    click.echo(f"Target: {target.base_url} ({target.region})")
    created = seed_access_users(
        api_key,
        count=count,
        prefix=prefix,
        target=target,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(created, indent=2))
    click.echo(f"Created {len(created)} users. Wrote {output}")
