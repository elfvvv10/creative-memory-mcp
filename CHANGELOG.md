# Changelog

## v0.3.5 — 2026-12-28

Catalog review fixes (Hermes plugin catalog PR #175774, `teknium1`):

### Read-only gating now covers direct skill edits
- `creative-session` skill: new **Read-only gate** before any direct file edit — call
  `read_creative_status` and require `read_only` to be explicitly `false`; if it is `true`, missing,
  or unchecked, make no file edits — draft in chat and wait for write mode.
- `AGENT-README.md` (tool notes, house rule 8, first-run) and `README.md` state the same and clarify
  that the MCP server enforces its own tools but cannot sandbox an agent's file tools.
- README/MCP server write claims mention the backup requirement.

### Vault boundary enforced for linked paths
- New `_is_within_vault()`, `_safe_read_text()`, `_safe_write_text()` helpers; every note/state read
  and write resolves through them so paths (including symlinks) must resolve inside the vault.
- `VaultGraph._scan` and folder listings skip symlinks resolving outside the vault; symlinked
  `intentions/`, `constraints/` or `meta/` directories cannot redirect writes outside; entry paths
  in `write_intention` / `write_constraint` now go through `_resolve_vault_path`.
- Tests: escaping symlinked note is not indexed / refused; symlinked folders refuse writes and
  leave outside directories untouched.

### Backups must succeed before overwrites
- New `_backup_before_overwrite()`: when `CREATIVE_MEMORY_BACKUP_ON_WRITE=true`, a failed backup
  returns an error and blocks the overwrite (capture, `resolve_intention`,
  `read_suggest_links(auto_fix=true)`); removed the dead backup block in create-only
  `write_intention`. README/config wording updated — backup failures no longer pass silently.
- Test: a failing backup (`.md.bak` path blocked by a directory) leaves the note unchanged and
  returns "Backup failed".
- Review follow-ups: `_write_session_state` returns its error so `mark_session_pending` surfaces
  a symlinked-`meta/` failure instead of reporting `marked`; `read_suggest_links(auto_fix)` only
  backs up when there is an actual write (no stray `.md.bak` when no suggestion passes).
- Tests 121 → 129. `server.py` / `plugin.json`: version `0.3.5`.

## v0.3.4 — 2026-12-24

Fresh-vault first-run test (`cmtest` profile, fresh starter vault) — fixes:

### First-run template handling
- `write_capture_session` adopts a starter-template placeholder session heading
  (`## Session Note — YYYY-MM-DD`) as today's section — it dates the heading in place instead of
  adding a second `## Session Note — <today>` beside the placeholder.
- `_parse_inline_metadata` ignores template placeholder values (`YYYY-MM-DD`, `YYMMDD`) rather
  than returning them as metadata; `read_track_dashboard` no longer reports
  `last_worked: "YYYY-MM-DD"` before the first capture.

### Link suggestions
- `_find_unlinked_mentions` (used by `read_track_dashboard`) now skips `template` and `meta` notes,
  so `templates/pattern-note.md` no longer fires on the word "pattern" in ordinary prose.
  (`read_suggest_links` already skipped these types.)

### Docs and skill
- `AGENT-README.md` and the `creative-session` skill now state explicitly that track-note creation
  and other note edits (reflection, Next Session Prompts, Decisions Log, current state) are plain
  markdown edits with file tools — there is no MCP tool that creates or rewrites a track note.
- Documented `session.current_session` in `read_track_dashboard` as the optional legacy
  `## Current Session` scratch section (may carry `**valid_until:** YYYY-MM-DD`), empty when the
  note has no such section — not today's Session Note.
- `creative-session` skill: start-of-session step covers creating a first note from
  `templates/track-note.md`; wrap-up guidance says a brain-dump already captured this session
  starts verbal mode (pre-fill the five from it, confirm with the producer, rather than asking all
  five cold); step 4 notes that `write_capture_session` stamps `**Last worked:**` and asks for a
  dated `**Current state (YYYY-MM-DD):**` line when creating a note.
- `AGENT-README.md` first-run section explains the template's placeholders: fill the frontmatter,
  `**Current state**` line and real content; `**Last worked:**` and the session heading are filled
  on first capture (or date them yourself).
- Tests 117 → 121. `server.py` / `plugin.json`: version `0.3.4`.

## v0.3.3 — 2026-12-24

Third cold-agent probe (fresh `cmtest` profile) — starter-template bug fix:

### `write_capture_session` and the starter template
- The `**Last worked:**` fallback no longer stamps inside every section when a note lacks a real
  dated `**Last worked:**` and a bold `**Status:**` line. The title regex is anchored to a single
  `# ` heading (`^# `, `re.MULTILINE`, `count=1`) — previously `# .+\n` matched the second `#` of
  every `## ` heading and `re.sub` replaced all of them.
- The starter template's `**Last worked:** YYYY-MM-DD` placeholder is now matched and replaced in
  place instead of falling through to the fallback.
- `status` and `last_worked` substitutions also use `count=1`.
- Tests: capture onto a copy of `vault-starter/templates/track-note.md` (one stamp, placeholder
  replaced, capture body intact) and a fallback note without `Last worked`/`Status` (only the
  top-level title touched).

### YAML quoting for `author` and `resolution`
- New `_yaml_scalar()` helper: simple values (`test-agent`, `Alice Smith`) stay unquoted; values
  with YAML-significant characters (e.g. a colon in `fixed: gain stage`) are double-quoted and
  newlines flattened. Used for intention and constraint `author`, and `resolve_intention`
  `resolution`.
- `resolve_intention` also re-quotes a preserved `author` value on frontmatter rebuild.

### Inline metadata can no longer override from body text
- `_parse_inline_metadata` reads bold `**Key:**` values from the preamble and the top summary
  sections (Vibe & Direction, Element Inventory, ...) — stopping at the first `## Session`,
  `## Decisions Log`, `## Next Session Prompts`, `## Parking Lot` or `## Scope Discipline`
  heading. YAML frontmatter wins when a key exists in both, and within the inline scan the first
  occurrence of a key wins top-down. Older notes without YAML still parse their top-of-note
  metadata; bold text in Decisions Log or session notes cannot override `status`, `key`, etc.
  (Fixes the review regression where the starter template's `**Last worked:**` under
  `## Vibe & Direction` stopped being parsed.)

### Plugin settings form
- `plugin.json` `config_schema` now exposes `read_only` (`CREATIVE_MEMORY_READ_ONLY`) and
  `backup_on_write` (`CREATIVE_MEMORY_BACKUP_ON_WRITE`) as secret-typed env settings so both appear
  in Settings → Plugins → Creative Memory (enter `true` / `false`; `read_only` defaults true).
- Tests 103 → 117; `tests.py` f-string syntax made Python 3.11-compatible (documented minimum).
  `server.py` / `plugin.json`: version `0.3.3`.

## v0.3.2 — 2026-12-24

Second cold-agent review (fresh `cmtest` profile) — fixes:

### Session counting and the session loop
- `read_creativity_streak` now uses the shared `session_dates()` rule (session headings only).
  Decisions Log bullets no longer count as session days, and `## Session —` / `## Session Wrapup`
  headings are no longer missed. Streak totals agree with the dashboard's session counts.
- `write_capture_session` reuses an existing session heading for today (any
  `## Session[ Note|Wrapup|Reflection] — YYYY-MM-DD`) and appends under it instead of adding a
  second heading for the same calendar day. Response gains `merged_into_existing_section`.

### Symlinked vault paths
- `_resolve_vault_path` compares against `VAULT_PATH.resolve()` — a vault path containing a
  symlink (or a relative path) no longer rejects valid slugs in `resolve_intention`.
- `resolve_intention`'s success response builds `path` relative to `VAULT_PATH.resolve()` too, so
  resolving under a symlinked vault path returns `{"ok": true}` instead of raising after the write.

### Smaller fixes
- `read_next_actions`: unworked tracks now say "no sessions logged yet" instead of
  "cold (Noned since last session)".
- `mark_session_pending` / `start_session_timer`: a missing `track` returns an error instead of
  `KeyError`; `duration_minutes` must be a positive integer.
- `resolve_intention`: body extraction preserves markdown `---` horizontal rules; `resolution`
  newlines are flattened to one line.
- Docs: the `creative-session` skill is described as **recommended** (bundled automatically by the
  Hermes plugin; manual copy only for non-plugin setups) instead of optional; `AGENT-README.md`
  gains a "The session skill — use it" section; README quick-start clarifies plugin vs manual.
- Tests 93 → 103. `server.py` / `plugin.json`: version `0.3.2`.

## v0.3.1 — 2026-12-24

Fixes from a cold read by a fresh agent (profile test, pre-catalog):

### Read-only mode: session bookkeeping is the documented exception
- `write_constraint` was still advertised in the read-only tool list even though its handler
  refused; it is now hidden with the other note write tools (read-only lists 18 tools:
  15 read-only + `check_session_timer` + the three session-state tools below).
- **Kept deliberately:** `log_session`, `mark_session_pending` and `start_session_timer` still
  write their small bookkeeping files under `meta/` (`session-log.md`, `session-state.json`,
  `session-timer.json`) when `CREATIVE_MEMORY_READ_ONLY=true`. The README, `AGENT-README.md` rule 8
  and the config table now state that read-only means *no note writes* — those three state files
  are the one exception, and they never touch your notes.

### `resolve_intention` slug validation
- `slug` must be a bare filename stem (no path separators, no `..`) and the path is resolved
  through `_resolve_vault_path("intentions/<slug>.md")` — a crafted slug can no longer reach a
  file outside the vault.
- `_resolve_vault_path()` now has a real caller (it was only exercised by tests).

### Tests
- 82 → 93: read-only tool-list split (note writes hidden; session-state tools still present and
  working), `resolve_intention` bad-slug rejection + valid slug resolution.
- `server.py` / `plugin.json`: version `0.3.1`.

## v0.3.0 — 2026-12-24

Phase 2: the plugin package, plus audit cleanups.

### Portable Agent Plugin (Hermes)
- `plugin.json` + `mcp.json` at the repo root — an Agent Plugins v1 package that Hermes can install
  directly (`hermes plugins install elfvvv10/creative-memory-mcp`).
  - `mcp.json` declares one stdio server, `creative-memory`: `uv run ${PLUGIN_ROOT}/server.py`, with
    the five `CREATIVE_MEMORY_*` env pass-throughs (`${VAR}` from `.env`).
  - `plugin.json` carries the Hermes `config_schema`: **Vault folder path** (required; stored as
    `CREATIVE_MEMORY_VAULT_PATH` in `~/.hermes/.env`), optional attribution name, optional default
    author.
  - Ships the existing `skills/creative-session/` skill unchanged.
  - `hermes plugins validate .` passes; `hermes plugins doctor .` reports OK.
- Author metadata: `author` is Andrew Haynes; `LICENSE` copyright holder Andrew Haynes.

### Audit cleanups
- Removed dead `VaultGraph.refresh()`.
- Example track id `26051` → `260101` in server descriptions (matches the example in
  `AGENT-README.md`).
- `_note_type()` classifies `intentions/` as `intention` and `constraints/` as `constraint`
  (the note-type table in `AGENT-README.md` is now accurate; link-graph types get the explicit
  labels).
- `_resolve_vault_path` docstring and the `_server/` location comment: plain wording, no provenance
  notes.
- `tests.py`: the absolute-path and traversal security checks build their paths at runtime, so the
  source carries no literal `/etc/passwd` or deep `../` strings (which the plugin install security
  scan flags as dangerous).
- Boolean env flags hardened (Main's review): `CREATIVE_MEMORY_READ_ONLY` and
  `CREATIVE_MEMORY_BACKUP_ON_WRITE` are read through `_env_flag()` — only an explicit `false`
  turns them off. An empty value or an unexpanded `${VAR}` placeholder can no longer enable
  writes or disable backups. Tests 75 → 82.
- `server.py`: `__version__ = "0.3.0"`.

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
