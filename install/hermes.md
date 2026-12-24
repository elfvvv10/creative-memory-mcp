# Connecting to Hermes

Two ways: install the portable plugin (server + skill in one step), or add the server to
`~/.hermes/config.yaml` by hand.

## Option A — install as a Hermes plugin (Agent Plugins v1)

```bash
hermes plugins install elfvvv10/creative-memory-mcp
```

The package declares the MCP server (`creative-memory`, launched with `uv run`) and the
`creative-session` skill. `uv` must be on your PATH (`server.py` carries PEP 723 metadata, so `uv`
fetches `mcp` on first start).

1. **Create a vault** — skip this if you already have an Obsidian vault to point at:
   ```bash
   uv run ~/.hermes/plugins/creative-memory/server.py --init-vault ~/creative-vault
   ```
2. **Set the vault path** — Desktop → Settings → Plugins → Creative Memory → **Vault folder path**
   (or in a terminal: `hermes plugins config creative-memory`). It is stored as
   `CREATIVE_MEMORY_VAULT_PATH` in `~/.hermes/.env` and passed through by `mcp.json`.
3. **Enable the plugin** if it was installed disabled: `hermes plugins enable creative-memory`.
4. **Writes are off by default.** To enable the write tools, add this line to `~/.hermes/.env`:
   ```
   CREATIVE_MEMORY_READ_ONLY=false
   ```
   Optional extras in `.env` (or the plugin settings form): `CREATIVE_MEMORY_BACKUP_ON_WRITE=false`
   skips the `.md.bak` copies; `CREATIVE_MEMORY_ATTRIBUTION=<name>` adds a name to captured session
   lines (`— <name>, captured via Creative Memory MCP`); `CREATIVE_MEMORY_AUTHOR_DEFAULT=<name>`
   sets the default author for new intentions/constraints. Restart Hermes (or your gateway) to pick
   up changes.

Check with `hermes plugins show creative-memory` and `hermes plugins doctor creative-memory`. In a
new conversation, ask the agent to read `AGENT-README.md` from the plugin folder
(`~/.hermes/plugins/creative-memory/AGENT-README.md`), then call `read_creative_status`.

## Option B — manual `config.yaml` entry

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
      CREATIVE_MEMORY_READ_ONLY: "true"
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
      CREATIVE_MEMORY_READ_ONLY: "true"
      CREATIVE_MEMORY_BACKUP_ON_WRITE: "true"
```

- With the venv form, `command` is the **venv's** python (the one where `pip install -r requirements.txt` ran), not your system python. With the `uv` form, `uv` reads the inline metadata in `server.py` and fetches `mcp` on first start (needs network then).
- The examples set `CREATIVE_MEMORY_READ_ONLY: "true"` (read-only, 18 tools). Change it to `"false"` to enable the four write tools (all 22 tools; each note write still backs up to `<name>.md.bak`).
- `CREATIVE_MEMORY_VAULT_PATH` is required — if it is unset or the path doesn't exist, the server prints how to fix it to stderr and exits non-zero at startup.
- Optional: `CREATIVE_MEMORY_ATTRIBUTION` (a name included on captured session lines, e.g. `Hermes` → `— Hermes, captured via Creative Memory MCP`) and `CREATIVE_MEMORY_AUTHOR_DEFAULT` (default author for new intentions/constraints). Quote values as strings in YAML.

Then check it registers:

```bash
hermes mcp list
```

and restart Hermes (or your gateway) so the MCP client picks up the new server. In a new conversation, ask the agent to read `AGENT-README.md` from the repo, then call `read_creative_status`.

## Recommended: the session skill (manual path only)

Option A installs the skill with the plugin. For a manual setup, copy `skills/creative-session/` to
`~/.hermes/skills/creative-session/` — recommended, not required. Hermes will load it when a
session starts or ends and follow the session loop (start → capture → wrap-up, guided or verbal).
