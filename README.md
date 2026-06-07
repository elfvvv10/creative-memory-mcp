# Creative Memory MCP Server

A domain-specific MCP (Model Context Protocol) server that gives AI agents creative-memory superpowers. Built for musicians, producers, and anyone maintaining a living creative vault — track notes, session logs, production patterns, references, and intentions.

## What It Does

16 tools that turn a markdown vault into a queryable, writeable creative memory system:

### Track & Session Tools
- **`read_track_dashboard`** — structured summary of a track: status, last session, key discoveries, bottleneck, linked patterns
- **`write_capture_session`** — create a date-stamped session note for a track with auto-detected pattern wikilinks
- **`read_next_actions`** — momentum-ranked recommendations for what to work on next (hot/warm/cooling/cold)
- **`read_creativity_streak`** — compute consecutive-day creative streak from session dates across all tracks
- **`read_creative_status`** — vault-wide pulse check: active tracks, pending intentions, last session date

### Link Graph & Discovery
- **`read_link_graph`** — the wikilink graph: what connects to what, filtered by depth and direction
- **`read_backlinks`** — which notes point TO a target note (reverse graph)
- **`read_search_vault`** — full-text search with wikilink-aware ranking
- **`read_patterns`** — list all documented production patterns with usage statistics
- **`read_cross_track_query`** — search for patterns or techniques across all tracks
- **`read_find_orphans`** — find notes with zero incoming links, with suggested parent notes
- **`read_suggest_links`** — find unlinked mentions in a note and suggest wikilinks (optional auto-fix)

### Link Health
- **`read_link_health`** — scan for broken wikilinks across the vault

### Intentions (Pillar Zero)
- **`read_intentions`** — scan pending/overdue commitments (the executive layer — what the system is supposed to DO, not just what it knows)
- **`write_intention`** — create a new intention with YAML frontmatter, due date, and recurrence
- **`resolve_intention`** — mark an intention as done with audit trail (resolved_at + resolution)

## Prerequisites

- Python 3.11+
- An Obsidian-compatible markdown vault (any folder of `.md` files with wikilinks)
- The `mcp` Python library

```bash
pip install mcp
```

## Quick Start

```bash
# Clone
git clone https://github.com/elfvvv10/creative-memory-mcp.git
cd creative-memory-mcp

# Install
pip install -r requirements.txt

# Set your vault path
export CREATIVE_MEMORY_VAULT_PATH="/path/to/your/vault"

# Test (read-only)
python3 -c "
import os, json
os.environ['CREATIVE_MEMORY_VAULT_PATH'] = '/path/to/your/vault'
os.environ['CREATIVE_MEMORY_READ_ONLY'] = 'true'
from server import VaultGraph
g = VaultGraph(os.environ['CREATIVE_MEMORY_VAULT_PATH'])
g._scan()
print(f'Found {len(g.pages)} notes, {len(g.backlinks)} backlink relationships')
"
```

## Expected Vault Structure

The server expects a vault with these directories. All are optional — tools gracefully handle missing directories, but the full feature set requires them:

```
vault/
├── track-notes/          # Per-track markdown files (session log, status, metadata)
│   └── 26051-example.md  # Format: YAML frontmatter + markdown body with wikilinks
├── production-flows/     # Reusable production patterns and techniques
│   └── marching-groove.md
├── references/           # Reference tracks, design principles, external notes
├── intentions/           # Pillar Zero — commitments with YAML frontmatter
│   └── finish-track.md   # Format: type: intention, status: pending, due: ISO8601
└── prompts/              # (optional) Agent guidance documents
```

A track note looks like:

```markdown
---
track_id: "26051"
title: "Dreamstates"
status: "arrangement"
key: "F minor"
bpm: 125
genre: "progressive house"
last_worked: 2026-06-05
---

# Dreamstates

## Session: 2026-06-05

Worked on bassline — tightened sub groove, added filter automation.
Referenced [[production-flows/marching-groove|marching groove]] pattern.
```

## Connecting to an Agent

The server speaks MCP over stdio. Configure your agent's MCP settings:

```yaml
mcp_servers:
  creative-memory:
    command: python3
    args:
      - /path/to/creative-memory-mcp/server.py
    env:
      CREATIVE_MEMORY_VAULT_PATH: "/path/to/your/vault"
      CREATIVE_MEMORY_READ_ONLY: "true"      # Set to "false" to enable write tools
      CREATIVE_MEMORY_BACKUP_ON_WRITE: "true" # Auto-backup files before writing
```

Works with any agent that supports MCP: Claude Desktop, Hermes, OpenClaw, and anything that speaks JSON-RPC over stdio.

## Architecture

The server is intentionally a single file. No framework dependencies beyond the `mcp` library. Design principles:

- **Read-only by default** — writes require explicit opt-in (`CREATIVE_MEMORY_READ_ONLY=false`)
- **Backup on write** — modifies nothing without creating a `.bak` file first
- **Path-safe** — all paths are resolved relative to the vault root; path traversal is blocked
- **No cloud dependency** — everything is local. Your vault is the database.
- **Agent-agnostic** — pure MCP protocol, no framework-specific imports

The vault is plain markdown with YAML frontmatter. No database, no proprietary format. Human-readable, Git-friendly, Syncthing-friendly.

## Related Projects

- [Coherence Drift Benchmark](https://github.com/elfvvv10/coherence-drift-benchmark) — measures agent memory persistence. The Creative Memory architecture was validated against this benchmark.
- **Creative Memory North Star** — the design vision this server implements (local-first, write-once log, provenance chain, intention tracking)

## License

MIT — see [LICENSE](LICENSE).
