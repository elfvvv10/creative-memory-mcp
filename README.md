# Creative Memory MCP

An MCP server that gives an AI agent a working memory over a folder of markdown notes — built for a music producer's creative process.

The vault is plain markdown (Obsidian-friendly). The server reads it, writes it, and answers questions about it: track notes, session notes, production patterns, references, intentions, constraints. There is no database and no cloud — the vault is the database.

## What it is

- **22 tools** over one MCP server (stdio)
- **Local-first** — every note is a `.md` file in a folder you choose; nothing leaves your machine
- **Read-only by default** — write tools are an explicit opt-in; writes back up the file first
- **The conventions are the product** — the tools work with any markdown; the starter vault ships one tested way of organising it

What it is not: it does not listen to audio (it learns from the words, decisions and references recorded in your notes, not from your tracks), not a database, not an app, not multi-user.

## What's in the repo

| Path | What |
|---|---|
| `server.py` | The MCP server — one file, pure Python plus the `mcp` library |
| `session_metrics.py` | Session counting and momentum helpers shared with the server |
| `tests.py` | 48 unit tests |
| `vault-starter/` | An empty vault skeleton: folder layout, note templates, one example prompt |
| `skills/creative-session/` | Optional session-loop skill for agents that support skills (Hermes, Claude Code) — start, capture, guided or verbal wrap-up |
| `AGENT-README.md` | The guide to hand your agent — conventions, the tools, the house rules. **The most important file.** |
| `install/` | MCP config snippets: `hermes.md`, `claude.md` |
| `README.md` | This file |

## Quick start

```bash
git clone https://github.com/elfvvv10/creative-memory-mcp.git
cd creative-memory-mcp
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# make it your vault
cp -r vault-starter ~/creative-vault        # or point at an existing Obsidian vault
```

Then:

1. Add the server to your agent's MCP config — see `install/hermes.md` or `install/claude.md` — with `CREATIVE_MEMORY_VAULT_PATH` set to your vault.
2. Ask your agent to **read `AGENT-README.md`** (the file in this repo) and then call `read_creative_status`. Optionally copy `skills/creative-session/` into your agent's skills folder (Hermes: `~/.hermes/skills/`; Claude Code: `~/.claude/skills/`).
3. Start: copy `vault-starter/templates/track-note.md` into `track-notes/` under a name like `YYMMDD-track-name.md` — or just tell your agent what you're working on and let it create the first note from the template guide.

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

Python 3.11+ and the `mcp` Python library (`pip install -r requirements.txt`). Tested on macOS and Linux.

## Tests

```bash
.venv/bin/python tests.py
```

48 tests covering the vault graph, parsing, and the tool handlers against a temporary vault.

## License

MIT — see [LICENSE](LICENSE).
