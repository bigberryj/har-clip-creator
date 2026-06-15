# har-clip-creator

> Turn HAR captures into reusable, opinionated CLIs.

A Python tool that ingests a HAR (HTTP Archive) file — either one you captured in
the browser DevTools or one produced by `mitmdump` — and emits a standalone,
installable Python CLI package. Each discovered endpoint becomes a subcommand
with the right method, headers, query params, and request body shape.

Built because the legitimate need is real (lots of services have hidden or
undocumented APIs you can only see in DevTools traffic) and the existing
"AI-generated CLI" projects (`mvanhorn/cli-printing-press`,
`mvanhorn/printing-press-library`) are not trustworthy. This tool does
the extraction with deterministic code, not LLM guesswork.

## Install

```bash
# Recommended: use a venv
python3 -m venv .venv && source .venv/bin/activate
pip install -e .

# Or just run directly without installing
python3 -m har_clip_creator.cli path/to/capture.har --out ./my-cli
```

## Usage

### From a HAR file you already captured

```bash
# 1. Capture a HAR in your browser (Chrome DevTools → Network → "Save all as HAR with content")
# 2. Run the tool on it
har-clip path/to/capture.har --out ./clis/my-service --name my-service

# 3. Use the generated CLI
cd ./clis/my-service
pip install -e .
my-service --help
my-service users list
my-service users get --id 12345
```

### Live capture with mitmproxy

```bash
# 1. Start mitmproxy in record mode
mitmdump -w capture.flow

# 2. Configure your client to use the mitmproxy proxy (or import the CA cert for HTTPS)
# 3. Do the work in your browser / app — every request is recorded
# 4. Convert the .flow file to HAR
har-clip capture.flow --out ./clis/my-service
```

## What it generates

A clean Python package with:

- **One subcommand per unique endpoint** — `users list`, `users get`, `orders create`, etc.
- **Typed arguments** for path params, query params, headers, and request bodies
- **Authentication** picked up from the HAR (Bearer, Basic, Cookie) and exposed as `--token` or env var
- **JSON parsing and pretty output** by default, with `--raw` for the raw response
- **Sensible error handling** — non-2xx responses are printed with the body, exit code reflects the HTTP status
- **`pyproject.toml`** — `pip install -e .` and it's a real CLI
- **`README.md`** with the discovered endpoints and example usage
- **Tests** — generated for each subcommand with mocked responses

## What it does NOT do

- Does not call any LLM. Endpoint extraction is deterministic regex/JSON path matching, not AI guesswork.
- Does not require `~/.local/bin` write access or any non-standard install location.
- Does not bundle `mitmproxy` as a dependency — install it separately if you want live capture (`pip install mitmproxy`).
- Does not handle WebSocket frames, gRPC streams, or anything that doesn't show up as a normal HTTP request/response in a HAR.

## How endpoint deduplication works

HAR captures are noisy — the same endpoint shows up many times with slightly
different paths, query strings, and body shapes. We collapse to one CLI
subcommand per unique `METHOD + URL-template`:

- Path parameters are inferred from numeric segments (`/users/12345` → `users get --id INT`)
- UUIDs are detected and parameterized
- Query strings are kept as flags (sorted alphabetically)
- Duplicate requests with different bodies are merged into one subcommand with the body as a JSON file argument

The dedup is conservative: when in doubt, we keep two subcommands rather than collapsing into one. You can review `endpoints.json` in the output and prune before publishing.

## Development

```bash
git clone https://github.com/bigberryj/har-clip-creator
cd har-clip-creator
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Run the test suite
pytest

# Lint
ruff check src/
```

## License

MIT — see [LICENSE](LICENSE).
