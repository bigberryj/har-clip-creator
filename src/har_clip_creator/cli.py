"""CLI entry point for har-clip-creator."""

from __future__ import annotations

import sys
from pathlib import Path

import click

from .generator import GeneratorOptions, generate_package
from .har_parser import parse_har


@click.command()
@click.argument(
    "har_file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
)
@click.option(
    "--out",
    "-o",
    type=click.Path(file_okay=False, path_type=Path),
    default=Path("./out"),
    show_default=True,
    help="Output directory for the generated package.",
)
@click.option(
    "--name",
    "-n",
    required=False,  # only required when actually generating
    help="Package name (e.g. 'my_service'). Must be a valid Python identifier.",
)
@click.option(
    "--display-name",
    default=None,
    help="CLI binary name (defaults to --name with hyphens). E.g. 'my-service'.",
)
@click.option(
    "--base-url",
    required=False,  # only required when actually generating
    help="Base URL of the API. Used to construct full request URLs.",
)
@click.option(
    "--description",
    default="",
    help="Short description for the generated package's pyproject.toml.",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Print the discovered endpoints without writing files.",
)
def main(har_file: Path, out: Path, name: str, display_name: str | None, base_url: str, description: str, dry_run: bool) -> None:
    """Generate a CLI package from a HAR capture file."""
    try:
        endpoints = parse_har(har_file)
    except Exception as e:  # noqa: BLE001
        click.echo(f"Error parsing HAR file: {e}", err=True)
        sys.exit(2)

    if not endpoints:
        click.echo("No endpoints discovered. Check that the HAR file is valid.", err=True)
        sys.exit(1)

    if dry_run:
        click.echo(f"Discovered {len(endpoints)} unique endpoint(s) in {har_file}:")
        for ep in endpoints:
            click.echo(f"  {ep.method:6s} {ep.path_template}  ({ep.request_count} request(s))")
        return

    if not name:
        click.echo("Error: --name is required when generating a package.", err=True)
        sys.exit(2)
    if not base_url:
        click.echo("Error: --base-url is required when generating a package.", err=True)
        sys.exit(2)

    opts = GeneratorOptions(
        name=name,
        display_name=display_name or name.replace("_", "-"),
        base_url=base_url,
        description=description,
    )

    out.mkdir(parents=True, exist_ok=True)
    generate_package(endpoints, opts, out)

    pkg_dir = out / name
    click.echo(f"✓ Generated {len(endpoints)} CLI subcommand(s) in {pkg_dir}/")
    click.echo("")
    click.echo("Next steps:")
    click.echo(f"  cd {pkg_dir}")
    click.echo("  pip install -e .")
    click.echo(f"  {opts.display_name} --help")
    click.echo("")
    click.echo("Review endpoints.json and the generated CLI before publishing.")


if __name__ == "__main__":
    main()
