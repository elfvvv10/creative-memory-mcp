# Connecting to Hermes

First run — create a vault if you don't have one (`--init-vault` refuses to write into a
non-empty directory, so point it at a new or empty folder):

```bash
uv run server.py --init-vault ~/creative-vault
# or: .venv/bin/python server.py --init-vault ~/creative-vault
```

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

Or with `uv` instead of a venv (`command` must be the absolute path to `uv` — `which uv`):

```yaml
mcp_servers:
  creative-memory:
    command: /absolute/path/to/uv
    args:
      - run
      - /absolute/path/to/creative-memory-mcp/server.py
    timeout: 30
    env:
      CREATIVE_MEMORY_VAULT_PATH: /absolute/path/to/your/vault
      CREATIVE_MEMORY_READ_ONLY: "false"
      CREATIVE_MEMORY_BACKUP_ON_WRITE: "true"
```

- With the venv form, `command` is the **venv's** python (the one where `pip install -r requirements.txt` ran), not your system python. With the `uv` form, `uv` reads the inline metadata in `server.py` and fetches `mcp` on first start (needs network then).
- Set `CREATIVE_MEMORY_READ_ONLY: "true"` for read-only first; `"false"` enables the write tools.
- `CREATIVE_MEMORY_VAULT_PATH` is required — if it is unset or the path doesn't exist, the server prints how to fix it to stderr and exits non-zero at startup.
- Optional: `CREATIVE_MEMORY_ATTRIBUTION` (a name included on captured session lines, e.g. `Hermes` → `— Hermes, captured via Creative Memory MCP`) and `CREATIVE_MEMORY_AUTHOR_DEFAULT` (default author for new intentions/constraints). Quote values as strings in YAML.

Then check it registers:

```bash
hermes mcp list
```

and restart Hermes (or your gateway) so the MCP client picks up the new server. In a new conversation, ask the agent to read `AGENT-README.md` from the repo, then call `read_creative_status`.

## Optional: the session skill

Copy `skills/creative-session/` to `~/.hermes/skills/creative-session/`. Hermes will load it when a session starts or ends and follow the session loop (start → capture → wrap-up, guided or verbal).
