# Maintainer notes — deploying a change

If you keep a copy of Creative Memory installed for daily use (a "deployment"), this is the
routine. It applies to any deployment of this repo.

## The one rule

The repo (or a clone of it) is the only place code is edited. A deployed copy — the files an MCP
client actually launches — is never hand-edited. One direction of travel:

    edit in clone  →  run tests  →  commit / push  →  deploy to the running copy  →  restart the MCP client

A deployed file edited by hand is how two copies drift without anyone noticing.

## 1. Work in a clone

```bash
git clone https://github.com/elfvvv10/creative-memory-mcp.git   # once
cd creative-memory-mcp
git checkout -b my-change                                      # for anything non-trivial
```

Edit `server.py`, `session_metrics.py`, tests and docs here — never in the deployed copy.

## 2. Tests

```bash
uv run tests.py            # or: .venv/bin/python tests.py
```

Every test must pass before you push; add a test for any behaviour change.

## 3. Push and release

Commit and push to a branch, review it, then merge to `main`. Keep `CHANGELOG.md` up to date.
Tag releases (`vX.Y.Z`) on `main` — the plugin catalog pins an exact commit SHA, so a listing
update should reference a tagged commit.

## 4. Deploy to the running copy

Deployed files live **outside** any folder your notes sync through (do not put the running copy
inside the vault folder that Syncthing/Dropbox/iCloud syncs — that folder is content, not code).
Copy from the clone:

```bash
# paths are yours
cp server.py /path/to/deployment/server.py
# then restart the MCP client / session so it respawns the server
```

Confirm the deployed copy matches the clone:

```bash
sha256sum server.py /path/to/deployment/server.py
```

### One `session_metrics.py` per deployment

`server.py` imports `session_metrics` from the folder `server.py` sits in first, then from
`<vault>/_server/`. Keep **exactly one** `session_metrics.py` reachable in a deployment, deployed
from the clone file:

- fresh installs: `session_metrics.py` sits beside `server.py` — deploy and update both together.
- a deployment that shares `<vault>/_server/session_metrics.py` with another tool (for example a
  second server that imports it): keep that file as the single copy and do **not** put another
  `session_metrics.py` next to the deployed `server.py` — the local copy would silently win over
  the shared one.

Whichever layout you use, hash-check the deployed `session_metrics.py` against the clone's copy.

## 5. Environment values at deploy time

Deployment-specific behaviour lives in environment variables in the MCP config, never in code.
If you rely on optional values, set them in the **same step** as the deploy: an unset
`CREATIVE_MEMORY_ATTRIBUTION` or `CREATIVE_MEMORY_AUTHOR_DEFAULT` silently falls back to the
neutral default, which changes what gets written to notes.

| Variable | Default | Set it if… |
|---|---|---|
| `CREATIVE_MEMORY_VAULT_PATH` | — (required) | always; path to the vault this deployment reads/writes |
| `CREATIVE_MEMORY_READ_ONLY` | `true` | `"false"` to enable writes |
| `CREATIVE_MEMORY_BACKUP_ON_WRITE` | `true` | usually leave it on |
| `CREATIVE_MEMORY_ATTRIBUTION` | unset | you want a name on capture lines (`— <name>, captured via Creative Memory MCP`) |
| `CREATIVE_MEMORY_AUTHOR_DEFAULT` | unset | you want new intentions/constraints authored under a default name |

A full personal example (your values, committed nowhere):

```yaml
env:
  CREATIVE_MEMORY_VAULT_PATH: /path/to/your/vault
  CREATIVE_MEMORY_READ_ONLY: "false"
  CREATIVE_MEMORY_BACKUP_ON_WRITE: "true"
  CREATIVE_MEMORY_ATTRIBUTION: "YourAssistantName"
  CREATIVE_MEMORY_AUTHOR_DEFAULT: "your-assistant-name"
```

## 6. First-run vault

`server.py` refuses to start if `CREATIVE_MEMORY_VAULT_PATH` is unset or missing, printing how to
fix it to stderr and exiting non-zero. `server.py --init-vault <path>` creates a starter vault from
`vault-starter/` at a new or empty path; it refuses an existing non-empty directory.

## Not part of this repo

Your vault content, prompts, names and settings stay where they are — the vault is the database.
Nothing personal belongs in this repo; the repo is public and MIT.
