"""Parse HAR files into structured endpoint records.

A HAR file is JSON with a top-level `log` object containing an `entries` array.
Each entry represents one HTTP request/response pair. We extract the fields
needed to generate a CLI:

- method
- url (with the path templated — numeric/UUID segments become {id} placeholders)
- query parameters
- request headers (filtered — we don't want every Cookie or User-Agent in the CLI)
- request body (if present, treated as JSON for the body schema)
- response status (used to pick the right success/error handling)
- response content-type (used to pick the right body parsing for tests)

The dedup logic is conservative: when in doubt, we keep two subcommands
rather than collapsing into one. The user can prune `endpoints.json` before
publishing.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# A segment is "parameterizable" if it looks like an ID.
# We don't want to template "users" or "api" — those are path nouns.
#   - Pure digits: "12345" -> param
#   - UUID with hyphens: "550e8400-e29b-41d4-a716-446655440000" -> param
#   - Long enough mixed/dashed ID-like segment: "abc-uuid-1234" (>=12 chars,
#     no obvious word structure) -> param
#   - Already a placeholder: "{user_id}" -> kept as-is
def _is_id_like(segment: str) -> bool:
    if segment.startswith("{") and segment.endswith("}"):
        return True
    if segment.isdigit():
        return True
    # UUID pattern: 8-4-4-4-12 hex chars
    uuid_re = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
    if uuid_re.match(segment):
        return True
    # Long mixed/dashed ID-like: no obvious word structure
    # Rule: >= 12 chars, contains at least one digit OR at least 2 dashes
    # (separators). This catches "abc-uuid-1234" and "550e8400-e29b" but
    # not real words like "internationalization" or "configuration".
    if len(segment) >= 12:
        if any(c.isdigit() for c in segment) or segment.count("-") >= 2:
            # Heuristic: reject if the segment is mostly lowercase letters
            # without a digit and without enough dashes (i.e. probably a word)
            letter_count = sum(1 for c in segment if c.isalpha())
            digit_count = sum(1 for c in segment if c.isdigit())
            dash_count = segment.count("-")
            # If it's mostly letters with no digits and only 1 dash, it's a word
            if letter_count > 0 and digit_count == 0 and dash_count < 2:
                return False
            return True
    return False


_ID_SEGMENT_RE = re.compile(r"^$")  # placeholder, real check is _is_id_like()

# Headers we always pass through to the generated CLI (auth-related).
# Everything else is filtered out — the CLI shouldn't expose User-Agent or
# Accept-Encoding switches by default.
_PASS_THROUGH_HEADERS = frozenset(
    {
        "authorization",
        "x-api-key",
        "x-auth-token",
        "x-csrf-token",
        "x-requested-with",
        "cookie",
    }
)


@dataclass
class Endpoint:
    """One deduplicated API endpoint, ready to emit as a CLI subcommand."""

    method: str
    path_template: str  # e.g. "/users/{id}/orders"
    path_params: list[str]  # e.g. ["id"]
    query_params: list[str]  # sorted, unique
    headers: dict[str, str]  # filtered — auth only
    has_json_body: bool
    body_schema: dict[str, Any] | None  # rough JSON Schema from the first seen body
    response_status: int  # the most common non-error status
    response_content_type: str  # e.g. "application/json"
    example_request_body: str | None  # verbatim from the first seen request
    example_response_body: str | None  # verbatim from the first seen response
    request_count: int = 0  # how many HAR entries collapsed into this endpoint

    @property
    def cli_name(self) -> str:
        """Best-effort CLI command name: lowercase first segment of the path."""
        # e.g. "/users/{id}/orders" -> "users", "/api/v1/things" -> "things"
        parts = [p for p in self.path_template.split("/") if p and not p.startswith("{")]
        if not parts:
            return "root"
        # Prefer the last path noun over the prefix — /api/v1/things is "things", not "api"
        # Filter out common API prefixes
        skip = {"api", "v1", "v2", "v3", "rest"}
        meaningful = [p for p in parts if p.lower() not in skip]
        if meaningful:
            return meaningful[-1].lower().replace("-", "_")
        return parts[-1].lower().replace("-", "_")

    @property
    def subcommand(self) -> str:
        """e.g. 'users get', 'orders list'."""
        # Best-effort action from the HTTP method
        action_map = {
            "GET": "get" if "{" in self.path_template else "list",
            "POST": "create",
            "PUT": "update",
            "PATCH": "patch",
            "DELETE": "delete",
        }
        return f"{self.cli_name} {action_map.get(self.method, self.method.lower())}"


def _templatize_path(path: str) -> tuple[str, list[str]]:
    """Replace ID-like segments in a URL path with {name} placeholders.

    Returns (templated_path, list_of_param_names).

    Only templatizes segments that look like IDs (pure digits, UUIDs, etc.).
    Path nouns like "users" or "orders" are left alone.
    """
    parts = path.split("/")
    params: list[str] = []
    new_parts: list[str] = []
    for i, part in enumerate(parts):
        if not part:
            new_parts.append(part)
            continue
        if _is_id_like(part):
            # Use the previous path noun as the param name if possible
            # e.g. /users/12345 -> /users/{user_id}
            #      /orders/abc-uuid/items/789 -> /orders/{order_id}/items/{item_id}
            prev = next((p for p in reversed(new_parts) if p and not p.startswith("{")), None)
            if prev and not prev.startswith("{"):
                # Singularize crudely: drop trailing 's' if present
                base = prev[:-1] if prev.endswith("s") else prev
                param_name = f"{base}_id"
            else:
                param_name = "id"
            params.append(param_name)
            new_parts.append("{" + param_name + "}")
        else:
            new_parts.append(part)
    return "/".join(new_parts), params


def _dedup_key(method: str, path_template: str, query_keys: frozenset[str]) -> str:
    """Stable key for grouping requests to the same endpoint."""
    return f"{method} {path_template} ?{'&'.join(sorted(query_keys))}"


def _extract_query_keys(url: str) -> frozenset[str]:
    """Return the set of query parameter names from a URL (values ignored)."""
    from urllib.parse import parse_qs, urlparse

    parsed = urlparse(url)
    return frozenset(parse_qs(parsed.query).keys())


def _parse_json_body(body_text: str) -> tuple[bool, dict[str, Any] | None]:
    """Try to parse a body as JSON. Return (is_json, schema_or_None).

    The schema is a rough "all keys seen" dict — string for each seen key.
    Not a real JSON Schema; just enough for the user to know what fields
    the endpoint expects.
    """
    if not body_text:
        return False, None
    try:
        data = json.loads(body_text)
    except (json.JSONDecodeError, ValueError):
        return False, None
    if not isinstance(data, dict):
        return True, None
    schema: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, str):
            schema[key] = "string"
        elif isinstance(value, bool):
            schema[key] = "boolean"
        elif isinstance(value, int):
            schema[key] = "integer"
        elif isinstance(value, float):
            schema[key] = "number"
        elif isinstance(value, list):
            schema[key] = "array"
        elif isinstance(value, dict):
            schema[key] = "object"
        else:
            schema[key] = "any"
    return True, schema


def parse_har(har_path: Path) -> list[Endpoint]:
    """Parse a HAR file and return deduplicated endpoints."""
    raw = json.loads(har_path.read_text())
    entries = raw.get("log", {}).get("entries", [])

    endpoints: dict[str, Endpoint] = {}

    for entry in entries:
        request = entry.get("request", {})
        response = entry.get("response", {})

        method = request.get("method", "GET").upper()
        url = request.get("url", "")
        if not url:
            continue

        from urllib.parse import urlparse

        parsed = urlparse(url)
        path = parsed.path
        path_template, path_params = _templatize_path(path)
        query_keys = _extract_query_keys(url)

        # Filter headers — only keep auth-relevant ones
        raw_headers = request.get("headers", [])
        filtered_headers: dict[str, str] = {}
        for h in raw_headers:
            name = h.get("name", "").lower()
            value = h.get("value", "")
            if name in _PASS_THROUGH_HEADERS and value:
                filtered_headers[name] = value

        # Body
        post_data = request.get("postData", {})
        body_text = post_data.get("text", "")
        is_json, body_schema = _parse_json_body(body_text)

        # Response
        status = response.get("status", 200)
        content_type = ""
        for h in response.get("headers", []):
            if h.get("name", "").lower() == "content-type":
                content_type = h.get("value", "").split(";")[0].strip()
                break

        # Response body (truncated for storage; the user can grab the original HAR for full)
        response_content = response.get("content", {})
        response_body = response_content.get("text", "")
        # JSON responses are often base64-encoded
        if response_content.get("encoding") == "base64" and response_body:
            import base64

            try:
                response_body = base64.b64decode(response_body).decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                response_body = "[binary or non-utf8 response body]"

        # Truncate very large response bodies to keep endpoints.json small
        if len(response_body) > 4000:
            response_body = response_body[:4000] + "\n\n[... truncated ...]"

        key = _dedup_key(method, path_template, query_keys)

        if key in endpoints:
            ep = endpoints[key]
            ep.request_count += 1
            # Merge query keys (new keys may appear on later requests)
            for qk in query_keys:
                if qk not in ep.query_params:
                    ep.query_params.append(qk)
            # If we've never seen a body and this one has one, add it
            if not ep.has_json_body and is_json:
                ep.has_json_body = True
                ep.body_schema = body_schema
                ep.example_request_body = body_text
        else:
            endpoints[key] = Endpoint(
                method=method,
                path_template=path_template,
                path_params=path_params,
                query_params=sorted(query_keys),
                headers=filtered_headers,
                has_json_body=is_json,
                body_schema=body_schema,
                response_status=status,
                response_content_type=content_type,
                example_request_body=body_text or None,
                example_response_body=response_body or None,
                request_count=1,
            )

    return sorted(endpoints.values(), key=lambda e: (e.path_template, e.method))
