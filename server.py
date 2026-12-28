#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "mcp>=1.0.0,<2",
# ]
# ///
"""Creative Memory MCP Server.

A domain-specific MCP server that wraps a folder of markdown notes — a
producer's creative vault — and gives an AI agent a read/write memory over it:
track dashboards, session capture, link-graph intelligence, cross-track search,
pattern tracking, intentions, constraints, and session timing.

Everything lives in plain markdown files. The vault is the database; the server
only reads and writes the notes. 22 tools, MCP over stdio.
"""

import os
import sys
import json
import re
import shutil
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict

__version__ = "0.3.5"


def _init_vault(target: str) -> int:
    """Create a starter vault at *target* from the bundled ``vault-starter/``.

    Refuses to write into an existing non-empty directory: starter files are
    never merged over a vault the user already has. Returns a shell exit code.
    """
    target_path = Path(target).expanduser()
    starter = Path(__file__).resolve().parent / "vault-starter"
    if not starter.is_dir():
        print(
            f"error: vault-starter/ not found next to server.py ({starter}).\n"
            "Run --init-vault from the repo copy that ships vault-starter/.",
            file=sys.stderr,
        )
        return 1
    if target_path.exists():
        if not target_path.is_dir():
            print(
                f"error: {target_path} exists and is not a directory. "
                "Choose a new or empty directory.",
                file=sys.stderr,
            )
            return 1
        if any(target_path.iterdir()):
            print(
                f"error: {target_path} already exists and is not empty — refusing "
                "to copy starter files into it (nothing was changed).",
                file=sys.stderr,
            )
            return 1
    else:
        target_path.mkdir(parents=True)
    shutil.copytree(starter, target_path, dirs_exist_ok=True)
    print(f"Created a starter vault at {target_path}")
    print(f"Next: set CREATIVE_MEMORY_VAULT_PATH={target_path} and start the server.")
    return 0


def _cli_init_vault(argv: list[str]) -> int | None:
    """Handle ``--init-vault PATH`` / ``--init-vault=PATH`` before server setup.

    Returns an exit code if the flag was present, else None.
    """
    args = argv[1:]
    found = False
    value = ""
    for i, a in enumerate(args):
        if a == "--init-vault":
            found = True
            value = args[i + 1] if i + 1 < len(args) else ""
            break
        if a.startswith("--init-vault="):
            found = True
            value = a.split("=", 1)[1]
            break
    if not found:
        return None
    if not value.strip():
        print("usage: server.py --init-vault <path>", file=sys.stderr)
        return 2
    return _init_vault(value)


if __name__ == "__main__" and any(
    a == "--init-vault" or a.startswith("--init-vault=") for a in sys.argv[1:]
):
    sys.exit(_cli_init_vault(sys.argv))

from mcp.server import Server  # noqa: E402
from mcp.server.stdio import stdio_server  # noqa: E402
from mcp.types import Tool, TextContent  # noqa: E402

# ═══════════════════════════════════════════════════════════════════════
# Config
# ═══════════════════════════════════════════════════════════════════════
# Required: CREATIVE_MEMORY_VAULT_PATH — the folder this server reads/writes.
# Optional:
#   CREATIVE_MEMORY_READ_ONLY          "true" (default) | "false"
#   CREATIVE_MEMORY_BACKUP_ON_WRITE    "true" (default) | "false"
#   CREATIVE_MEMORY_ATTRIBUTION        name inserted in capture lines:
#                                      "— <name>, captured via Creative Memory MCP"
#   CREATIVE_MEMORY_AUTHOR_DEFAULT     default author for new intentions/constraints

_VAULT_PATH_ENV = os.environ.get("CREATIVE_MEMORY_VAULT_PATH", "").strip()
if not _VAULT_PATH_ENV:
    print(
        "Creative Memory MCP: CREATIVE_MEMORY_VAULT_PATH is not set.\n"
        "Set it to your Obsidian vault, or create a starter vault:\n"
        "  python server.py --init-vault ~/creative-memory-vault\n"
        "then set CREATIVE_MEMORY_VAULT_PATH to that path in your MCP config.",
        file=sys.stderr,
    )
    sys.exit(1)

VAULT_PATH = Path(_VAULT_PATH_ENV).expanduser()
if not VAULT_PATH.exists():
    print(
        f"Creative Memory MCP: vault path does not exist: {VAULT_PATH}\n"
        "Point CREATIVE_MEMORY_VAULT_PATH at an existing vault, or create a "
        "starter vault there:\n"
        f"  python server.py --init-vault {VAULT_PATH}",
        file=sys.stderr,
    )
    sys.exit(1)
if not VAULT_PATH.is_dir():
    print(
        "Creative Memory MCP: CREATIVE_MEMORY_VAULT_PATH is not a directory: "
        f"{VAULT_PATH}",
        file=sys.stderr,
    )
    sys.exit(1)

def _env_flag(name: str, default: bool) -> bool:
    """Read a boolean env var: only an explicit \"false\" turns it off.

    Unset, empty, or unrecognised values (including an unexpanded ${VAR}
    placeholder) fall back to the safe default — read-only stays on and
    backups stay on.
    """
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() != "false"


READ_ONLY = _env_flag("CREATIVE_MEMORY_READ_ONLY", True)
BACKUP_ON_WRITE = _env_flag("CREATIVE_MEMORY_BACKUP_ON_WRITE", True)
ATTRIBUTION = os.environ.get("CREATIVE_MEMORY_ATTRIBUTION", "").strip()
AUTHOR_DEFAULT = os.environ.get("CREATIVE_MEMORY_AUTHOR_DEFAULT", "").strip()

# ── Shared session metrics (single source of truth) ──────────────────────────
# session_metrics.py ships next to this file; older layouts kept it in
# <vault>/_server/. Use whichever exists.
_HERE = Path(__file__).resolve().parent
_SHARED = VAULT_PATH / "_server"
for _cand in (_HERE, _SHARED):
    if (_cand / "session_metrics.py").exists():
        if str(_cand) not in sys.path:
            sys.path.insert(0, str(_cand))
        break
from session_metrics import compute_momentum, last_worked, session_dates  # noqa: E402


def _resolve_vault_path(relative: str) -> Path:
    """Resolve a vault-relative path and block traversal outside the vault."""
    if not relative or not str(relative).strip():
        raise ValueError("Path is required")
    p = Path(str(relative).strip())
    if p.is_absolute():
        raise ValueError("Use a path relative to the vault root, not an absolute path")
    vault_root = VAULT_PATH.resolve()
    resolved = (vault_root / p).resolve()
    try:
        resolved.relative_to(vault_root)
    except ValueError as exc:
        raise ValueError("Path must stay inside the configured vault") from exc
    return resolved


def _is_within_vault(path: Path, vault_root: Path | None = None) -> bool:
    """True when *path* resolves inside the vault (symlinks are followed)."""
    root = (vault_root or VAULT_PATH).resolve()
    try:
        path.resolve().relative_to(root)
        return True
    except (ValueError, OSError):
        return False


def _safe_read_text(path: Path) -> str:
    """Read a vault file only after verifying its resolved target is inside."""
    if not _is_within_vault(path):
        raise ValueError("Path must stay inside the configured vault")
    return path.read_text()


def _safe_write_text(path: Path, text: str) -> None:
    """Write a vault file only after verifying its resolved target is inside."""
    if not _is_within_vault(path):
        raise ValueError("Path must stay inside the configured vault")
    path.write_text(text)


def _backup_before_overwrite(path: Path) -> str | None:
    """Back up *path* to <name>.md.bak before an overwrite.

    Returns None on success (or when backups are disabled), or an error
    message. When backups are enabled a failed backup must block the write so
    the documented backup guarantee holds.
    """
    if not BACKUP_ON_WRITE:
        return None
    try:
        _safe_write_text(path.with_suffix(".md.bak"), _safe_read_text(path))
    except Exception as exc:
        return (
            f"Backup failed before writing {path.name}: {exc}. The note was not "
            "changed. Fix the backup path or set "
            "CREATIVE_MEMORY_BACKUP_ON_WRITE=false to write without a backup."
        )
    return None

# ═══════════════════════════════════════════════════════════════════════
# Vault Graph Engine
# ═══════════════════════════════════════════════════════════════════════

_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+?)(?:\|[^\]]+?)?(?:#[^\]]+?)?\]\]")


def _note_type(folder: str) -> str:
    """Classify a note by its folder."""
    if folder.startswith("track-notes"):
        return "track"
    if folder.startswith("production-flows"):
        return "pattern"
    if folder.startswith("references"):
        return "reference"
    if folder.startswith("sessions"):
        return "session"
    if folder.startswith("intentions"):
        return "intention"
    if folder.startswith("constraints"):
        return "constraint"
    if folder.startswith("templates"):
        return "template"
    if folder.startswith("meta"):
        return "meta"
    return "note"


def _note_title(text: str, fallback: str = "") -> str:
    """Display title for a note: frontmatter `title:` -> first `# ` heading -> fallback.

    Notes that open with a `---` frontmatter fence have no heading on line 1, so taking
    the first line as the title renders them as "---".
    """
    m = re.search(r"^title:\s*(.+?)\s*$", text, re.MULTILINE)
    if m:
        t = m.group(1).strip().strip("\"'")
        if t and t != "---":
            return t
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# ") and not s.startswith("## "):
            t = s[2:].strip()
            if t:
                return t
    return fallback


class VaultGraph:
    """Parse all wikilinks into a directed graph with typed nodes."""

    def __init__(self, vault_path: Path):
        self.vault_path = vault_path
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []
        self._stem_index: dict[str, str] = {}  # stem → rel_path

    def _scan(self):
        """Scan all .md files and extract wikilinks."""
        for f in self.vault_path.rglob("*.md"):
            # Skip dot-prefixed files, backups, and venv/site-packages noise
            if f.name.startswith(".") or f.name.endswith(".bak"):
                continue
            if ".venv" in f.parts or "site-packages" in f.parts:
                continue
            # Skip symlinked paths whose resolved target escapes the vault
            if not _is_within_vault(f, self.vault_path):
                continue

            rel = str(f.relative_to(self.vault_path))
            folder = str(f.parent.relative_to(self.vault_path)) if f.parent != self.vault_path else ""

            try:
                text = _safe_read_text(f)
            except Exception:
                continue

            # Node entry
            mtime = datetime.fromtimestamp(f.stat().st_mtime)
            ntype = _note_type(folder)

            self.nodes[rel] = {
                "title": _note_title(text, f.stem),
                "folder": folder if folder else "(root)",
                "type": ntype,
                "mtime": mtime.isoformat(),
                "filename": f.stem,
            }
            self._stem_index[f.stem] = rel

            # Extract wikilinks
            for m in _WIKILINK_RE.finditer(text):
                target = m.group(1).strip()
                # Extract display text from the full match
                full = m.group(0)
                display = ""
                pipe_idx = full.find("|")
                if pipe_idx > 0:
                    display = full[pipe_idx + 1 : -2].strip()

                line_num = text[: m.start()].count("\n") + 1
                self.edges.append({
                    "source": rel,
                    "target": target,
                    "display": display,
                    "line": line_num,
                })

    def resolve_target(self, target: str) -> str | None:
        """Resolve a wikilink target to a real note path.

        Tries: exact path match → stem match in _stem_index →
        stem match with hyphens → case-insensitive stem match.
        """
        if target in self.nodes:
            return target
        if target in self._stem_index:
            return self._stem_index[target]
        # Try matching by stem in track-notes specifically
        for stem, rel in self._stem_index.items():
            if stem.lower() == target.lower():
                return rel
            # e.g. "260101" matches "260101-example-track"
            if stem.startswith(target + "-") or stem.startswith(target):
                if rel.startswith("track-notes/"):
                    return rel
        return None

    def find_track(self, track_id: str) -> str | None:
        """Find a track note by ID, name, or partial match."""
        tid = track_id.lower()

        # 1. Exact stem match in track-notes
        for rel, node in self.nodes.items():
            if node["type"] == "track" and node["filename"].lower() == tid:
                return rel

        # 2. Stem starts with track_id
        for rel, node in self.nodes.items():
            if node["type"] == "track" and node["filename"].lower().startswith(tid):
                return rel

        # 3. Title contains track_id
        for rel, node in self.nodes.items():
            if node["type"] == "track" and tid in node["title"].lower():
                return rel

        return None

    def get_backlinks(self, target_path: str) -> list[dict]:
        """Find all notes that link TO target_path (deduplicated by source)."""
        results = []
        seen_sources: set[str] = set()
        target_stem = Path(target_path).stem
        for edge in self.edges:
            if edge["target"] == target_path or edge["target"] == target_stem:
                if edge["source"] in seen_sources:
                    continue
                seen_sources.add(edge["source"])
                src = self.nodes.get(edge["source"], {})
                results.append({
                    "source": edge["source"],
                    "source_title": src.get("title", ""),
                    "source_type": src.get("type", "note"),
                    "display": edge["display"],
                    "line": edge["line"],
                })
        return results

    def get_outgoing(self, source_path: str) -> list[dict]:
        """Find all links FROM source_path, with resolved targets."""
        results = []
        seen = set()
        for edge in self.edges:
            if edge["source"] != source_path:
                continue
            resolved = self.resolve_target(edge["target"])
            key = resolved or edge["target"]
            if key in seen:
                continue
            seen.add(key)
            tgt = self.nodes.get(resolved, {}) if resolved else {}
            results.append({
                "target": edge["target"],
                "resolved_path": resolved,
                "target_title": tgt.get("title", edge["target"]),
                "target_type": tgt.get("type", "unknown"),
                "display": edge["display"],
            })
        return results

    def get_neighbourhood(self, note_path: str, depth: int = 2) -> dict:
        """N-hop graph neighbourhood."""
        visited: set[str] = set()
        nodes_in: dict[str, dict] = {}
        edges_in: list[dict] = []

        frontier = {note_path}
        for _hop in range(depth + 1):
            next_frontier: set[str] = set()
            for node in frontier:
                if node in visited:
                    continue
                visited.add(node)
                nd = self.nodes.get(node)
                if nd:
                    nodes_in[node] = nd
                for edge in self.edges:
                    if edge["source"] == node:
                        edges_in.append(edge)
                        resolved = self.resolve_target(edge["target"])
                        if resolved and resolved not in visited:
                            next_frontier.add(resolved)
                    elif (edge["target"] == node
                          or edge["target"] == Path(node).stem
                          or self.resolve_target(edge["target"]) == node):
                        edges_in.append(edge)
                        if edge["source"] not in visited:
                            next_frontier.add(edge["source"])
            frontier = next_frontier - visited

        return {"nodes": nodes_in, "edges": edges_in, "depth": depth}

    def get_stats(self) -> dict:
        """Link graph statistics."""
        total = len(self.edges)
        sources_with_links = len({e["source"] for e in self.edges})

        # Incoming link counts (resolve targets)
        incoming: dict[str, int] = defaultdict(int)
        for e in self.edges:
            resolved = self.resolve_target(e["target"])
            key = resolved or e["target"]
            incoming[key] += 1

        # Also count by stem
        incoming_by_stem: dict[str, int] = defaultdict(int)
        for e in self.edges:
            incoming_by_stem[Path(e["target"]).stem] += 1

        # Orphans: notes with no resolved incoming links
        orphans: list[str] = []
        for rel in self.nodes:
            stem = Path(rel).stem
            if incoming.get(rel, 0) == 0 and incoming_by_stem.get(stem, 0) == 0:
                orphans.append(rel)

        # Hub nodes (most outgoing links)
        hub_counts: dict[str, int] = defaultdict(int)
        for e in self.edges:
            hub_counts[e["source"]] += 1
        hubs = sorted(hub_counts.items(), key=lambda x: (-x[1], x[0]))[:5]

        return {
            "total_edges": total,
            "notes_with_outgoing_links": sources_with_links,
            "total_nodes": len(self.nodes),
            "orphans": orphans,
            "orphan_count": len(orphans),
            "hub_nodes": [
                {"path": h[0], "outgoing_links": h[1]} for h in hubs
            ],
        }


# ═══════════════════════════════════════════════════════════════════════
# Design Patterns — inspired by supermemoryai/supermemory (MIT license)
#
# Three patterns reverse-engineered from Supermemory's open-source MCP
# server and client code (github.com/supermemoryai/supermemory):
#
#   1. Static/Dynamic profile split → track identity vs session context
#   2. Version chain tracking        → metadata provenance via history table
#   3. Temporal expiry               → auto-expiring session notes
#
# Reimplemented for Creative Memory's local-first, markdown-native
# architecture. No Supermemory code was copied — these are independent
# implementations of design patterns observed in their work.
# ═══════════════════════════════════════════════════════════════════════

_INLINE_META_RE = re.compile(r"\*\*([^*]+?):\*\*\s*(.+)")


_PLACEHOLDER_META_VALUES = {"YYYY-MM-DD", "YYMMDD"}


def _parse_inline_metadata(text: str) -> dict[str, str]:
    """Parse metadata from YAML frontmatter and **Key:** Value inline blocks.

    One parser for track metadata. YAML frontmatter is parsed first and wins;
    inline **Key:** values from the preamble and top summary sections fill the
    keys the frontmatter doesn't set (older notes store status/started inline).
    Template placeholders such as ``YYYY-MM-DD`` are ignored rather than
    returned as if they were values.
    """
    meta: dict[str, str] = {}

    # 1. Parse YAML frontmatter blocks (there may be multiple --- ... --- pairs)
    yaml_blocks = re.finditer(r'^---\n(.*?)\n---', text, re.DOTALL | re.MULTILINE)
    for yaml_match in yaml_blocks:
        yaml_block = yaml_match.group(1)
        for line in yaml_block.split('\n'):
            line = line.strip()
            if ':' in line and not line.startswith('- ') and not line.startswith('#'):
                key, _, val = line.partition(':')
                key = key.strip().lower().replace(' ', '_')
                val = val.strip().strip('"\'')
                if (key and val and val not in _PLACEHOLDER_META_VALUES
                        and key not in ('tags', 'title', 'track_id')):
                    meta[key] = val

    # 2. Parse inline **Key:** Value from the preamble and the top summary
    #    sections (Vibe & Direction, Element Inventory, ...) — stop at the
    #    first session/log section so bold prose in decisions or session notes
    #    cannot override metadata. YAML frontmatter wins; within the inline
    #    scan the first occurrence of a key wins (top-down).
    boundary = re.search(
        r'^##\s+(?:Session\b|Decisions Log\b|Next Session Prompts\b|Parking Lot\b|Scope Discipline\b)',
        text, re.MULTILINE | re.IGNORECASE,
    )
    metadata_scope = text[:boundary.start()] if boundary else text
    for m in _INLINE_META_RE.finditer(metadata_scope):
        key = m.group(1).strip().lower().replace(" ", "_")
        val = m.group(2).strip()
        if key not in meta and val not in _PLACEHOLDER_META_VALUES:
            meta[key] = val

    return meta


def _extract_sections(text: str) -> dict[str, str]:
    """Split markdown body into ## sections."""
    sections: dict[str, str] = {}
    current_heading = "_preamble"
    current_lines: list[str] = []

    for line in text.split("\n"):
        if line.startswith("## "):
            if current_lines:
                sections[current_heading] = "\n".join(current_lines).strip()
            current_heading = line[3:].strip()
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        sections[current_heading] = "\n".join(current_lines).strip()

    return sections


def _flat_val(val) -> str:
    """Extract plain string from a value that may be a provenance dict."""
    if isinstance(val, dict):
        return val.get("current", "")
    return val


def _identity_summary(meta: dict[str, str]) -> str:
    """One-line summary of track identity: 'E · 126 BPM · Prog House'"""
    parts = []
    if meta.get("key"):
        parts.append(meta["key"].split("—")[0].strip())
    if meta.get("bpm"):
        parts.append(f"{meta['bpm']} BPM")
    if meta.get("genre"):
        parts.append(meta["genre"])
    if meta.get("status"):
        parts.append(meta["status"])
    return " · ".join(parts) if parts else meta.get("status", "Unknown")


def _session_summary(meta: dict[str, str], text: str) -> str:
    """One-line summary of session state: 'Last session Jun 2 — working on drop'"""
    last = meta.get("last_worked", "")
    # Try to extract a hint from the Current Session section
    sections = _extract_sections(text)
    current = sections.get("Current Session", "")
    if current:
        first_line = current.strip().split("\n")[0]
        # Clean up markdown bold markers
        first_line = first_line.replace("**", "").strip()
        if len(first_line) > 80:
            first_line = first_line[:77] + "…"
        if last:
            return f"Last session {last} — {first_line}"
        return first_line
    if last:
        # Fall back to last session reflection
        for heading in sections:
            if heading.lower().startswith("session reflection"):
                preview = sections[heading][:80].replace("\n", " ")
                return f"Last session {last} — {preview}…"
        return f"Last worked: {last}"
    return "No sessions yet"


def _parse_metadata_history(text: str) -> list[dict]:
    """Parse the ## Metadata History pipe table into version chain entries.

    Table format:
    | Date | Field | Old | New | Session |

    Returns list of {date, field, old, new, session} dicts.
    """
    entries: list[dict] = []
    sections = _extract_sections(text)
    history_section = sections.get("Metadata History", "")
    if not history_section:
        return entries

    in_table = False
    for line in history_section.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("|") and "---" in line.replace(" ", ""):
            # Header separator row
            in_table = True
            continue
        if in_table and line.startswith("|"):
            cells = [c.strip() for c in line.split("|")[1:-1]]
            if len(cells) >= 4:
                entries.append({
                    "date": cells[0],
                    "field": cells[1],
                    "old": cells[2],
                    "new": cells[3],
                    "session": cells[4] if len(cells) > 4 else "",
                })

    return entries


def _parse_session_expiry(text: str) -> dict:
    """Check if ## Current Session has expired.

    Returns {valid: bool, valid_until: str, content: str}
    """
    sections = _extract_sections(text)
    current = sections.get("Current Session", "")
    if not current:
        return {"valid": True, "valid_until": "", "content": ""}

    # Parse **valid_until:** YYYY-MM-DD
    expiry_match = re.search(r"\*\*valid_until:\*\*\s*(\d{4}-\d{2}-\d{2})", current)
    if not expiry_match:
        return {"valid": True, "valid_until": "", "content": current}

    valid_until_str = expiry_match.group(1)
    try:
        valid_until = datetime.strptime(valid_until_str, "%Y-%m-%d")
    except ValueError:
        return {"valid": True, "valid_until": valid_until_str, "content": current}

    expired = datetime.now() > valid_until
    return {
        "valid": not expired,
        "valid_until": valid_until_str,
        "content": current if not expired else "",
    }


def _find_unlinked_mentions(text: str, graph: VaultGraph, source_path: str) -> list[dict]:
    """Detect text mentions of vault notes that aren't yet wikilinks."""
    source_stem = Path(source_path).stem.lower()

    # Also get source title words for filtering self-references
    source_node = graph.nodes.get(source_path, {})
    source_title_lower = source_node.get("title", "").lower()
    source_title_words = set(w.strip("#*[]()|").lower() for w in source_title_lower.split())

    # Build set of already-linked targets
    linked_stems: set[str] = set()
    for edge in graph.edges:
        if edge["source"] == source_path:
            linked_stems.add(Path(edge["target"]).stem.lower())

    # Index note stems → rel_path for detection (only meaningful stem names)
    mention_map: dict[str, tuple[str, str]] = {}  # lowercase_key → (rel_path, title)

    # Words to skip — common section headings and generic terms
    skip_words = {
        "about", "there", "their", "which", "would", "could", "should",
        "arrangement", "direction", "references", "decisions", "session",
        "reflection", "sketch", "design", "sound", "notes", "prompts",
        "working", "started", "status", "vibe", "previous", "current",
    }

    for rel, node in graph.nodes.items():
        # Templates and meta bookkeeping are not link targets — their generic
        # stems ("pattern-note" → "pattern") would fire on ordinary prose.
        if node.get("type") in ("template", "meta"):
            continue
        stem = Path(rel).stem
        if len(stem) < 7:
            continue
        stem_lower = stem.lower()
        if stem_lower not in mention_map:
            mention_map[stem_lower] = (rel, node["title"], stem_lower)  # (path, title, parent_stem)
        # Also index hyphenated parts — but only if distinctive (long enough)
        for part in stem.replace("-", " ").split():
            if len(part) >= 7 and part.lower() not in skip_words:
                if part.lower() not in mention_map:
                    mention_map[part.lower()] = (rel, node["title"], stem_lower)  # store parent

    suggestions: list[dict] = []
    lines = text.split("\n")
    for i, line in enumerate(lines, 1):
        # Skip existing wikilink lines
        if "]]" in line:
            continue
        line_lower = line.lower()
        for key, (target_path, title, parent_stem) in mention_map.items():
            if len(key) < 7:
                continue
            if key in linked_stems:
                continue
            # Don't suggest linking to yourself
            if key == source_stem:
                continue
            # Don't suggest linking based on words in the source note's own title
            if key in source_title_words:
                continue
            # If this key is a part of a hyphenated stem, and the full stem is already
            # linked, skip it (e.g. "foundation" when "kick-bass-foundation-pass" is linked)
            if parent_stem != key and parent_stem in linked_stems:
                continue
            # Only match at word boundaries
            if key in line_lower:
                # Check it's at word boundary
                idx = line_lower.find(key)
                before_ok = idx == 0 or not line_lower[idx - 1].isalnum()
                after_ok = (idx + len(key) >= len(line_lower)
                            or not line_lower[idx + len(key)].isalnum())
                if before_ok and after_ok:
                    suggestions.append({
                        "line": i,
                        "context": line.strip()[:120],
                        "mention": key,
                        "suggested_target": target_path,
                        "suggested_title": title,
                    })
                    break  # one suggestion per line

    return suggestions


# ═══════════════════════════════════════════════════════════════════════
# Tool Handlers
# ═══════════════════════════════════════════════════════════════════════


def _handle_read_creative_status(g: VaultGraph) -> str:
    """High-level creative pulse check."""
    total_notes = len([f for f in VAULT_PATH.rglob("*.md") if _is_within_vault(f)])

    tracks: list[dict] = []
    track_dir = VAULT_PATH / "track-notes"
    if track_dir.exists():
        for f in sorted(track_dir.glob("*.md")):
            if not _is_within_vault(f):
                continue
            mtime = datetime.fromtimestamp(f.stat().st_mtime)
            try:
                text = _safe_read_text(f)
            except Exception:
                continue
            meta = _parse_inline_metadata(text)
            tracks.append({
                "id": f.stem,
                "title": _note_title(text, f.stem),
                "path": str(f.relative_to(VAULT_PATH)),
                "status": meta.get("status", "Unknown"),
                "key": meta.get("key", ""),
                "bpm": meta.get("bpm", ""),
                "genre": meta.get("genre", ""),
                "last_worked": meta.get("last_worked", ""),
                "last_modified": mtime.isoformat(),
                "identity_summary": _identity_summary(meta),
                "session_summary": _session_summary(meta, text),
            })

    patterns: list[str] = []
    pf_dir = VAULT_PATH / "production-flows"
    if pf_dir.exists():
        patterns = sorted(f.stem for f in pf_dir.glob("*.md")
                          if not f.name.startswith(".") and _is_within_vault(f))

    stats = g.get_stats()

    # Intentions
    intentions = _scan_intentions()
    pending_intentions = sum(1 for i in intentions if i["status"] == "pending")
    overdue_intentions = sum(1 for i in intentions if i["overdue"])

    # Detect tracks with expired current sessions
    stale_tracks: list[str] = []
    for t in tracks:
        f = VAULT_PATH / t["path"]
        try:
            expiry = _parse_session_expiry(_safe_read_text(f))
            if not expiry["valid"] and expiry["valid_until"]:
                stale_tracks.append(t["id"])
        except Exception:
            pass

    return json.dumps({
        "vault": str(VAULT_PATH),
        "read_only": READ_ONLY,
        "total_notes": total_notes,
        "active_tracks": len(tracks),
        "tracks": tracks,
        "stale_sessions": stale_tracks,
        "production_patterns": len(patterns),
        "patterns": patterns,
        "link_graph": stats,
        "intentions": {
            "pending": pending_intentions,
            "overdue": overdue_intentions,
            "total": len(intentions),
        },
        "checked_at": datetime.now().isoformat(),
    }, indent=2)


def _handle_read_track_dashboard(g: VaultGraph, arguments: dict) -> str:
    track_id = arguments.get("track", "")
    if not track_id:
        return json.dumps({"error": "track parameter is required"})

    track_path = g.find_track(track_id)
    if not track_path:
        track_dir = VAULT_PATH / "track-notes"
        available = sorted(f.stem for f in track_dir.glob("*.md") if _is_within_vault(f)) if track_dir.exists() else []
        return json.dumps({
            "error": f"No track found matching '{track_id}'.",
            "available_tracks": available,
        })

    f = VAULT_PATH / track_path
    try:
        text = _safe_read_text(f)
    except Exception as e:
        return json.dumps({"error": f"Cannot read {track_path}: {e}"})

    metadata = _parse_inline_metadata(text)
    sections = _extract_sections(text)
    outgoing = g.get_outgoing(track_path)
    backlinks = g.get_backlinks(track_path)

    # Extract session reflections
    session_reflections: list[dict] = []
    for heading, content in sections.items():
        if heading.lower().startswith("session reflection"):
            date_str = heading.replace("Session Reflection — ", "").replace(
                "Session Reflection - ", ""
            )
            session_reflections.append({
                "date": date_str.strip(),
                "preview": content[:300],
            })

    unlinked = _find_unlinked_mentions(text, g, track_path)

    # ── Split identity (what the track IS) from session (where you ARE) ──
    # Pattern from Supermemory: static profile vs dynamic context

    # Parse metadata history for provenance (Pattern 2)
    history = _parse_metadata_history(text)
    history_by_field: dict[str, list[dict]] = defaultdict(list)
    for h in history:
        history_by_field[h["field"]].append(h)

    # Enhance identity fields with provenance when history exists
    def _with_provenance(field: str, current_val: str) -> dict | str:
        changes = history_by_field.get(field, [])
        if not changes:
            return current_val
        latest = changes[-1]
        return {
            "current": current_val,
            "previous": latest["old"],
            "changed": latest["date"],
            "reason": latest["session"],
            "history": changes,
        }

    identity = {
        "status": _with_provenance("status", metadata.get("status", "Unknown")),
        "key": _with_provenance("key", metadata.get("key", "Unknown")),
        "bpm": _with_provenance("bpm", metadata.get("bpm", "")),
        "genre": _with_provenance("genre", metadata.get("genre", "")),
        "started": metadata.get("started") or metadata.get("created", ""),
        "vibe_direction": sections.get("Vibe & Direction", "")[:500],
        "arrangement_sketch": sections.get("Arrangement Sketch", "")[:500],
        "sound_design": sections.get("Sound Design", "")[:500],
        "mix_notes": sections.get("Mix Notes", "")[:500],
        "reference_links": [
            l for l in outgoing if l["target_type"] == "reference"
        ],
        "pattern_links": [
            l for l in outgoing if l["target_type"] == "pattern"
        ],
    }

    # Parse session expiry (Pattern 3)
    expiry = _parse_session_expiry(text)

    session = {
        "last_worked": metadata.get("last_worked", ""),
        "current_working_file": metadata.get("current_working_file", ""),
        "previous_working_file": metadata.get("previous_working_file", ""),
        "current_session": {
            "valid": expiry["valid"],
            "valid_until": expiry["valid_until"],
            "content": expiry["content"][:500] if expiry["content"] else "",
        },
        "session_reflections": session_reflections,
        "next_session_prompts": sections.get("Next Session Prompts", "")[:800],
        "decisions_log": sections.get("Decisions Log", "")[:800],
    }

    return json.dumps({
        # ── New structured split (primary) ──
        "identity": identity,
        "session": session,
        # ── Backward-compatible flat fields ──
        "track_id": Path(track_path).stem,
        "title": _note_title(text, Path(track_path).stem),
        "path": track_path,
        "status": _flat_val(identity["status"]),
        "key": _flat_val(identity["key"]),
        "started": identity["started"],
        "last_worked": session["last_worked"],
        "previous_working_file": session["previous_working_file"],
        "current_working_file": session["current_working_file"],
        "vibe_direction": identity["vibe_direction"],
        "arrangement_sketch": identity["arrangement_sketch"],
        "sound_design": identity["sound_design"],
        "mix_notes": identity["mix_notes"],
        "references_section": sections.get("References", "")[:300],
        "outgoing_links": [
            {"target": l["target"], "title": l["target_title"], "type": l["target_type"]}
            for l in outgoing
        ],
        "backlinks": [
            {"source": bl["source"], "title": bl["source_title"],
             "type": bl["source_type"], "display": bl["display"]}
            for bl in backlinks
        ],
        "session_reflections": session["session_reflections"],
        "next_session_prompts": session["next_session_prompts"],
        "decisions_log": session["decisions_log"],
        "unlinked_mentions": unlinked[:10],
        "checked_at": datetime.now().isoformat(),
    }, indent=2)


def _handle_read_link_graph(g: VaultGraph, arguments: dict) -> str:
    fmt = arguments.get("format", "summary")
    start_node = arguments.get("start_node")
    max_depth = arguments.get("max_depth", 2)

    if start_node:
        resolved = g.resolve_target(start_node) or start_node
        return json.dumps(g.get_neighbourhood(resolved, max_depth), indent=2)

    if fmt == "edges":
        return json.dumps({"edges": g.edges}, indent=2)

    if fmt == "adjacency":
        adj: dict[str, list[str]] = defaultdict(list)
        for e in g.edges:
            adj[e["source"]].append(e["target"])
        return json.dumps({"adjacency": dict(adj)}, indent=2)

    # summary
    return json.dumps(g.get_stats(), indent=2)


def _handle_read_backlinks(g: VaultGraph, arguments: dict) -> str:
    note_path = arguments.get("note_path", "")
    if not note_path:
        return json.dumps({"error": "note_path is required"})

    results = g.get_backlinks(note_path)
    stem = Path(note_path).stem
    if not results:
        results = g.get_backlinks(stem)

    grouped: dict[str, list[dict]] = defaultdict(list)
    for bl in results:
        grouped[bl["source_type"]].append({
            "source": bl["source"],
            "title": bl["source_title"],
            "display": bl["display"],
            "line": bl["line"],
        })

    total = sum(len(v) for v in grouped.values())
    return json.dumps({
        "note_path": note_path,
        "incoming_count": total,
        "backlinks_by_type": dict(grouped),
    }, indent=2)


def _handle_read_search_vault(g: VaultGraph, arguments: dict) -> str:
    query = arguments.get("query", "").strip()
    scope = arguments.get("scope", "all")

    if not query:
        return json.dumps({"error": "query is required"})

    scope_folders: dict[str, list[str]] = {
        "tracks": ["track-notes"],
        "patterns": ["production-flows"],
        "references": ["references"],
        "sessions": ["sessions"],
        "all": [],
    }

    target_folders = scope_folders.get(scope)
    # scope_folders["all"] is empty list → no folder filter

    query_lower = query.lower()
    results: list[dict] = []

    for rel, node in g.nodes.items():
        if target_folders and node["folder"] not in target_folders and node["folder"] != "(root)":
            # "(root)" notes are included in all scopes (e.g. a vault overview note)
            if node["folder"] != "(root)":
                continue

        f = VAULT_PATH / rel
        try:
            text_lower = _safe_read_text(f).lower()
        except Exception:
            continue

        if query_lower not in text_lower:
            continue

        # Score: title match > filename match
        score = 0
        if query_lower in node["title"].lower():
            score += 10
        if query_lower in node["filename"].lower():
            score += 5

        # Build excerpt
        full_text = _safe_read_text(f)
        idx = full_text.lower().find(query_lower)
        start = max(0, idx - 60)
        end = min(len(full_text), idx + len(query) + 60)
        excerpt = "…" + full_text[start:end].replace("\n", " ").strip() + "…"

        # Extract constraint_type from frontmatter (default: "lesson")
        fm = _parse_yaml_frontmatter(full_text)
        constraint_type = fm.get("constraint_type", "lesson")

        results.append({
            "path": rel,
            "title": node["title"],
            "type": node["type"],
            "folder": node["folder"],
            "score": score,
            "excerpt": excerpt,
            "constraint_type": constraint_type,
        })

    results.sort(key=lambda r: (-r["score"], r["path"]))

    return json.dumps({
        "query": query,
        "scope": scope,
        "total_matches": len(results),
        "results": results[:20],
    }, indent=2)


def _handle_write_capture_session(g: VaultGraph, arguments: dict) -> str:
    if READ_ONLY:
        return json.dumps({
            "error": "Server is in read-only mode. "
            "Set CREATIVE_MEMORY_READ_ONLY=false to enable writes."
        })

    track_id = arguments.get("track", "")
    content = arguments.get("content", "")
    session_type = arguments.get("type", "quick_note")

    if not track_id or not content:
        return json.dumps({"error": "track and content are required"})

    track_path = g.find_track(track_id)
    if not track_path:
        track_dir = VAULT_PATH / "track-notes"
        available = sorted(f.stem for f in track_dir.glob("*.md") if _is_within_vault(f)) if track_dir.exists() else []
        return json.dumps({
            "error": f"No track found matching '{track_id}'.",
            "available_tracks": available,
        })

    f = VAULT_PATH / track_path

    # Backup before writing — verified inside the vault; a failed backup
    # blocks the overwrite so the documented guarantee holds.
    backup_error = _backup_before_overwrite(f)
    if backup_error:
        return json.dumps({"error": backup_error})

    today = datetime.now().strftime("%Y-%m-%d")

    # Detect production pattern mentions
    detected_patterns: list[str] = []
    pf_dir = VAULT_PATH / "production-flows"
    if pf_dir.exists():
        for pf in sorted(pf_dir.glob("*.md")):
            if pf.name.startswith(".") or not _is_within_vault(pf):
                continue
            keywords = pf.stem.replace("-", " ")
            if keywords.lower() in content.lower():
                detected_patterns.append(pf.stem)

    # Build session entry
    pattern_links = ""
    if detected_patterns:
        pattern_links = "\n**Detected patterns:** " + ", ".join(
            f"[[{p}]]" for p in detected_patterns
        )

    attribution = (
        f"— {ATTRIBUTION}, captured via Creative Memory MCP"
        if ATTRIBUTION
        else "— captured via Creative Memory MCP"
    )

    entry = (
        f"\n\n## Session Note — {today}\n\n"
        f"{content.strip()}"
        f"{pattern_links}\n"
        f"\n{attribution}\n"
    )

    try:
        current = _safe_read_text(f)
    except Exception as e:
        return json.dumps({"error": f"Cannot read {track_path}: {e}"})

    # Bump the **Last worked:** metadata field so momentum scoring stays accurate.
    # This is the primary timestamp that read_next_actions relies on.
    # Match the starter-template placeholder (YYYY-MM-DD) as well as real dates.
    last_worked_pattern = re.compile(
        r'\*\*Last worked:\*\* (?:\d{4}-\d{2}-\d{2}|YYYY-MM-DD)'
    )
    if last_worked_pattern.search(current):
        current = last_worked_pattern.sub(
            f'**Last worked:** {today}', current, count=1
        )
    else:
        # Track note doesn't have a Last worked field yet — add it after Status
        status_pattern = re.compile(r'(\*\*Status:.*\*\*\n)')
        if status_pattern.search(current):
            current = status_pattern.sub(
                lambda m: m.group(1) + f'**Last worked:** {today}\n', current, count=1
            )
        else:
            # Fallback: insert after the top-level title (single '# ', not '## ')
            title_pattern = re.compile(r'(^# .+\n)', re.MULTILINE)
            if title_pattern.search(current):
                current = title_pattern.sub(
                    lambda m: m.group(1) + f'\n**Last worked:** {today}\n',
                    current, count=1,
                )

    # If today already has a session heading on this track, append under it
    # instead of creating a second heading for the same calendar day.
    existing_heading_re = re.compile(
        rf'^##\s+Session(?:\s+(?:Note|Wrapup|Reflection))?\s*[—–-]?\s*{re.escape(today)}\b',
        re.MULTILINE,
    )
    existing_match = existing_heading_re.search(current)
    if not existing_match:
        # Fresh note copied from the starter template: a placeholder heading
        # `## Session Note — YYYY-MM-DD` is today's section once dated.
        placeholder_heading_re = re.compile(
            r'^##\s+Session(?:\s+(?:Note|Wrapup|Reflection))?\s*[—–-]?\s*YYYY-MM-DD\b',
            re.MULTILINE,
        )
        placeholder_match = placeholder_heading_re.search(current)
        if placeholder_match:
            dated = current[placeholder_match.start():placeholder_match.end()].replace(
                "YYYY-MM-DD", today
            )
            current = (
                current[:placeholder_match.start()]
                + dated
                + current[placeholder_match.end():]
            )
            existing_match = existing_heading_re.search(current)
    merged_into_existing = False
    if existing_match:
        next_heading = re.search(r'^##\s+', current[existing_match.end():], re.MULTILINE)
        insert_at = (
            existing_match.end() + next_heading.start()
            if next_heading else len(current)
        )
        addition = f"{content.strip()}{pattern_links}\n\n{attribution}\n"
        before = current[:insert_at].rstrip()
        after = current[insert_at:]
        if after:
            new_text = before + "\n\n" + addition + "\n" + after.lstrip("\n")
        else:
            new_text = before + "\n\n" + addition
        merged_into_existing = True
    else:
        new_text = current.rstrip() + entry

    try:
        _safe_write_text(f, new_text)
    except Exception as e:
        return json.dumps({"error": f"Cannot write to {track_path}: {e}"})

    # Clear the capture_pending flag so the agent knows the session was
    # persisted. Best-effort — skip if session-state file is absent.
    _write_session_state(track_id, capture_pending=False)

    return json.dumps({
        "ok": True,
        "track_path": track_path,
        "session_date": today,
        "type": session_type,
        "detected_patterns": detected_patterns,
        "merged_into_existing_section": merged_into_existing,
        "message": f"Session captured to {track_path}.",
    }, indent=2)


def _write_session_state(track_id: str, *, capture_pending: bool) -> str | None:
    """Write meta/session-state.json — lightweight capture-needed marker.

    Decoupled from the timer so informal sessions (no timer started) still
    get orphan-detection coverage. Returns None on success or an error message.
    """
    (VAULT_PATH / "meta").mkdir(parents=True, exist_ok=True)
    try:
        _safe_write_text(
            VAULT_PATH / "meta" / "session-state.json",
            json.dumps({
                "track_id": track_id,
                "capture_pending": capture_pending,
                "since": datetime.now().isoformat(),
            }, indent=2),
        )
    except Exception as exc:
        return str(exc)
    return None


def _check_orphan_session() -> str | None:
    """Return a warning string if a previous session was never captured."""
    state_file = VAULT_PATH / "meta" / "session-state.json"
    if not state_file.exists():
        return None
    try:
        state = json.loads(_safe_read_text(state_file))
        if state.get("capture_pending"):
            orphan_track = state.get("track_id", "unknown")
            return (
                f"⚠️ Unsaved session for [{orphan_track}] — "
                f"capture before starting new? (Use write_capture_session)"
            )
    except Exception:
        pass
    return None


def _handle_mark_session_pending(g: VaultGraph, arguments: dict) -> str:
    """Mark that a session needs capturing — no timer required.

    For informal sessions where the producer says 'I just worked on X' without
    ever starting a timer.  Sets meta/session-state.json so the orphan
    detection safety net can fire if write_capture_session is never called.

    If called when a capture is already pending for a different track,
    the response includes a warning so the agent can reconcile.
    """
    track = arguments.get("track", "")
    if not track:
        return json.dumps({"error": "track is required"})
    track_path = g.find_track(track)
    track_id = Path(track_path).stem if track_path else track

    # Check for existing orphan
    orphan_warning = _check_orphan_session()

    state_error = _write_session_state(track_id, capture_pending=True)
    if state_error:
        return json.dumps({"error": f"Cannot write session state: {state_error}"})

    result = {
        "status": "marked",
        "track_id": track_id,
        "capture_pending": True,
        "message": (
            f"Session capture pending for [{track_id}]. "
            f"Call write_capture_session to persist."
        ),
    }
    if orphan_warning:
        result["warning"] = orphan_warning
    return json.dumps(result, indent=2)


def _handle_log_session(g: VaultGraph, arguments: dict) -> str:
    """Append a lightweight session-log entry to meta/session-log.md.

    Designed for the post-session handoff to a collaborator or another
    session.  3-5 bullet points covering: what worked, what didn't, what
    surprised us, anything a collaborator should know.  No narrative — short
    bullets a reader can scan in seconds.
    """
    track = arguments.get("track", "")
    bullets = arguments.get("bullets", "")

    if not bullets.strip():
        return json.dumps({"error": "bullets is required"}, indent=2)

    log_path = VAULT_PATH / "meta" / "session-log.md"
    (VAULT_PATH / "meta").mkdir(parents=True, exist_ok=True)

    today = datetime.now().strftime("%Y-%m-%d")
    now_time = datetime.now().strftime("%H:%M")

    # Build entry
    header = f"## {today} {now_time}"
    if track:
        track_path = g.find_track(track)
        track_id = Path(track_path).stem if track_path else track
        header += f" — {track_id}"

    entry = f"\n\n{header}\n\n{bullets.strip()}\n"

    try:
        existing = _safe_read_text(log_path) if log_path.exists() else ""
        _safe_write_text(log_path, existing.rstrip() + entry)
    except Exception as e:
        return json.dumps({"error": f"Cannot write session log: {e}"})

    return json.dumps({
        "ok": True,
        "appended_to": "meta/session-log.md",
        "entry_header": header,
    }, indent=2)


# ═══════════════════════════════════════════════════════════════════════
# Phase 2 Handlers — Graph Intelligence
# ═══════════════════════════════════════════════════════════════════════


def _find_note_by_name(g: VaultGraph, name: str, folder: str = "") -> str | None:
    """Find a note by name, optionally restricted to a folder. Tries stem, then title."""
    name_lower = name.lower().replace("-", " ")
    # 1. Exact stem match in folder
    for rel, node in g.nodes.items():
        if folder and node["folder"] != folder:
            continue
        if node["filename"].lower() == name.lower():
            return rel
        if node["filename"].lower().replace("-", " ") == name_lower:
            return rel
    # 2. Substring match in stem
    for rel, node in g.nodes.items():
        if folder and node["folder"] != folder:
            continue
        if name.lower() in node["filename"].lower():
            return rel
    # 3. Title match
    for rel, node in g.nodes.items():
        if folder and node["folder"] != folder:
            continue
        if name.lower() in node["title"].lower():
            return rel
    return None


def _get_all_track_metadata(g: VaultGraph) -> list[dict]:
    """Parse inline metadata from all track notes."""
    tracks: list[dict] = []
    for rel, node in g.nodes.items():
        if node["type"] != "track":
            continue
        try:
            text = _safe_read_text(VAULT_PATH / rel)
        except Exception:
            continue
        meta = _parse_inline_metadata(text)
        tracks.append({
            "path": rel,
            "id": node["filename"],
            "title": node["title"],
            "status": meta.get("status", "Unknown"),
            "key": meta.get("key", ""),
            "started": meta.get("started") or meta.get("created", ""),
            "last_worked": meta.get("last_worked", ""),
            "last_modified": node["mtime"],
        })
    return tracks


def _handle_read_patterns(g: VaultGraph, arguments: dict) -> str:
    """List production patterns with which tracks use them."""
    results: list[dict] = []
    pf_dir = VAULT_PATH / "production-flows"
    if not pf_dir.exists():
        return json.dumps({"patterns": [], "message": "No production-flows/ folder found."}, indent=2)

    for pf in sorted(pf_dir.glob("*.md")):
        if pf.name.startswith(".") or not _is_within_vault(pf):
            continue
        rel = str(pf.relative_to(VAULT_PATH))
        node = g.nodes.get(rel, {})
        # Find tracks that link to this pattern
        backlinks = g.get_backlinks(rel)
        used_by = []
        for bl in backlinks:
            if bl["source_type"] == "track":
                # Get track status
                try:
                    t_text = _safe_read_text(VAULT_PATH / bl["source"])
                    t_meta = _parse_inline_metadata(t_text)
                    t_status = t_meta.get("status", "Unknown")
                except Exception:
                    t_status = "Unknown"
                used_by.append({
                    "track": Path(bl["source"]).stem,
                    "title": bl["source_title"],
                    "status": t_status,
                })

        results.append({
            "name": pf.stem,
            "title": node.get("title", pf.stem),
            "path": rel,
            "used_by_count": len(used_by),
            "used_by": used_by,
        })

    return json.dumps({
        "pattern_count": len(results),
        "patterns": results,
    }, indent=2)


def _handle_read_cross_track_query(g: VaultGraph, arguments: dict) -> str:
    """Find tracks sharing a pattern, reference, technique, key, or status."""
    pattern = arguments.get("pattern", "")
    qtype = arguments.get("type", "pattern")

    if not pattern:
        return json.dumps({"error": "pattern parameter is required"})

    results: list[dict] = []

    if qtype == "pattern":
        # Find the pattern doc, then find tracks that link to it
        pattern_path = _find_note_by_name(g, pattern, "production-flows")
        if not pattern_path:
            return json.dumps({
                "error": f"No pattern found matching '{pattern}'.",
                "available_patterns": [
                    n["filename"] for r, n in g.nodes.items()
                    if n["type"] == "pattern"
                ],
            })
        backlinks = g.get_backlinks(pattern_path)
        for bl in backlinks:
            if bl["source_type"] == "track":
                try:
                    t_text = _safe_read_text(VAULT_PATH / bl["source"])
                    t_meta = _parse_inline_metadata(t_text)
                except Exception:
                    t_meta = {}
                results.append({
                    "track": Path(bl["source"]).stem,
                    "title": bl["source_title"],
                    "status": t_meta.get("status", "Unknown"),
                    "key": t_meta.get("key", ""),
                    "last_worked": t_meta.get("last_worked", ""),
                    "match_type": "wikilink",
                })

    elif qtype == "reference":
        ref_path = _find_note_by_name(g, pattern, "references")
        if not ref_path:
            return json.dumps({
                "error": f"No reference found matching '{pattern}'.",
            })
        backlinks = g.get_backlinks(ref_path)
        for bl in backlinks:
            if bl["source_type"] == "track":
                try:
                    t_text = _safe_read_text(VAULT_PATH / bl["source"])
                    t_meta = _parse_inline_metadata(t_text)
                except Exception:
                    t_meta = {}
                results.append({
                    "track": Path(bl["source"]).stem,
                    "title": bl["source_title"],
                    "status": t_meta.get("status", "Unknown"),
                    "key": t_meta.get("key", ""),
                    "last_worked": t_meta.get("last_worked", ""),
                    "match_type": "wikilink",
                })

    elif qtype == "technique":
        # Search track content for the technique keyword
        pattern_lower = pattern.lower()
        all_tracks = _get_all_track_metadata(g)
        for t in all_tracks:
            try:
                text = _safe_read_text(VAULT_PATH / t["path"]).lower()
            except Exception:
                continue
            if pattern_lower in text:
                # Find the matching context
                idx = text.find(pattern_lower)
                start = max(0, idx - 40)
                end = min(len(text), idx + len(pattern) + 40)
                excerpt = "…" + _safe_read_text(VAULT_PATH / t["path"])[start:end].replace("\n", " ").strip() + "…"
                results.append({
                    "track": t["id"],
                    "title": t["title"],
                    "status": t["status"],
                    "key": t["key"],
                    "last_worked": t["last_worked"],
                    "match_type": "content",
                    "excerpt": excerpt,
                })

    elif qtype in ("key", "status"):
        all_tracks = _get_all_track_metadata(g)
        for t in all_tracks:
            val = t.get(qtype, "").lower()
            if pattern.lower() in val:
                results.append({
                    "track": t["id"],
                    "title": t["title"],
                    "status": t["status"],
                    "key": t["key"],
                    "last_worked": t["last_worked"],
                    "match_type": qtype,
                })

    return json.dumps({
        "query": pattern,
        "type": qtype,
        "match_count": len(results),
        "matches": results,
    }, indent=2)


def _handle_read_link_health(g: VaultGraph, arguments: dict) -> str:
    """Comprehensive link graph audit."""
    # Broken links
    broken: list[dict] = []
    seen_broken: set[tuple[str, str]] = set()
    for edge in g.edges:
        resolved = g.resolve_target(edge["target"])
        if resolved is None:
            key = (edge["source"], edge["target"])
            if key not in seen_broken:
                seen_broken.add(key)
                broken.append({
                    "source": edge["source"],
                    "broken_target": edge["target"],
                    "line": edge["line"],
                })

    # Orphans (no incoming links)
    incoming_stems: set[str] = set()
    for edge in g.edges:
        resolved = g.resolve_target(edge["target"])
        if resolved:
            incoming_stems.add(Path(resolved).stem)
        incoming_stems.add(Path(edge["target"]).stem)

    orphans: list[str] = []
    for rel, node in g.nodes.items():
        stem = Path(rel).stem
        if stem not in incoming_stems:
            orphans.append(rel)

    # Dead-ends (no outgoing links)
    sources_with_links: set[str] = {e["source"] for e in g.edges}
    dead_ends: list[str] = []
    for rel in g.nodes:
        if rel not in sources_with_links:
            dead_ends.append(rel)

    # Most-linked-to (incoming link counts, resolved)
    incoming_counts: dict[str, int] = defaultdict(int)
    for edge in g.edges:
        resolved = g.resolve_target(edge["target"])
        key = resolved or edge["target"]
        incoming_counts[key] += 1
    most_linked = sorted(incoming_counts.items(), key=lambda x: -x[1])[:10]

    # Density stats
    total_notes = len(g.nodes)
    notes_with_outgoing = len(sources_with_links)
    total_edges = len(g.edges)
    avg_outgoing = total_edges / max(total_notes, 1)

    return json.dumps({
        "broken_links": broken,
        "broken_count": len(broken),
        "orphans": orphans,
        "orphan_count": len(orphans),
        "dead_ends": dead_ends,
        "dead_end_count": len(dead_ends),
        "most_linked_to": [
            {"note": n, "incoming": c,
             "title": g.nodes.get(n, {}).get("title", ""),
             "type": g.nodes.get(n, {}).get("type", "")}
            for n, c in most_linked
        ],
        "density": {
            "total_notes": total_notes,
            "notes_with_outgoing_links": notes_with_outgoing,
            "notes_without_outgoing_links": total_notes - notes_with_outgoing,
            "total_edges": total_edges,
            "avg_outgoing_links_per_note": round(avg_outgoing, 2),
            "link_coverage_pct": round(100 * notes_with_outgoing / max(total_notes, 1), 1),
        },
    }, indent=2)


def _handle_read_find_orphans(g: VaultGraph, arguments: dict) -> str:
    """List orphan notes with suggested parent notes."""
    folder = arguments.get("folder", "")

    # Find orphans (no incoming links)
    incoming_stems: set[str] = set()
    for edge in g.edges:
        resolved = g.resolve_target(edge["target"])
        if resolved:
            incoming_stems.add(Path(resolved).stem)
        incoming_stems.add(Path(edge["target"]).stem)

    orphan_list: list[dict] = []
    for rel, node in g.nodes.items():
        if folder and node["folder"] != folder:
            continue
        stem = Path(rel).stem
        if stem not in incoming_stems:
            # Suggest parent notes: notes that mention this orphan's title
            suggested_parents: list[dict] = []
            title_lower = node["title"].lower()
            for rel2, node2 in g.nodes.items():
                if rel2 == rel:
                    continue
                if folder and node2["folder"] != folder:
                    continue
                try:
                    text = _safe_read_text(VAULT_PATH / rel2).lower()
                except Exception:
                    continue
                if title_lower in text and len(title_lower) > 7:
                    suggested_parents.append({
                        "path": rel2,
                        "title": node2["title"],
                        "type": node2["type"],
                    })
            orphan_list.append({
                "path": rel,
                "title": node["title"],
                "type": node["type"],
                "folder": node["folder"],
                "suggested_parents": suggested_parents[:5],
            })

    return json.dumps({
        "orphan_count": len(orphan_list),
        "folder_filter": folder or "(all)",
        "orphans": orphan_list,
    }, indent=2)


def _handle_read_suggest_links(g: VaultGraph, arguments: dict) -> str:
    """Find unlinked mentions with substring matching and confidence scoring."""
    note_path = arguments.get("note_path", "")
    auto_fix = arguments.get("auto_fix", False)

    if not note_path:
        return json.dumps({"error": "note_path is required"})

    # Resolve the note path
    resolved = g.resolve_target(note_path) or note_path
    if resolved not in g.nodes:
        return json.dumps({"error": f"Note not found: {note_path}"})

    f = VAULT_PATH / resolved
    try:
        text = _safe_read_text(f)
    except Exception as e:
        return json.dumps({"error": f"Cannot read {resolved}: {e}"})

    text_lower = text.lower()

    # Build set of already-linked stems
    linked_stems: set[str] = set()
    for edge in g.edges:
        if edge["source"] == resolved:
            linked_stems.add(Path(edge["target"]).stem.lower())

    # Find unlinked mentions
    suggestions: list[dict] = []
    source_stem = Path(resolved).stem.lower()

    for rel, node in g.nodes.items():
        stem = node["filename"]
        stem_lower = stem.lower()

        # Skip self, already linked, short stems, and source stem
        if rel == resolved or len(stem) < 6 or stem_lower in linked_stems:
            continue
        if stem_lower == source_stem:
            continue

        # Skip infrastructure notes (templates, meta) — link suggestions
        # should be creative-domain notes
        if node["type"] in ("template", "meta"):
            continue

        # Check if stem appears as substring in text
        confidence = 0
        match_type = ""

        # Exact hyphenated stem match (e.g. "example-pattern-stem")
        if stem_lower in text_lower:
            confidence = 90
            match_type = "exact_stem"
        else:
            # Try hyphenated parts independently
            parts = stem.replace("-", " ").split()
            if len(parts) >= 2:
                matched_parts = sum(1 for p in parts if len(p) >= 5 and p.lower() in text_lower)
                if matched_parts >= 2:
                    confidence = 60 + (matched_parts * 10)
                    match_type = "partial_stem"
                elif matched_parts == 1 and len(parts[0]) >= 7:
                    confidence = 40
                    match_type = "single_part"

            # Try title words
            if confidence == 0:
                title_words = [w.strip("#*[]()|").lower() for w in node["title"].split()
                               if len(w) > 6]
                matched_words = sum(1 for w in title_words if w in text_lower)
                if matched_words >= 2:
                    confidence = 30 + (matched_words * 5)
                    match_type = "title_words"

        if confidence > 0:
            # Find the matching context
            idx = text_lower.find(stem_lower)
            if idx < 0 and match_type == "partial_stem":
                idx = text_lower.find(parts[0].lower())
            if idx < 0:
                idx = 0
            start = max(0, idx - 30)
            end = min(len(text), idx + len(stem) + 30)
            context = text[start:end].replace("\n", " ").strip()

            suggestions.append({
                "suggested_target": rel,
                "suggested_title": node["title"],
                "target_type": node["type"],
                "confidence": confidence,
                "match_type": match_type,
                "context": f"…{context}…",
            })

    # Sort by confidence desc
    suggestions.sort(key=lambda s: -s["confidence"])

    # Auto-fix: add wikilinks
    applied: list[str] = []
    if auto_fix and suggestions:
        if READ_ONLY:
            return json.dumps({
                "error": "auto_fix requires CREATIVE_MEMORY_READ_ONLY=false.",
                "suggestions_found": len(suggestions),
            })

        # Add high-confidence suggestions as wikilinks at first mention
        new_text = text
        for s in suggestions:
            if s["confidence"] < 70:
                continue
            target_stem = Path(s["suggested_target"]).stem
            link = f"[[{target_stem}]]"
            if link not in new_text:
                # Find first occurrence of the stem in text and add a wikilink after it
                stem_lower = target_stem.lower()
                idx = new_text.lower().find(stem_lower)
                if idx >= 0:
                    end_idx = idx + len(target_stem)
                    new_text = new_text[:end_idx] + f" (see {link})" + new_text[end_idx:]
                    applied.append(target_stem)

        if applied:
            # Backup only when there is an actual write; a failed backup blocks it
            backup_error = _backup_before_overwrite(f)
            if backup_error:
                return json.dumps({"error": backup_error})
            try:
                _safe_write_text(f, new_text)
            except Exception as e:
                return json.dumps({"error": f"Failed to write: {e}"})

    return json.dumps({
        "note_path": resolved,
        "suggestions_found": len(suggestions),
        "suggestions": suggestions[:15],
        "auto_fix_applied": applied if auto_fix else None,
    }, indent=2)


# ═══════════════════════════════════════════════════════════════════════
# Phase 3 Handlers — Guidance & Intelligence
# ═══════════════════════════════════════════════════════════════════════



# ═══════════════════════════════════════════════════════════════════════
# Session Timer Handlers
# ═══════════════════════════════════════════════════════════════════════

def _handle_start_session_timer(g: VaultGraph, arguments: dict) -> str:
    """Start a session timer for a track. Writes meta/session-timer.json.

    Creates a small state file with start time, planned duration, and track ID.
    Companion to check_session_timer — together they give session-level time
    awareness without background processes.

    Also writes meta/session-state.json (capture_pending=true) so the orphan-
    detection safety net works regardless of whether the timer was started.
    The timer file is deliberately tiny (~200 bytes) — it's a pointer, not a log.
    """
    track = arguments.get("track", "")
    if not track:
        return json.dumps({"error": "track is required"})
    try:
        duration_minutes = int(arguments.get("duration_minutes", 15))
    except (TypeError, ValueError):
        return json.dumps({"error": "duration_minutes must be an integer"})
    if duration_minutes <= 0:
        return json.dumps({"error": "duration_minutes must be positive"})

    # Resolve track ID
    track_path = g.find_track(track)
    track_id = Path(track_path).stem if track_path else track

    # Check for orphaned capture from a previous session
    orphan_warning = _check_orphan_session()

    now = datetime.now()
    timer_data = {
        "track_id": track_id,
        "started_at": now.isoformat(),
        "planned_minutes": duration_minutes,
    }

    # Ensure meta/ exists; boundary-checked so a symlinked meta/ cannot
    # redirect bookkeeping writes outside the vault.
    (VAULT_PATH / "meta").mkdir(parents=True, exist_ok=True)
    try:
        _safe_write_text(
            VAULT_PATH / "meta" / "session-timer.json",
            json.dumps(timer_data, indent=2),
        )
    except Exception as e:
        return json.dumps({"error": f"Cannot write session timer: {e}"})

    # Also mark session-state: a capture is pending for this track
    _write_session_state(track_id, capture_pending=True)

    ends_at = now + timedelta(minutes=duration_minutes)
    result = {
        "status": "started",
        "track_id": track_id,
        "started_at": now.strftime("%H:%M:%S"),
        "planned_minutes": duration_minutes,
        "ends_at": ends_at.strftime("%H:%M:%S"),
    }
    if orphan_warning:
        result["warning"] = orphan_warning
    return json.dumps(result, indent=2)


def _handle_check_session_timer(g: VaultGraph, arguments: dict) -> str:
    """Check the current session timer state.

    Reads meta/session-timer.json and computes elapsed vs planned.
    Returns a human-readable status: 'active' (plenty of time),
    'ending' (≤3 min remaining), or 'over' (past planned duration).

    If no timer is running, returns running=false with a helpful message.
    """
    timer_file = VAULT_PATH / "meta" / "session-timer.json"

    if not timer_file.exists():
        return json.dumps({
            "running": False,
            "message": (
                "No session timer is running. "
                "Use start_session_timer to begin one."
            ),
        }, indent=2)

    try:
        timer_data = json.loads(_safe_read_text(timer_file))
    except Exception as e:
        return json.dumps({"error": f"Cannot read session timer: {e}"})
    started_at = datetime.fromisoformat(timer_data["started_at"])
    planned_minutes = timer_data.get("planned_minutes", 15)
    track_id = timer_data.get("track_id", "unknown")

    now = datetime.now()
    elapsed = now - started_at
    elapsed_minutes = round(elapsed.total_seconds() / 60, 1)
    remaining_minutes = round(planned_minutes - elapsed_minutes, 1)
    over_by = round(max(0, elapsed_minutes - planned_minutes), 1)

    if over_by > 0:
        status = "over"
    elif remaining_minutes <= 3:
        status = "ending"
    else:
        status = "active"

    return json.dumps({
        "running": True,
        "track_id": track_id,
        "started_at": started_at.strftime("%H:%M:%S"),
        "elapsed_minutes": elapsed_minutes,
        "planned_minutes": planned_minutes,
        "remaining_minutes": max(0, remaining_minutes),
        "over_by_minutes": over_by if over_by > 0 else 0,
        "status": status,
    }, indent=2)


def _handle_read_creativity_streak(g: VaultGraph, arguments: dict) -> str:
    """Compute creativity streak from session dates across all track notes.

    Scans all track notes for session dates using the shared
    session_dates() rule (session headings only — Decisions Log dates do
    not count as sessions), deduplicates across tracks (same day = 1
    session), and calculates current and longest consecutive-day streaks.

    This is a computed view, not a stored artifact — the source of truth is
    the session dates in track notes. No manual maintenance needed.
    """
    now = datetime.now().date()

    # Collect all session dates from all track notes (single source of truth)
    all_dates: set[str] = set()
    tracks_breakdown: list[dict] = []

    for rel, node in g.nodes.items():
        if node["type"] != "track":
            continue
        try:
            text = _safe_read_text(VAULT_PATH / rel)
        except Exception:
            continue
        dates = session_dates(text)
        if not dates:
            continue
        all_dates.update(dates)
        tracks_breakdown.append({
            "track": node["filename"],
            "title": node["title"],
            "session_days": len(dates),
            "dates": sorted(dates),
        })

    if not all_dates:
        return json.dumps({
            "current_streak": 0,
            "longest_streak": 0,
            "total_session_days": 0,
            "session_dates": [],
            "message": "No session dates found in any track notes. Start creating!",
        }, indent=2)

    # Sort dates ascending
    sorted_dates = sorted(
        all_dates,
        key=lambda d: datetime.strptime(d, "%Y-%m-%d").date(),
    )
    date_objs = [datetime.strptime(d, "%Y-%m-%d").date() for d in sorted_dates]

    # Find consecutive runs
    from datetime import timedelta

    runs: list[list[str]] = []
    current_run: list[str] = [sorted_dates[0]]

    for i in range(1, len(sorted_dates)):
        prev_date = date_objs[i - 1]
        curr_date = date_objs[i]
        if (curr_date - prev_date).days == 1:
            current_run.append(sorted_dates[i])
        else:
            runs.append(current_run)
            current_run = [sorted_dates[i]]
    runs.append(current_run)  # Don't forget the last run

    # Current streak: if the most recent date is today or yesterday,
    # count the run that ends at the most recent date
    most_recent_date = date_objs[-1]
    days_since_last = (now - most_recent_date).days

    current_streak = 0
    current_streak_dates: list[str] = []

    if days_since_last <= 1:
        # The most recent run is the current streak
        current_streak = len(runs[-1])
        current_streak_dates = runs[-1]
    # else: streak is broken, current_streak stays 0

    # Longest streak
    longest_run = max(runs, key=len)
    longest_streak = len(longest_run)

    return json.dumps({
        "current_streak": current_streak,
        "current_streak_dates": current_streak_dates,
        "current_streak_active": days_since_last <= 1,
        "days_since_last_session": days_since_last,
        "most_recent_date": sorted_dates[-1],
        "longest_streak": longest_streak,
        "longest_streak_dates": longest_run,
        "total_session_days": len(all_dates),
        "all_dates": sorted_dates,
        "by_track": tracks_breakdown,
        "checked_at": now.isoformat(),
    }, indent=2)


# ═══════════════════════════════════════════════════════════════════════
# Pillar Zero — Intentions & Commitments
# ═══════════════════════════════════════════════════════════════════════

_YAML_KV_RE = re.compile(r"^([a-z_]+):\s*(.+)$", re.IGNORECASE)


_YAML_PLAIN_SAFE_RE = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9 _./()+\-]*$')


def _yaml_scalar(value: str) -> str:
    """Render a string scalar, quoting only when plain YAML would be unsafe.

    Leaf free-text fields (author, resolution) may contain colons, quotes or
    other YAML-significant characters — JSON-quote them so Obsidian's parser
    stays happy. Simple values like ``test-agent`` stay unquoted. Newlines are
    flattened to spaces.
    """
    text = " ".join(str(value).splitlines()).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ('"', "'"):
        text = text[1:-1]
    if not text:
        return ""
    if _YAML_PLAIN_SAFE_RE.fullmatch(text):
        return text
    return json.dumps(text, ensure_ascii=False)


def _parse_yaml_frontmatter(text: str) -> dict[str, str]:
    """Parse simple YAML frontmatter between --- delimiters.

    Handles the key: value format used by intention notes without
    requiring PyYAML. Returns empty dict if no frontmatter found.

    If multiple ``---`` blocks exist (Obsidian metadata + user frontmatter),
    prefers the block that contains ``type:`` or the largest non-empty block.
    """
    lines = text.split("\n")

    # Find all --- delimited blocks
    blocks: list[dict[str, str]] = []
    in_block = False
    current_block: dict[str, str] = {}

    for line in lines:
        stripped = line.strip()
        if stripped == "---":
            if in_block and current_block:
                blocks.append(current_block)
                current_block = {}
            in_block = not in_block
            continue
        if in_block:
            m = _YAML_KV_RE.match(stripped)
            if m:
                current_block[m.group(1).strip().lower()] = m.group(2).strip()

    if in_block and current_block:
        blocks.append(current_block)

    if not blocks:
        return {}

    # Prefer block with 'type' key (intention frontmatter), then largest
    for block in blocks:
        if "type" in block:
            return block
    return max(blocks, key=len)


def _scan_intentions() -> list[dict]:
    """Scan the vault's intentions/ directory for intention notes.

    An intention note is a markdown file with YAML frontmatter that
    includes ``type: intention``. Returns all intentions sorted by
    status (pending/overdue → done) then by due date.
    """
    intentions_dir = VAULT_PATH / "intentions"
    if not intentions_dir.exists():
        return []

    now = datetime.now()
    results: list[dict] = []

    for f in sorted(intentions_dir.glob("*.md")):
        if not _is_within_vault(f):
            continue
        try:
            text = _safe_read_text(f)
        except Exception:
            continue

        fm = _parse_yaml_frontmatter(text)
        if fm.get("type", "").lower() != "intention":
            continue

        # Determine if overdue
        due_str = fm.get("due", "")
        overdue = False
        due_dt = None
        if due_str:
            try:
                due_dt = datetime.fromisoformat(due_str)
                # Handle timezone-aware vs naive comparison
                due_naive = due_dt.replace(tzinfo=None) if due_dt.tzinfo else due_dt
                overdue = due_naive < now and fm.get("status", "").lower() == "pending"
            except ValueError:
                pass

        # Extract body (after frontmatter)
        body = ""
        lines = text.split("\n")
        in_body = False
        fm_closed = False
        for line in lines:
            if line.strip() == "---":
                if not fm_closed:
                    fm_closed = True
                    continue
                else:
                    in_body = False  # second ---, skip it
                    continue
            if fm_closed:
                in_body = True
            if in_body:
                body += line + "\n"

        # Pull wikilinks from body
        wikilinks = [m.group(1) for m in _WIKILINK_RE.finditer(body)]

        # Preview: first non-empty, non-heading line of body
        preview = ""
        for bline in body.strip().split("\n"):
            stripped = bline.strip()
            if stripped and not stripped.startswith("#"):
                preview = stripped[:200]
                break

        results.append({
            "path": str(f.relative_to(VAULT_PATH)),
            "title": f.stem,
            "status": fm.get("status", "unknown"),
            "created": fm.get("created", ""),
            "due": due_str,
            "overdue": overdue,
            "recurrence": fm.get("recurrence", "once"),
            "author": fm.get("author", ""),
            "preview": preview,
            "wikilinks": wikilinks,
            "resolved_at": fm.get("resolved_at", ""),
        })

    # Sort: pending/overdue first, then by due date, then done
    def _sort_key(item: dict) -> tuple:
        status_order = {"pending": 0, "overdue": 0, "unknown": 1, "done": 3, "cancelled": 3}
        if item["overdue"]:
            status_rank = -1  # overdue trumps all
        else:
            status_rank = status_order.get(item["status"], 2)
        return (status_rank, item["due"] or "9999")

    results.sort(key=_sort_key)
    return results


def _handle_read_intentions(g: VaultGraph, arguments: dict) -> str:
    """Read all intentions from the vault.

    Optional filter: ``status`` (pending, done, cancelled, all).
    Defaults to ``status=pending`` — shows active intentions only.
    """
    status_filter = arguments.get("status", "pending").lower()
    all_intentions = _scan_intentions()

    if status_filter != "all":
        if status_filter == "active":
            all_intentions = [i for i in all_intentions
                              if i["status"] in ("pending",) or i["overdue"]]
        else:
            all_intentions = [i for i in all_intentions
                              if i["status"] == status_filter or
                              (status_filter == "pending" and i["overdue"])]

    pending = sum(1 for i in all_intentions if i["status"] == "pending")
    overdue = sum(1 for i in all_intentions if i["overdue"])
    done = sum(1 for i in all_intentions if i["status"] == "done")

    return json.dumps({
        "total": len(all_intentions),
        "pending": pending,
        "overdue": overdue,
        "done": done,
        "intentions": all_intentions,
        "checked_at": datetime.now().isoformat(),
    }, indent=2)


def _handle_write_intention(g: VaultGraph, arguments: dict) -> str:
    """Create a new intention note in the vault's intentions/ directory.

    Required: ``title``. Optional: ``description``, ``due`` (ISO timestamp),
    ``recurrence`` (once/daily/weekly/reactive), ``author`` (optional).

    Generates a date-stamped filename slug with correct YAML frontmatter.
    """
    if READ_ONLY:
        return json.dumps({
            "error": "Server is in read-only mode. "
            "Set CREATIVE_MEMORY_READ_ONLY=false to enable writes."
        })

    title = arguments.get("title", "").strip()
    description = arguments.get("description", "").strip()
    due = arguments.get("due", "")
    recurrence = arguments.get("recurrence", "once")
    author = (arguments.get("author") or "").strip() or AUTHOR_DEFAULT

    if not title:
        return json.dumps({"error": "title is required"})

    # Generate filename slug from title
    slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
    if not slug:
        return json.dumps({"error": "Could not generate valid filename from title"})

    intentions_dir = VAULT_PATH / "intentions"
    intentions_dir.mkdir(parents=True, exist_ok=True)

    try:
        f = _resolve_vault_path(f"intentions/{slug}.md")
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
    if f.exists():
        return json.dumps({
            "error": f"An intention with slug '{slug}' already exists. "
            f"Use a different title or resolve/delete the existing one first.",
            "existing_path": str(f.relative_to(VAULT_PATH.resolve())),
        })

    now_iso = datetime.now().isoformat()

    # Build frontmatter — match the exact format _scan_intentions expects
    fm_lines = [
        "---",
        "type: intention",
        "status: pending",
        f"created: {now_iso}",
    ]
    if due:
        fm_lines.append(f"due: {due}")
    fm_lines.append(f"recurrence: {recurrence}")
    fm_lines.append(f"author: {_yaml_scalar(author)}")
    fm_lines.append("resolved_at: null")
    fm_lines.append("resolution: null")
    fm_lines.append("---")

    # Build body
    body_lines = [f"# {title}"]
    if description:
        body_lines.append("")
        body_lines.append(description)

    content = "\n".join(fm_lines) + "\n\n" + "\n".join(body_lines) + "\n"

    try:
        _safe_write_text(f, content)
    except Exception as e:
        return json.dumps({"error": f"Cannot write to {f}: {e}"})

    return json.dumps({
        "ok": True,
        "path": f"intentions/{slug}.md",
        "slug": slug,
        "title": title,
        "message": f"Intention '{title}' created at intentions/{slug}.md.",
    }, indent=2)


def _handle_resolve_intention(g: VaultGraph, arguments: dict) -> str:
    """Mark an intention as done.

    Required: ``slug`` (filename stem, e.g. 'implement-pillar-zero').
    Optional: ``resolution`` — free-text summary of what actually happened.

    Updates the YAML frontmatter: status→done, resolved_at→now, resolution→text.
    Preserves all other fields (created, due, recurrence, author, type).
    """
    if READ_ONLY:
        return json.dumps({
            "error": "Server is in read-only mode. "
            "Set CREATIVE_MEMORY_READ_ONLY=false to enable writes."
        })

    slug = arguments.get("slug", "").strip()
    resolution = arguments.get("resolution", "").strip()

    if not slug:
        return json.dumps({"error": "slug is required"})

    # A slug is a bare filename stem inside intentions/ — never a path.
    if slug in (".", "..") or "/" in slug or "\\" in slug or Path(slug).name != slug:
        return json.dumps({
            "error": f"Invalid intention slug '{slug}': use a filename stem "
                     "(no path separators or '..')."
        })

    intentions_dir = VAULT_PATH / "intentions"
    if not intentions_dir.exists():
        return json.dumps({"error": "No intentions directory exists yet."})

    try:
        f = _resolve_vault_path(f"intentions/{slug}.md")
    except ValueError as exc:
        return json.dumps({"error": str(exc)})

    if not f.exists():
        available = sorted(p.stem for p in intentions_dir.glob("*.md") if _is_within_vault(p))
        return json.dumps({
            "error": f"No intention found with slug '{slug}'.",
            "available_intentions": available,
        })

    # Backup — a failed backup blocks the overwrite
    backup_error = _backup_before_overwrite(f)
    if backup_error:
        return json.dumps({"error": backup_error})

    current = _safe_read_text(f)

    # Parse existing frontmatter and body
    fm = _parse_yaml_frontmatter(current)
    if fm.get("type", "").lower() != "intention":
        return json.dumps({
            "error": f"File intentions/{slug}.md is not marked as an intention "
            f"(type={fm.get('type', 'missing')}). Refusing to modify."
        })

    # Skip if already resolved
    if fm.get("status", "").lower() == "done":
        return json.dumps({
            "error": f"Intention '{slug}' is already resolved (resolved_at={fm.get('resolved_at', 'unknown')}).",
        })

    # Extract body — everything after the closing frontmatter delimiter
    # (keep any later '---' lines: they are markdown horizontal rules)
    lines = current.split("\n")
    body_start = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                body_start = i + 1
                break
    body = "\n".join(lines[body_start:])

    now_iso = datetime.now().isoformat()

    # Rebuild frontmatter preserving all existing keys, overriding resolution fields
    preserved_order = ["type", "status", "created", "due", "recurrence", "author",
                       "resolved_at", "resolution"]
    new_fm_lines: list[str] = []
    handled: set[str] = set()

    for key in preserved_order:
        if key == "status":
            new_fm_lines.append("status: done")
        elif key == "resolved_at":
            new_fm_lines.append(f"resolved_at: {now_iso}")
        elif key == "resolution":
            resolution_text = " ".join((resolution or "Resolved.").splitlines()).strip() or "Resolved."
            new_fm_lines.append(f"resolution: {_yaml_scalar(resolution_text)}")
        elif key == "author" and key in fm:
            new_fm_lines.append(f"author: {_yaml_scalar(fm[key])}")
        elif key in fm:
            new_fm_lines.append(f"{key}: {fm[key]}")
        handled.add(key)

    # Append any extra keys from original frontmatter not in our preserved order
    for key in fm:
        if key not in handled:
            new_fm_lines.append(f"{key}: {fm[key]}")

    new_content = "---\n" + "\n".join(new_fm_lines) + "\n---\n" + body

    try:
        _safe_write_text(f, new_content)
    except Exception as e:
        return json.dumps({"error": f"Cannot write to {f}: {e}"})

    return json.dumps({
        "ok": True,
        "path": str(f.relative_to(VAULT_PATH.resolve())),
        "slug": slug,
        "resolved_at": now_iso,
        "previous_status": fm.get("status", "unknown"),
        "message": f"Intention '{slug}' resolved.",
    }, indent=2)


# ═══════════════════════════════════════════════════════════════════════
# Constraint System — lessons vs constraints
# ═══════════════════════════════════════════════════════════════════════
# A lesson stores knowledge that requires interpretation; a constraint is
# an executable rule that prevents a known mistake from repeating.


def _scan_constraints() -> list[dict]:
    """Scan the vault for constraint notes.

    A constraint note has ``constraint_type: constraint`` in YAML frontmatter.
    Returns list of constraints with metadata, sorted by scope then title.
    """
    results: list[dict] = []

    # Primary location: constraints/ folder
    constraints_dir = VAULT_PATH / "constraints"
    search_dirs = [constraints_dir] if constraints_dir.exists() else []
    # Also scan other dirs for inline constraints
    for d in ["track-notes", "production-flows", "references"]:
        dp = VAULT_PATH / d
        if dp.exists():
            search_dirs.append(dp)

    seen_slugs: set[str] = set()

    for search_dir in search_dirs:
        for f in sorted(search_dir.rglob("*.md")):
            if not _is_within_vault(f):
                continue
            try:
                text = _safe_read_text(f)
            except Exception:
                continue

            fm = _parse_yaml_frontmatter(text)
            if fm.get("constraint_type") != "constraint":
                continue

            slug = f.stem
            if slug in seen_slugs:
                continue
            seen_slugs.add(slug)

            # Extract body (after frontmatter)
            body_start = text.find("---", 3)
            body = text[body_start + 3:].strip() if body_start != -1 else ""
            if body.startswith("---"):
                body = body[3:].strip()

            # Preview: first non-empty, non-heading line
            preview = ""
            for bline in body.split("\n"):
                stripped = bline.strip()
                if stripped and not stripped.startswith("#"):
                    preview = stripped[:200]
                    break

            wikilinks = _WIKILINK_RE.findall(text)

            results.append({
                "path": str(f.relative_to(VAULT_PATH)),
                "title": f.stem,
                "scope": fm.get("scope", "global"),
                "status": fm.get("status", "active"),
                "created": fm.get("created", ""),
                "author": fm.get("author", ""),
                "related_notes": fm.get("related_notes", ""),
                "preview": preview,
                "wikilinks": wikilinks,
            })

    # Sort: active first, then by scope, then by title
    def _sort_key(item: dict) -> tuple:
        status_order = {"active": 0, "draft": 1, "deprecated": 3}
        scope_order = {"track": 0, "project": 1, "global": 2}
        return (
            status_order.get(item["status"], 2),
            scope_order.get(item["scope"], 3),
            item["title"],
        )

    results.sort(key=_sort_key)
    return results


def _handle_read_constraints(g: VaultGraph, arguments: dict) -> str:
    """Read all constraints from the vault.

    Optional filters: ``scope`` (track, project, global, all),
    ``status`` (active, draft, deprecated, all).
    Defaults to all active constraints.
    """
    scope_filter = arguments.get("scope", "all").lower()
    status_filter = arguments.get("status", "active").lower()
    all_constraints = _scan_constraints()

    if scope_filter != "all":
        all_constraints = [c for c in all_constraints
                           if c["scope"] == scope_filter]

    if status_filter != "all":
        all_constraints = [c for c in all_constraints
                           if c["status"] == status_filter]

    by_scope: dict[str, list[dict]] = defaultdict(list)
    for c in all_constraints:
        by_scope[c["scope"]].append(c)

    return json.dumps({
        "total": len(all_constraints),
        "by_scope": {s: len(cs) for s, cs in by_scope.items()},
        "constraints": all_constraints,
        "checked_at": datetime.now().isoformat(),
    }, indent=2)


def _handle_write_constraint(g: VaultGraph, arguments: dict) -> str:
    """Create a new constraint note in the vault's constraints/ directory.

    A constraint is an executable rule — it prevents repetition of known
    mistakes rather than just documenting them. Contrast with a lesson
    (default note type), which stores knowledge requiring interpretation.

    Required: ``title``. Optional: ``description``, ``scope``
    (track/project/global, default: global), ``related_notes``
    (comma-separated track IDs or note names), ``author`` (optional).
    """
    if READ_ONLY:
        return json.dumps({
            "error": "Server is in read-only mode. "
            "Set CREATIVE_MEMORY_READ_ONLY=false to enable writes."
        })

    title = arguments.get("title", "").strip()
    description = arguments.get("description", "").strip()
    scope = arguments.get("scope", "global")
    related_notes = arguments.get("related_notes", "")
    author = (arguments.get("author") or "").strip() or AUTHOR_DEFAULT

    if not title:
        return json.dumps({"error": "title is required"})

    # Generate filename slug from title
    slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
    if not slug:
        return json.dumps({"error": "Could not generate valid filename from title"})

    constraints_dir = VAULT_PATH / "constraints"
    constraints_dir.mkdir(parents=True, exist_ok=True)

    try:
        f = _resolve_vault_path(f"constraints/{slug}.md")
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
    if f.exists():
        return json.dumps({
            "error": f"A constraint with slug '{slug}' already exists. "
            f"Use a different title or update the existing one.",
            "existing_path": str(f.relative_to(VAULT_PATH.resolve())),
        })

    now_iso = datetime.now().isoformat()

    # Build frontmatter
    fm_lines = [
        "---",
        "constraint_type: constraint",
        f"scope: {scope}",
        "status: active",
        f"created: {now_iso}",
        f"author: {_yaml_scalar(author)}",
    ]
    if related_notes:
        fm_lines.append(f"related_notes: {related_notes}")
    fm_lines.append("---")

    # Build body
    body_lines = [f"# {title}"]
    if description:
        body_lines.append("")
        body_lines.append(description)

    content = "\n".join(fm_lines) + "\n\n" + "\n".join(body_lines) + "\n"

    try:
        _safe_write_text(f, content)
    except Exception as e:
        return json.dumps({"error": f"Cannot write to {f}: {e}"})

    return json.dumps({
        "ok": True,
        "path": f"constraints/{slug}.md",
        "slug": slug,
        "title": title,
        "scope": scope,
        "message": f"Constraint '{title}' created at constraints/{slug}.md. Scope: {scope}.",
    }, indent=2)


def _handle_read_next_actions(g: VaultGraph, arguments: dict) -> str:
    """Momentum-first next-actions engine. Thinks like a producer, not a PM."""
    track_filter = arguments.get("track", "")

    all_tracks = _get_all_track_metadata(g)
    if track_filter:
        all_tracks = [t for t in all_tracks if track_filter.lower() in t["id"].lower()]

    if not all_tracks:
        return json.dumps({"message": "No tracks found.", "actions": []}, indent=2)

    actions: list[dict] = []
    now = datetime.now()

    for t in all_tracks:
        try:
            text = _safe_read_text(VAULT_PATH / t["path"])
        except Exception:
            continue

        sections = _extract_sections(text)
        meta = _parse_inline_metadata(text)

        # ── Momentum (canonical shared logic — session_metrics.py) ──
        dates = session_dates(text)
        session_count = len(dates)
        momentum = compute_momentum(dates, status=meta.get("status", ""))
        days_since = momentum["days_since_last"]
        momentum_score = momentum["score"]
        momentum_label = momentum["label"]
        momentum_tier = momentum["tier"]
        derived_last = last_worked(dates)

        # ── Bottleneck detection ──
        bottleneck = ""
        stalled = False
        next_prompts = sections.get("Next Session Prompts", "")

        # ── Parking Lot ──
        # Surface deferred items so they don't get forgotten.
        # Future: phase-tag items (composition/arrangement/mixdown/mastering)
        # so the system can auto-surface relevant items on phase transition.
        parking_text = sections.get("Parking Lot", "")
        parking_items: list[str] = []
        if parking_text:
            for line in parking_text.split("\n"):
                stripped = line.strip()
                if stripped.startswith("- ") or stripped.startswith("* "):
                    parking_items.append(stripped[2:])
                elif stripped and stripped[0].isdigit() and ". " in stripped[:4]:
                    parking_items.append(stripped.split(". ", 1)[1])

        # Check if the same issue appears across multiple session reflections
        reflection_texts: list[str] = []
        for heading, content in sections.items():
            if heading.lower().startswith("session reflection"):
                reflection_texts.append(content.lower())

        # Simple stall detection: check if bass/kick/mix words appear in multiple reflections
        stall_keywords = {
            "bass": "bass needs work",
            "kick": "kick needs tuning",
            "mix": "mix needs attention",
            "stuck": "seems stuck",
            "preset": "sound design stall — needs new preset/patch",
            "arrangement": "arrangement stall — structure needs rethinking",
            "energy": "energy/dynamics stall — track needs dynamic variation",
        }
        for keyword, label in stall_keywords.items():
            count = sum(1 for rt in reflection_texts if keyword in rt)
            if count >= 2:
                bottleneck = label
                stalled = True
                break

        if not bottleneck and next_prompts:
            # Extract first priority item as bottleneck
            for line in next_prompts.split("\n"):
                if "priority" in line.lower() or "focus" in line.lower():
                    bottleneck = line.strip().lstrip("- *").strip()[:100]
                    break

        # ── Cross-track pattern opportunities ──
        outgoing = g.get_outgoing(t["path"])
        patterns_used = [l["target"] for l in outgoing if l["target_type"] == "pattern"]

        cross_track_suggestions: list[dict] = []
        for pattern_name in patterns_used:
            pattern_path = g.resolve_target(pattern_name)
            if pattern_path:
                # Find other tracks that also link to this pattern
                backlinks = g.get_backlinks(pattern_path)
                for bl in backlinks:
                    if bl["source_type"] == "track" and bl["source"] != t["path"]:
                        other_stem = Path(bl["source"]).stem
                        cross_track_suggestions.append({
                            "track": other_stem,
                            "title": bl["source_title"],
                            "shared_pattern": pattern_name,
                            "signal": f"Both use {pattern_name} — could borrow ideas",
                        })

        # ── Build action entry ──
        # Priority ordinal preserves the old 0-100 ordering semantics:
        # hot=90, warm=70, cooling=40, cold=10, unworked=0
        _TIER_PRIORITY = {"hot": 90, "warm": 70, "cooling": 40, "cold": 10, "unworked": 0}
        priority = _TIER_PRIORITY[momentum_tier]
        if stalled:
            priority += 20  # Stalled tracks need attention too
        if bottleneck:
            priority += 10  # Clear bottleneck = clear action

        action = {
            "track": t["id"],
            "title": t["title"],
            "status": t["status"],
            "key": t.get("key", ""),
            "last_worked": derived_last or t.get("last_worked", ""),
            "session_count": session_count,
            "momentum": {
                "score": momentum_score,
                "tier": momentum_tier,
                "label": momentum_label,
                "sessions_7d": momentum["sessions_7d"],
                "sessions_14d": momentum["sessions_14d"],
                "days_since_last_session": days_since,
            },
            "bottleneck": bottleneck if bottleneck else None,
            "stalled": stalled,
            "next_prompt_preview": next_prompts[:200] if next_prompts else "",
            "parking_lot": {
                "count": len(parking_items),
                "items": parking_items[:10],  # top 10; full list via read_track_dashboard
                "has_items": len(parking_items) > 0,
            },
            "cross_track_opportunities": cross_track_suggestions[:3],
            "recommendation": "",
        }

        # ── Generate recommendation ──
        if momentum_tier in ("hot", "warm") and not stalled:
            action["recommendation"] = (
                f"🔥 Hot momentum on {t['id']}. Strike while it's fresh — "
                f"this is your highest-energy track right now."
            )
        elif momentum_tier in ("hot", "warm") and stalled:
            action["recommendation"] = (
                f"⚡ {t['id']} has energy but is stuck on: {bottleneck}. "
                f"Consider a focused session on just this one thing."
            )
        elif stalled and bottleneck:
            action["recommendation"] = (
                f"🔧 {t['id']} is stalled on: {bottleneck}. "
                f"Try a fresh approach — reference tracks, tutorial, or a constraint exercise."
            )
        elif momentum_tier == "cooling":
            action["recommendation"] = (
                f"📡 {t['id']} is cooling but has {session_count} session(s) of history. "
                f"Good candidate if you want to pick up where you left off."
            )
        elif momentum_tier == "unworked" or days_since is None:
            action["recommendation"] = (
                f"❄️ {t['id']} has no sessions logged yet. "
                f"Only open it if something specific is pulling you back."
            )
        else:
            action["recommendation"] = (
                f"❄️ {t['id']} is cold "
                f"({days_since}d since last session). "
                f"Only open it if something specific is pulling you back."
            )

        actions.append(action)

    # Sort by priority desc
    actions.sort(key=lambda a: -a["momentum"]["score"])

    # Include active intentions
    all_intentions = _scan_intentions()
    active_intentions = [i for i in all_intentions if i["status"] == "pending" or i["overdue"]]

    return json.dumps({
        "track_count": len(actions),
        "filter": track_filter or "(all)",
        "actions": actions,
        "intentions": {
            "pending": sum(1 for i in all_intentions if i["status"] == "pending"),
            "overdue": sum(1 for i in all_intentions if i["overdue"]),
            "active": active_intentions[:5],  # top 5 urgent intentions
        },
        "checked_at": now.isoformat(),
    }, indent=2)


# ═══════════════════════════════════════════════════════════════════════
# MCP Server Setup
# ═══════════════════════════════════════════════════════════════════════

server = Server("creative-memory")


@server.list_tools()
async def list_tools() -> list[Tool]:
    tools: list[Tool] = [
        Tool(
            name="read_creative_status",
            description=(
                "Get a high-level snapshot of the creative vault: active tracks, "
                "production patterns, link graph stats, and what needs attention. "
                "The creative equivalent of 'git status'."
            ),
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="read_track_dashboard",
            description=(
                "Assemble the full North Star Dashboard for a track. Returns: status, "
                "key, dates, vibe/direction, arrangement sketch, sound design notes, "
                "mix notes, linked references and patterns (outgoing wikilinks), "
                "backlinks from other notes, session reflections, next-session prompts, "
                "decisions log, and unlinked mentions. Use this to get immediate context "
                "when opening a track after time away."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "track": {
                        "type": "string",
                        "description": "Track ID, name, or partial match (e.g. '260101', '260101-example-track', 'example-track').",
                    }
                },
                "required": ["track"],
            },
        ),
        Tool(
            name="read_link_graph",
            description=(
                "Return the vault's wikilink graph. Use format='summary' for statistics "
                "(total edges, orphans, hub nodes), 'edges' for the full edge list, "
                "'adjacency' for an adjacency map. Use start_node + max_depth for "
                "neighbourhood queries around a specific note."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "format": {
                        "type": "string",
                        "description": "'summary' (default) | 'edges' | 'adjacency'.",
                    },
                    "start_node": {
                        "type": "string",
                        "description": "Note path to get N-hop neighbourhood for.",
                    },
                    "max_depth": {
                        "type": "integer",
                        "description": "Hops from start_node (default: 2).",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="read_backlinks",
            description=(
                "Show everything that links TO a given note — the inverse of wikilink "
                "traversal. Results grouped by source type (track, reference, session, "
                "pattern, etc.). The most useful graph question: 'what connects to this?'"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "note_path": {
                        "type": "string",
                        "description": "Path to the target note (e.g. 'references/example-reference.md'). Also accepts just the note stem.",
                    }
                },
                "required": ["note_path"],
            },
        ),
        Tool(
            name="read_search_vault",
            description=(
                "Domain-aware vault search with type scoping. Scope options: 'tracks', "
                "'patterns', 'references', 'sessions', or 'all'. Results ranked by "
                "relevance (title match > content match) with context excerpts."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query string.",
                    },
                    "scope": {
                        "type": "string",
                        "description": "'tracks' | 'patterns' | 'references' | 'sessions' | 'all' (default: 'all').",
                    },
                },
                "required": ["query"],
            },
        ),
        # ── Phase 2 ──
        Tool(
            name="read_patterns",
            description=(
                "List all documented production patterns and which tracks use them. "
                "Returns each pattern's title, path, usage count, and the tracks "
                "that link to it with their current status."
            ),
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="read_cross_track_query",
            description=(
                "Find tracks sharing a pattern, reference, technique, key, or status. "
                "Type='pattern': find tracks using a named production pattern. "
                "Type='reference': find tracks referencing a specific reference track. "
                "Type='technique': search track content for a keyword. "
                "Type='key' or 'status': find tracks by musical key or workflow status."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "Pattern name, reference name, technique keyword, key, or status value.",
                    },
                    "type": {
                        "type": "string",
                        "description": "'pattern' | 'reference' | 'technique' | 'key' | 'status' (default: 'pattern').",
                    },
                },
                "required": ["pattern"],
            },
        ),
        Tool(
            name="read_link_health",
            description=(
                "Comprehensive link graph audit. Returns: broken links (targets that "
                "don't resolve), orphan notes (no incoming links), dead-end notes "
                "(no outgoing links), most-linked-to notes (hub nodes), and density "
                "stats (avg links per note, link coverage percentage)."
            ),
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="read_find_orphans",
            description=(
                "List notes with zero incoming wikilinks, with suggested parent notes "
                "that mention the orphan's title. Optionally restrict to a folder. "
                "Orphans are invisible in the graph — this surfaces them so they can "
                "be connected."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "folder": {
                        "type": "string",
                        "description": "Optional folder to restrict search (e.g. 'track-notes', 'references').",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="read_suggest_links",
            description=(
                "Analyze a note's content and find unlinked mentions — text that "
                "references another vault note by name but isn't a wikilink yet. "
                "Returns suggestions with confidence scores (exact stem match=90, "
                "partial stem=60-80, title words=30-45). If auto_fix=true, adds "
                "high-confidence (70+) wikilinks automatically. Requires "
                "CREATIVE_MEMORY_READ_ONLY=false for auto_fix."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "note_path": {
                        "type": "string",
                        "description": "Path to the note to analyze (e.g. 'track-notes/260101-example-track.md').",
                    },
                    "auto_fix": {
                        "type": "boolean",
                        "description": "If true, automatically add high-confidence wikilinks (requires write mode).",
                    },
                },
                "required": ["note_path"],
            },
        ),
        # ── Phase 3 ──
        Tool(
            name="read_creativity_streak",
            description=(
                "Compute your creativity streak from session dates across all track notes. "
                "Returns current consecutive-day streak, longest streak, streak history, "
                "and per-track breakdown. This is a COMPUTED VIEW — the source of truth "
                "is session dates in your track notes, not a manually-maintained file. "
                "No manual upkeep needed; it's always accurate. Also returns "
                "days_since_last_session and whether the streak is active."
            ),
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="read_next_actions",
            description=(
                "Suggest what to work on next, based on vault state. Thinks like a "
                "producer, not a project manager. Returns momentum-ranked tracks with: "
                "momentum score (hot/warm/cooling/cold), bottleneck detection (same "
                "issue across 2+ sessions = stalled), cross-track pattern opportunities, "
                "and a human-readable recommendation. Optionally filter to a specific "
                "track."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "track": {
                        "type": "string",
                        "description": "Optional track ID to restrict to (e.g. '260101').",
                    },
                },
                "required": [],
            },
        ),
        # ── Session Timer ──
        Tool(
            name="start_session_timer",
            description=(
                "Start a session timer for a track. Writes a small state file to "
                "meta/session-timer.json with start time, planned duration, and "
                "track ID. Call this at the beginning of a creative session. "
                "Returns the timer state so you can confirm it started correctly."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "track": {
                        "type": "string",
                        "description": "Track ID or name (e.g. '260101', 'example-track').",
                    },
                    "duration_minutes": {
                        "type": "integer",
                        "description": "Planned session length in minutes (default: 15).",
                    },
                },
                "required": ["track"],
            },
        ),
        Tool(
            name="check_session_timer",
            description=(
                "Check the current session timer. Returns elapsed time, remaining "
                "time, and whether the planned duration has been exceeded. "
                "Call this at natural transition points during a session — when "
                "the producer pauses, when wrapup is approaching, or when asked "
                "'how's the time?'. If no timer is running, returns a clear message."
            ),
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="mark_session_pending",
            description=(
                "Mark that a session capture is pending — no timer required. "
                "For informal sessions where the producer says 'I just worked on X' "
                "without ever starting a timer. Sets a lightweight session-state flag "
                "so the orphan-detection safety net works even for timer-less sessions. "
                "If a capture is already pending for a different track, the response "
                "includes a warning so the agent can reconcile before marking."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "track": {
                        "type": "string",
                        "description": "Track ID or name (e.g. '260101', 'example-track').",
                    },
                },
                "required": ["track"],
            },
        ),
        Tool(
            name="log_session",
            description=(
                "Append a lightweight session-log entry to meta/session-log.md. "
                "Call this after every creative session — 3-5 bullet points: "
                "what worked, what didn't, surprises, things a collaborator should "
                "know. Track ID is optional but recommended."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "track": {
                        "type": "string",
                        "description": "Optional track ID or name this session was about.",
                    },
                    "bullets": {
                        "type": "string",
                        "description": "3-5 bullet points, one per line. Short and signal-only.",
                    },
                },
                "required": ["bullets"],
            },
        ),
        # ── Pillar Zero ──
        Tool(
            name="read_intentions",
            description=(
                "Read intentions (commitments, obligations, scheduled tasks) from "
                "the vault's intentions/ directory. An intention is a markdown note "
                "with ``type: intention`` YAML frontmatter. Returns pending/overdue "
                "intentions sorted by urgency. Optional status filter. "
                "This is Pillar Zero of Creative Memory — what the system is "
                "supposed to DO, not just what it knows."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "description": (
                            "Filter by status: 'pending' (default, active only), "
                            "'active' (pending + overdue), 'done', 'cancelled', or "
                            "'all' (everything)."
                        ),
                    },
                },
                "required": [],
            },
        ),
    ]

    if not READ_ONLY:
        tools.append(Tool(
            name="write_capture_session",
            description=(
                "Create a date-stamped session note for a track. Auto-detects production "
                "pattern mentions and adds wikilinks. Appends to the track note. "
                "Requires CREATIVE_MEMORY_READ_ONLY=false."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "track": {
                        "type": "string",
                        "description": "Track ID or name (e.g. '260101', 'example-track').",
                    },
                    "content": {
                        "type": "string",
                        "description": "Raw session notes — free text, whatever was done/discovered/decided.",
                    },
                    "type": {
                        "type": "string",
                        "description": "'wrapup' | 'quick_note' | 'reflection' (default: 'quick_note').",
                    },
                },
                "required": ["track", "content"],
            },
        ))
        tools.append(Tool(
            name="write_intention",
            description=(
                "Create a new intention note (Pillar Zero). Intentions are commitments, "
                "obligations, or scheduled tasks — the executive layer of Creative Memory. "
                "Required: title. Optional: description, due (ISO timestamp), recurrence, author. "
                "Requires CREATIVE_MEMORY_READ_ONLY=false."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "Title of the intention (e.g. 'Implement Pillar Zero').",
                    },
                    "description": {
                        "type": "string",
                        "description": "Free-text description — what needs to happen, context, links.",
                    },
                    "due": {
                        "type": "string",
                        "description": "ISO timestamp for deadline (e.g. '2026-06-11T00:00:00+05:30').",
                    },
                    "recurrence": {
                        "type": "string",
                        "description": "Once, daily, weekly, or reactive (default: once).",
                    },
                    "author": {
                        "type": "string",
                        "description": "Who created this intention (optional).",
                    },
                },
                "required": ["title"],
            },
        ))
        tools.append(Tool(
            name="resolve_intention",
            description=(
                "Mark an intention as done. Updates frontmatter: status→done, "
                "resolved_at→now, resolution→your summary. Required: slug (filename stem). "
                "Optional: resolution text. Requires CREATIVE_MEMORY_READ_ONLY=false."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "slug": {
                        "type": "string",
                        "description": "Filename stem of the intention (e.g. 'implement-pillar-zero').",
                    },
                    "resolution": {
                        "type": "string",
                        "description": "Free-text summary of what actually happened.",
                    },
                },
                "required": ["slug"],
            },
        ))

    # ── Constraint System ──
    tools.append(
        Tool(
            name="read_constraints",
            description=(
                "Read all constraints from the vault. A constraint is an executable rule "
                "that prevents repetition of known mistakes (vs a lesson, which stores "
                "knowledge requiring interpretation). Constraints live in constraints/ "
                "with ``constraint_type: constraint`` frontmatter. Optional filters: "
                "scope (track/project/global/all), status (active/draft/deprecated/all). "
                "Defaults to all active constraints."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "scope": {
                        "type": "string",
                        "description": "Filter by scope: 'track', 'project', 'global', or 'all' (default: 'all').",
                    },
                    "status": {
                        "type": "string",
                        "description": "Filter by status: 'active', 'draft', 'deprecated', or 'all' (default: 'active').",
                    },
                },
                "required": [],
            },
        ))
    tools.append(
        Tool(
            name="write_constraint",
            description=(
                "Create a new constraint note in constraints/. A constraint is an "
                "executable rule — it changes downstream behavior, not just informs it. "
                "Example: a groove checklist, a BPM range, a mixing template. "
                "Required: title. Optional: description, scope (track/project/global), "
                "related_notes (comma-separated track IDs), author. "
                "Requires CREATIVE_MEMORY_READ_ONLY=false."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "Constraint title (e.g. 'Marching Groove Checklist').",
                    },
                    "description": {
                        "type": "string",
                        "description": "The constraint itself — what must be true. Be specific and executable.",
                    },
                    "scope": {
                        "type": "string",
                        "description": "What this applies to: 'track', 'project', or 'global' (default: 'global').",
                    },
                    "related_notes": {
                        "type": "string",
                        "description": "Comma-separated track IDs or note names this constraint relates to.",
                    },
                    "author": {
                        "type": "string",
                        "description": "Who created this constraint (optional).",
                    },
                },
                "required": ["title"],
            },
        ))

    if READ_ONLY:
        tools = [
            t for t in tools
            if t.name not in (
                "write_constraint",
            )
        ]

    return tools


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    # Rebuild graph fresh on every call so vault changes are picked up
    g = VaultGraph(VAULT_PATH)
    g._scan()

    handlers = {
        "read_creative_status": lambda: _handle_read_creative_status(g),
        "read_track_dashboard": lambda: _handle_read_track_dashboard(g, arguments),
        "read_link_graph": lambda: _handle_read_link_graph(g, arguments),
        "read_backlinks": lambda: _handle_read_backlinks(g, arguments),
        "read_search_vault": lambda: _handle_read_search_vault(g, arguments),
        "write_capture_session": lambda: _handle_write_capture_session(g, arguments),
        # Phase 2
        "read_patterns": lambda: _handle_read_patterns(g, arguments),
        "read_cross_track_query": lambda: _handle_read_cross_track_query(g, arguments),
        "read_link_health": lambda: _handle_read_link_health(g, arguments),
        "read_find_orphans": lambda: _handle_read_find_orphans(g, arguments),
        "read_suggest_links": lambda: _handle_read_suggest_links(g, arguments),
        # Phase 3
        "read_creativity_streak": lambda: _handle_read_creativity_streak(g, arguments),
        "read_next_actions": lambda: _handle_read_next_actions(g, arguments),
        # Session Timer
        "start_session_timer": lambda: _handle_start_session_timer(g, arguments),
        "check_session_timer": lambda: _handle_check_session_timer(g, arguments),
        "mark_session_pending": lambda: _handle_mark_session_pending(g, arguments),
        "log_session": lambda: _handle_log_session(g, arguments),
        # Pillar Zero
        "read_intentions": lambda: _handle_read_intentions(g, arguments),
        "write_intention": lambda: _handle_write_intention(g, arguments),
        "resolve_intention": lambda: _handle_resolve_intention(g, arguments),
        # Constraint System
        "read_constraints": lambda: _handle_read_constraints(g, arguments),
        "write_constraint": lambda: _handle_write_constraint(g, arguments),
    }

    handler = handlers.get(name)
    if handler:
        result = handler()
    else:
        result = json.dumps({"error": f"Unknown tool: {name}"})

    return [TextContent(type="text", text=result)]


# ═══════════════════════════════════════════════════════════════════════
# Entrypoint
# ═══════════════════════════════════════════════════════════════════════


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream, write_stream, server.create_initialization_options()
        )


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
