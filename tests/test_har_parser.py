"""Tests for the HAR parser."""

import json
from pathlib import Path

from har_clip_creator.har_parser import parse_har

from .fixtures import SAMPLE_HAR


def test_parse_sample_har(tmp_path: Path) -> None:
    har_path = tmp_path / "sample.har"
    har_path.write_text(json.dumps(SAMPLE_HAR))

    endpoints = parse_har(har_path)

    # 4 entries should collapse to 3 unique endpoints (the two GET /users?page=N
    # are the same template with different query values — collapsed into one)
    assert len(endpoints) == 3, f"expected 3 endpoints, got {len(endpoints)}: {[e.path_template for e in endpoints]}"

    # First entry: GET /v1/users with query params
    list_users = next(e for e in endpoints if e.method == "GET" and e.path_template == "/v1/users")
    assert "page" in list_users.query_params
    assert list_users.headers.get("authorization") == "Bearer secret123"
    # User-Agent should be filtered out
    assert "user-agent" not in list_users.headers
    assert list_users.request_count == 2  # both /v1/users?page=1 and /v1/users?page=2 collapsed

    # Second: GET /v1/users/{user_id}
    get_user = next(e for e in endpoints if e.path_template == "/v1/users/{user_id}")
    assert get_user.path_params == ["user_id"]
    assert get_user.method == "GET"

    # Third: POST /v1/users
    create_user = next(e for e in endpoints if e.method == "POST" and e.path_template == "/v1/users")
    assert create_user.has_json_body is True
    assert create_user.body_schema == {"name": "string", "email": "string"}
    assert create_user.example_request_body is not None
    assert "Charlie" in create_user.example_request_body


def test_cli_name_strips_api_prefix(tmp_path: Path) -> None:
    """A path like /api/v1/things should give cli_name='things', not 'api'."""
    from har_clip_creator.har_parser import Endpoint

    ep = Endpoint(
        method="GET",
        path_template="/api/v1/things",
        path_params=[],
        query_params=[],
        headers={},
        has_json_body=False,
        body_schema=None,
        response_status=200,
        response_content_type="application/json",
        example_request_body=None,
        example_response_body=None,
    )
    assert ep.cli_name == "things"


def test_path_id_templating_uses_previous_noun() -> None:
    """Path templating should produce user_id, order_id, etc. when possible."""
    from har_clip_creator.har_parser import _templatize_path

    templated, params = _templatize_path("/users/12345")
    assert templated == "/users/{user_id}"
    assert params == ["user_id"]

    templated, params = _templatize_path("/api/v1/orders/abc-uuid-1234/items/789")
    assert templated == "/api/v1/orders/{order_id}/items/{item_id}", f"got {templated}"
    assert params == ["order_id", "item_id"]


def test_query_keys_extraction() -> None:
    from har_clip_creator.har_parser import _extract_query_keys

    assert _extract_query_keys("https://api.example.com/v1/users?page=1&limit=50") == frozenset({"page", "limit"})
    assert _extract_query_keys("https://api.example.com/v1/health") == frozenset()
