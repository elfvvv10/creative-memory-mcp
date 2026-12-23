# Changelog

## v0.2.0 — 2026-12-23

Cleanup and portability pass ahead of plugin packaging.

### Configuration instead of personalisation
- `CREATIVE_MEMORY_ATTRIBUTION` env var — optional name on captured session lines
  (`— <name>, captured via Creative Memory MCP`).
- `CREATIVE_MEMORY_AUTHOR_DEFAULT` env var — default author for new intentions and constraints.
- Neutral defaults; personal values live only in a deployment's MCP config.

### First-run vault
- Startup checks `CREATIVE_MEMORY_VAULT_PATH`: unset and path-missing are reported separately on
  stderr with a non-zero exit (no traceback).
- New `server.py --init-vault <path>` copies `vault-starter/` to a new or empty directory; refuses
  existing non-empty directories and file targets. Never auto-creates a vault.

### Portability
- PEP 723 inline script metadata in `server.py` and `tests.py` — `uv run server.py` and
  `uv run tests.py` work with no venv (`uv` and network needed on first run). `requirements.txt`
  still works for venv installs.
- Dependency pinned to `mcp>=1.0.0,<2`: the server uses the 1.x `Server` API (`list_tools`);
  `mcp` 2.x removed it, so `uv`/pip would have broken on an unbounded `mcp>=1.0.0`.
- Docs: environment variable reference in `README.md`; `uv` and venv forms in `install/`.

### Scope cleanup
- `vault-starter/` now ships `sessions/` (the `read_search_vault` `sessions` scope);
  `AGENT-README.md` lists it with `templates/` and `meta/`.
- Removed four personal-vault folder rules from `_note_type()` (notes in those folders now
  classify as plain notes); inline constraint scanning keeps only the core folders, and link
  suggestions skip only `template`/`meta`.
- Removed stray provenance references from constraint docs/descriptions; plain wording.
- `deployment.md` — maintainer routine (edit in clone → tests → push → deploy → restart),
  single-`session_metrics.py` rule, env checklist.
- `server.py`: `__version__ = "0.2.0"`.

### Tests
- Folded the standalone session-metrics checks into `tests.py` (distinct-date counting,
  `last_worked` derivation, frequency-aware momentum).
- New tests: env attribution and author defaults, `--init-vault` creation and refusals, startup
  refusal messages.
- 75 tests (was 48).

## v0.1.0 — 2026-12-17

First public share: 22-tool Creative Memory MCP server (stdio), `session_metrics.py`, starter
vault, `creative-session` skill, install notes (Hermes, Claude).
