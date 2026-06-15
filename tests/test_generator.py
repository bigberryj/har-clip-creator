"""Tests for the package generator."""

import json
from pathlib import Path

from har_clip_creator.generator import GeneratorOptions, generate_package
from har_clip_creator.har_parser import parse_har

from .fixtures import SAMPLE_HAR


def test_generate_package_creates_pyproject(tmp_path: Path) -> None:
    har_path = tmp_path / "sample.har"
    har_path.write_text(json.dumps(SAMPLE_HAR))
    endpoints = parse_har(har_path)

    opts = GeneratorOptions(
        name="my_service",
        display_name="my-service",
        base_url="https://api.example.com",
        description="Test generated CLI",
    )
    out_dir = tmp_path / "out"
    generate_package(endpoints, opts, out_dir)

    pkg_dir = out_dir / "my_service"
    assert pkg_dir.exists()
    assert (pkg_dir / "pyproject.toml").exists()
    assert (pkg_dir / "README.md").exists()
    assert (pkg_dir / "endpoints.json").exists()
    assert (pkg_dir / "src" / "my_service" / "__init__.py").exists()
    assert (pkg_dir / "src" / "my_service" / "cli.py").exists()

    # pyproject should be valid TOML-ish (basic check)
    pyproject = (pkg_dir / "pyproject.toml").read_text()
    assert 'name = "my_service"' in pyproject
    assert 'my-service = "my_service.cli:main"' in pyproject

    # Generated cli.py should be syntactically valid Python
    cli_source = (pkg_dir / "src" / "my_service" / "cli.py").read_text()
    compile(cli_source, "<generated>", "exec")

    # endpoints.json should have all 3
    endpoints_data = json.loads((pkg_dir / "endpoints.json").read_text())
    assert len(endpoints_data) == 3


def test_generated_cli_uses_correct_subcommand_names(tmp_path: Path) -> None:
    har_path = tmp_path / "sample.har"
    har_path.write_text(json.dumps(SAMPLE_HAR))
    endpoints = parse_har(har_path)

    opts = GeneratorOptions(
        name="my_service",
        display_name="my-service",
        base_url="https://api.example.com",
    )
    out_dir = tmp_path / "out"
    generate_package(endpoints, opts, out_dir)

    cli_source = (out_dir / "my_service" / "src" / "my_service" / "cli.py").read_text()

    # We should have a `users` group with list/get/create subcommands
    assert "def users" in cli_source or "name='users'" in cli_source
    assert "list_users" in cli_source  # GET /v1/users
    assert "get_users" in cli_source  # GET /v1/users/{user_id}
    assert "create_users" in cli_source  # POST /v1/users

    # The path with the templated id should be referenced
    assert "/v1/users/{user_id}" in cli_source

    # Body file support for POST
    assert "body_file" in cli_source


def test_pyproject_handles_special_chars_in_description(tmp_path: Path) -> None:
    """Make sure we don't break the TOML when the description has quotes."""
    har_path = tmp_path / "sample.har"
    har_path.write_text(json.dumps(SAMPLE_HAR))
    endpoints = parse_har(har_path)

    opts = GeneratorOptions(
        name="my_service",
        display_name="my-service",
        base_url="https://api.example.com",
        description='Has "quotes" and an apostrophe\'s test',  # noqa: Q003
    )
    out_dir = tmp_path / "out"
    # This should not raise
    generate_package(endpoints, opts, out_dir)
    assert (out_dir / "my_service" / "pyproject.toml").exists()
