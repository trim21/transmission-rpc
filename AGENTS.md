# AGENTS.md

Guidance for coding agents working in this repository.

## What this project is

`transmission-rpc` is a thin Python wrapper over the Transmission BitTorrent
client's RPC protocol. It speaks JSON-RPC 2.0 (Transmission 4.1+) and falls
back to the legacy bespoke RPC for older daemons; the same method arguments
serve both transports. Keep it a thin wrapper: one `Client` method per RPC
method, argument/response conversion only, no extra policy or validation that
the daemon does not require.

`master` is the v8 development line (currently `8.0.0aN`). The `7.x` branch
maintains v7; there is no 7.1 release (7.0.12 is the migration bridge). See
`docs/migration-v8.rst` for removed aliases and behaviour changes.

## Setup

Python >= 3.10 is required; develop on 3.10 to match the minimum. Use the
committed `uv.lock`:

```shell
uv sync --locked --extra dev
pre-commit install
```

`task` (Taskfile) wraps the common commands; every task maps to a plain
command in `taskfile.yaml`.

## Commands

- `task lint` — `pre-commit run -a`, then `ty check transmission_rpc` and `pyright .`
- `task test` — `pytest`; integration tests need a running daemon, see below
- `pytest tests/unit` — unit tests only, no daemon required
- `task build:docs` — `sphinx-build -W docs/ dist/`

Prefer `uv run <command>` when the virtualenv is not activated.

## Testing

- `pytest` runs with `-rav -Werror`: warnings fail the suite. Do not silence a
  new warning in config; fix the cause.
- Coverage is gated at 100% (`fail_under = 100`). Any new line of library code
  needs a test, usually a unit test that mocks the HTTP layer via the
  `mock_network` / `success_response` / `legacy_response` fixtures in
  `tests/unit/conftest.py`.
- Tests under `tests/integration` (and the `tr_client` fixture) require
  `TR_PROTOCOL`, `TR_HOST`, `TR_PORT`, `TR_USER`, `TR_PASSWORD` (Taskfile loads
  them from `.env`). The fixture deletes **every torrent and its data** on that
  daemon before and after each test, so only point it at a throwaway daemon.
- `_compat.py` and the two transports (JSON-RPC 2.0 vs legacy) both need
  coverage whenever request/response handling changes.

## Layout

- `transmission_rpc/client.py` — `Client`, HTTP transports, request/response handling.
- `transmission_rpc/session.py`, `torrent.py`, `types.py`, `constants.py`, `error.py` — public models and RPC enums.
- `transmission_rpc/_compat.py` — snake_case ↔ legacy wire field names.
- `transmission_rpc/_compat_table.py` — **auto-generated** from Transmission's
  `libtransmission` sources by `scripts/generate_compat_table.py`; never edit by
  hand, regenerate and commit when upstream field names change.
- `transmission_rpc/_tracker_list.py`, `_unix_socket.py` — focused helpers.
- `docs/` — Sphinx docs (`*.rst`, runnable examples in `docs/examples/`).

## Conventions

- Public API lives in `transmission_rpc/__init__.py`'s `__all__`. The docs use
  autodoc over modules listed in `docs/*.rst`; a new public module needs an entry
  on a docs page, and `sphinx-build -W` treats build warnings as failures.
- Use snake_case at the Python API; keep wire-name translation in `_compat.py`
  and the generated table. String fields the daemon interprets directly (e.g.
  `torrent-add`'s `filename`) are passed through unchanged, not validated.
- Type checking is pyright `strict` over `transmission_rpc/` (tests and docs are
  excluded) plus `ty check`; ruff enforces line length 120, import order, and
  py310 target.
- No new runtime dependencies without a reason; the project deliberately uses
  `urllib3` rather than `requests`.
- Commit messages and PR titles must follow Conventional Commits: PR titles are
  linted, and the release changelog only picks up `feat`, `fix`, and `revert`.

## Releasing

Update `version` in `pyproject.toml`, then run `task bump` (commits and creates
an annotated `vX.Y.Z` tag), and push the tag. `.github/workflows/release.yaml`
builds, publishes to PyPI, then generates the GitHub Release from commits since
the previous tag.
