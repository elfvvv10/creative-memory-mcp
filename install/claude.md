# Connecting to Claude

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
        "CREATIVE_MEMORY_READ_ONLY": "false",
        "CREATIVE_MEMORY_BACKUP_ON_WRITE": "true"
      }
    }
  }
}
```

Quit Claude Desktop fully and reopen it. The 22 tools should appear in the tools list (the plug icon).

## Claude Code (CLI)

```bash
claude mcp add creative-memory \
  -e CREATIVE_MEMORY_VAULT_PATH=/absolute/path/to/your/vault \
  -e CREATIVE_MEMORY_READ_ONLY=false \
  -e CREATIVE_MEMORY_BACKUP_ON_WRITE=true \
  -- /absolute/path/to/creative-memory-mcp/.venv/bin/python /absolute/path/to/creative-memory-mcp/server.py
```

Then ask Claude to read `AGENT-README.md` from the repo and start with `read_creative_status`.

## Windows

Same config shape — use the Windows path to the venv python and the vault, with forward slashes or escaped backslashes. (The server itself is pure Python and cross-platform; it has only been tested on macOS and Linux.)

## Optional: the session skill

**Claude Code:** copy `skills/creative-session/` to `~/.claude/skills/creative-session/SKILL.md`.
**Claude Desktop:** has no skills folder — paste the same text into a project's instructions, or skip it; the vault prompt at `prompts/session-wrapup.md` covers the wrap-up either way.
