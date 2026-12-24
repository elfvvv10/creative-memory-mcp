# Connecting to Claude

First run — create a vault if you don't have one (`--init-vault` refuses to write into a
non-empty directory):

```bash
uv run server.py --init-vault ~/creative-vault
# or: .venv/bin/python server.py --init-vault ~/creative-vault
```

## Claude Desktop (macOS)

Open the config file:
`~/Library/Application Support/Claude/claude_desktop_config.json`

Add the server (merge into the existing object if there is one):

```json
{
  "mcpServers": {
    "creative-memory": {
      "command": "/absolute/path/to/creative-memory-mcp/.venv/bin/python",
      "args": ["/absolute/path/to/creative-memory-mcp/server.py"],
      "env": {
        "CREATIVE_MEMORY_VAULT_PATH": "/absolute/path/to/your/vault",
        "CREATIVE_MEMORY_READ_ONLY": "true",
        "CREATIVE_MEMORY_BACKUP_ON_WRITE": "true"
      }
    }
  }
}
```

Using `uv` instead of a venv? Set `"command": "uv"` and
`"args": ["run", "/absolute/path/to/creative-memory-mcp/server.py"]` (same `env` block).

**Read-only by default.** The examples above set `CREATIVE_MEMORY_READ_ONLY=true`, which gives the
18 read-only tools. Note writes (session capture, intentions, constraints) stay off until you
change it to `"false"` — that enables all 22 tools and each note write still backs up to
`<name>.md.bak` with `CREATIVE_MEMORY_BACKUP_ON_WRITE=true`.

Quit Claude Desktop fully and reopen it. The 18 tools (22 with `CREATIVE_MEMORY_READ_ONLY=false`)
should appear in the tools list (the plug icon).

## Claude Code (CLI)

```bash
claude mcp add creative-memory \
  -e CREATIVE_MEMORY_VAULT_PATH=/absolute/path/to/your/vault \
  -e CREATIVE_MEMORY_READ_ONLY=false \
  -e CREATIVE_MEMORY_BACKUP_ON_WRITE=true \
  -- /absolute/path/to/creative-memory-mcp/.venv/bin/python /absolute/path/to/creative-memory-mcp/server.py
```

Or with `uv`: `-- uv run /absolute/path/to/creative-memory-mcp/server.py` (same `-e` flags).

Optional env (both Desktop and CLI): `CREATIVE_MEMORY_ATTRIBUTION` (a name included on captured
session lines) and `CREATIVE_MEMORY_AUTHOR_DEFAULT` (default author for new intentions/constraints).

Then ask Claude to read `AGENT-README.md` from the repo and start with `read_creative_status`.

## Windows

Same config shape — use the Windows path to the venv python and the vault, with forward slashes or escaped backslashes. (The server itself is pure Python and cross-platform; it has only been tested on macOS and Linux.)

## Recommended: the session skill

**Claude Code:** copy `skills/creative-session/` to `~/.claude/skills/creative-session/SKILL.md`.
**Claude Desktop:** has no skills folder — paste the same text into a project's instructions, or skip it; the vault prompt at `prompts/session-wrapup.md` covers the wrap-up either way.
