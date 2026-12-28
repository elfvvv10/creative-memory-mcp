# Creative Memory MCP

An MCP server that gives an AI agent a working memory over a folder of markdown notes — built for a music producer's creative process.

The vault is plain markdown (Obsidian-friendly). The server reads it, writes it, and answers questions about it: track notes, session notes, production patterns, references, intentions, constraints. There is no database and no cloud — the vault is the database.

## What it is

- **22 tools** over one MCP server (stdio)
- **Local-first** — every note is a `.md` file in a folder you choose; nothing leaves your machine. Reads and writes are confined to the vault folder: symlinked paths that resolve outside it are skipped or refused.
- **Read-only by default** — note writes through the MCP tools are off until `CREATIVE_MEMORY_READ_ONLY=false`; each note overwrite requires a successful backup to `<name>.md.bak` first (if the backup fails, the write is refused). The bundled `creative-session` skill and `AGENT-README.md` require the same explicit `read_only: false` check before any direct markdown edits with the agent's file tools — if it is true or unknown, the agent drafts only. The one documented exception: the three session-bookkeeping tools (`log_session`, `mark_session_pending`, `start_session_timer`) still write their small state files under `meta/` while read-only, so the session loop works out of the box (those bookkeeping files are not backed up)
- **The conventions are the product** — the tools work with any markdown; the starter vault ships one tested way of organising it

What it is not: it does not listen to audio (it learns from the words, decisions and references recorded in your notes, not from your tracks), not a database, not an app, not multi-user.

## What's in the repo

| Path | What |
|---|---|
| `server.py` | The MCP server — one file, pure Python plus the `mcp` library |
| `session_metrics.py` | Session counting and momentum helpers shared with the server |
| `plugin.json`, `mcp.json` | Portable Agent Plugins v1 package (Hermes plugin): manifest, settings schema and MCP server declaration |
| `tests.py` | 128 unit tests (`uv run tests.py` or `.venv/bin/python tests.py`) |
| `deployment.md` | Notes for anyone maintaining a deployed copy (edit → test → push → deploy → restart) |
| `CHANGELOG.md` | Release notes |
| `vault-starter/` | An empty vault skeleton: folder layout, note templates, one example prompt |
| `skills/creative-session/` | **Recommended** session-loop skill for agents that support skills (Hermes, Claude Code) — start, capture, guided or verbal wrap-up. Bundled and enabled automatically by the Hermes plugin; manual installs copy it |
| `AGENT-README.md` | The guide to hand your agent — conventions, the tools, the house rules. **The most important file.** |
| `install/` | MCP config snippets: `hermes.md`, `claude.md` |
| `README.md` | This file |

## Quick start

```bash
git clone https://github.com/elfvvv10/creative-memory-mcp.git
cd creative-memory-mcp
```

Pick how you want to run it:

**With `uv`** — no venv to manage. `server.py` carries PEP 723 inline metadata, so `uv`
installs `mcp` and runs it (first run needs network):

```bash
uv run server.py --init-vault ~/creative-vault              # creates a starter vault there
CREATIVE_MEMORY_VAULT_PATH=~/creative-vault uv run server.py
```

**With a venv and pip:**

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python server.py --init-vault ~/creative-vault
CREATIVE_MEMORY_VAULT_PATH=~/creative-vault .venv/bin/python server.py
```

`--init-vault` copies `vault-starter/` to a new (or empty) directory and refuses to write into a
directory that already has files in it. To use an existing Obsidian vault instead, skip it and
point `CREATIVE_MEMORY_VAULT_PATH` at that folder.

**Hermes users — install the plugin:** the repo is a portable Agent Plugins v1 package
(`plugin.json` + `mcp.json` + the skill), so one command installs the server and the
**recommended** `creative-session` skill together — no separate skill step:

```bash
hermes plugins install elfvvv10/creative-memory-mcp
```

The skill gives your agent the session routine (start → capture → guided or verbal wrap-up)
alongside the conventions in `AGENT-README.md`. Then set the vault path in Settings → Plugins →
Creative Memory (or `hermes plugins config creative-memory`) and enable the plugin —
`install/hermes.md` walks through it. The manual `config.yaml` path still works too.

Then, for a **manual (non-plugin) setup**, any client:

1. Add the server to your agent's MCP config — see `install/hermes.md` or `install/claude.md` — with `CREATIVE_MEMORY_VAULT_PATH` set to your vault. Both `uv run` and venv command forms are shown there.
2. Ask your agent to **read `AGENT-README.md`** (the file in this repo) and then call `read_creative_status`.
3. **Recommended — install the session skill:** copy `skills/creative-session/` into your agent's skills folder (Hermes manual: `~/.hermes/skills/`; Claude Code: `~/.claude/skills/`). The skill is the session routine (start → capture → wrap-up); without it your agent still has every tool and the conventions, just not the routine.
4. Start: copy `vault-starter/templates/track-note.md` into `track-notes/` under a name like `YYMMDD-track-name.md` — or just tell your agent what you're working on and let it create the first note from the template guide.

## Configuration

| Environment variable | Default | What it does |
|---|---|---|
| `CREATIVE_MEMORY_VAULT_PATH` | — (required) | The folder the server reads and writes. If it is unset or points somewhere that does not exist, the server prints what to do and exits non-zero at startup. |
| `CREATIVE_MEMORY_READ_ONLY` | `true` | `false` enables the note write tools (`write_capture_session`, `write_intention`, `resolve_intention`, `write_constraint`); in read-only they are hidden and refuse. Exception: the session-state tools (`log_session`, `mark_session_pending`, `start_session_timer`) always write their `meta/` bookkeeping files. |
| `CREATIVE_MEMORY_BACKUP_ON_WRITE` | `true` | Backs up the note to `<name>.md.bak` before each overwrite; if the backup cannot be written, the write is refused rather than silently continuing. |
| `CREATIVE_MEMORY_ATTRIBUTION` | unset | Name included in captured session lines: `— <name>, captured via Creative Memory MCP` (unset: `— captured via Creative Memory MCP`). |
| `CREATIVE_MEMORY_AUTHOR_DEFAULT` | unset | Default author on new intentions and constraints when none is passed. |

These live in your MCP config (or shell) — nothing personal needs to be in the code.

## The 22 tools

**Reading the vault (8)** — `read_creative_status` · `read_track_dashboard` · `read_search_vault` · `read_patterns` · `read_cross_track_query` · `read_backlinks` · `read_link_graph` · `read_creativity_streak`

**Link-graph health (3)** — `read_link_health` · `read_find_orphans` · `read_suggest_links`

**What to do next (1)** — `read_next_actions`

**Session loop (5)** — `start_session_timer` · `check_session_timer` · `mark_session_pending` · `log_session` · `write_capture_session`

**Intentions and constraints (5)** — `read_intentions` · `write_intention` · `resolve_intention` · `read_constraints` · `write_constraint`

## What the server actually relies on

The tools only read a handful of things:

- **`track-notes/*.md`** — one file per track, YAML frontmatter (`title`, `status`, `key`, `bpm`, `genre`, `created`, …) and `##` sections: `Vibe & Direction`, `Arrangement Sketch`, `Sound Design`, `Mix Notes`, `Next Session Prompts`, `Decisions Log`
- **Session headings** — `## Session Note — YYYY-MM-DD` (or `## Session — …`, `## Session Reflection — …`). One session = one calendar day; session count = distinct dates; last worked = the newest session date
- **Wikilinks** — `[[note-stem]]` or `[[note-stem|display text]]`
- **Optional folders** — `production-flows/` (patterns), `references/`, `intentions/` (`type: intention` frontmatter), `constraints/` (`constraint_type: constraint`)

Everything else in the templates is convention, and conventions bend. The full detail — what each tool does, when to call it, and the house rules for writing into someone's memory — is in `AGENT-README.md`.

## Honest notes

- **Built for one producer's workflow.** The tooling is general — it reads frontmatter, headings and wikilinks — but the note templates come from one person's practice. Change them. Nothing in `server.py` requires the specific wording of a section, only the bits above.
- **Contradictions are resolved by date, not machinery.** The newest dated entry wins; the current-state line at the top of `Vibe & Direction` is the truth; the `Decisions Log` is history. If an agent spots a contradiction it can't resolve, it should flag it rather than pick.
- **Token cost is real.** Notes grow long over months. The tools read in slices (the dashboard trims sections), so an agent should search and read dashboards rather than loading whole notes.
- **Single user, single vault.** There is no auth and no sync; put the folder wherever you like and sync it with your own tools.

## Requirements

Python 3.11+ and the `mcp` Python library 1.x (`mcp>=1.0.0,<2` — the server targets the 1.x `Server` API, not the 2.x release). Either `uv` (it reads the inline metadata in `server.py`), or a venv with `pip install -r requirements.txt`. Tested on macOS and Linux.

## Tests

```bash
.venv/bin/python tests.py    # or: uv run tests.py
```

128 tests covering the vault graph, parsing, session metrics, configuration, first-run vault handling, and the tool handlers against a temporary vault.

## License

MIT — see [LICENSE](LICENSE).
