# Connecting to Hermes

Add the server to `~/.hermes/config.yaml` under `mcp_servers:` (create the entry if it isn't there):

```yaml
mcp_servers:
  creative-memory:
    command: /absolute/path/to/creative-memory-mcp/.venv/bin/python
    args:
      - /absolute/path/to/creative-memory-mcp/server.py
    timeout: 30
    env:
      CREATIVE_MEMORY_VAULT_PATH: /absolute/path/to/your/vault
      CREATIVE_MEMORY_READ_ONLY: "false"
      CREATIVE_MEMORY_BACKUP_ON_WRITE: "true"
```

- `command` is the **venv's** python (the one where `pip install -r requirements.txt` ran), not your system python.
- Set `CREATIVE_MEMORY_READ_ONLY: "true"` for read-only first; `"false"` enables the write tools.
- `CREATIVE_MEMORY_VAULT_PATH` is required — the server refuses to start without it.

Then check it registers:

```bash
hermes mcp list
```

and restart Hermes (or your gateway) so the MCP client picks up the new server. In a new conversation, ask the agent to read `AGENT-README.md` from the repo, then call `read_creative_status`.

## Optional: the session skill

Copy `skills/creative-session/` to `~/.hermes/skills/creative-session/`. Hermes will load it when a session starts or ends and follow the session loop (start → capture → wrap-up, guided or verbal).
