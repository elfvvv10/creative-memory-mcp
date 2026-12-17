#!/usr/bin/env python3
"""Unit tests for the Creative Memory MCP server.

Run: .venv/bin/python tests.py (from the repo root)
"""

import json
import tempfile
import os
from pathlib import Path
from datetime import datetime

# ── Setup test environment ──
# We need to import server.py but it reads VAULT_PATH from env at import time.
# Create a temp vault for tests.

_test_dir = os.path.realpath(tempfile.mkdtemp(prefix="cmcp_test_"))  # realpath: macOS /var -> /private/var symlink breaks path checks
_test_vault = Path(_test_dir) / "test-vault"
_test_vault.mkdir()

# Create test vault structure
(_test_vault / "track-notes").mkdir()
(_test_vault / "production-flows").mkdir()
(_test_vault / "references").mkdir()
(_test_vault / "sessions").mkdir()

# Track note with metadata and wikilinks
(_test_vault / "track-notes" / "001-test-track.md").write_text("""\
# 001 — Test Track

**Status:** Generate
**Started:** 2026-05-01
**Last worked:** 2026-05-25
**Key:** E minor

## Vibe & Direction

Going for a [[marching-groove|marching groove]] feel with heavy sub-bass.

## Sound Design

Using the [[kick-bass-foundation|kick-bass foundation]] pattern.

## Session Reflection — 2026-05-20

Bass needs work. The kick feels solid.

## Session Reflection — 2026-05-25

Bass still needs work. Tried a new Serum preset.

## Next Session Prompts

- **Priority 1 — Bass:** Fix the bass preset.
- Drums are locked.

## Decisions Log

- 2026-05-01 — Created
- 2026-05-25 — Bass parked
""")

# Second track — superseded
(_test_vault / "track-notes" / "000-old-track.md").write_text("""\
# 000 — Old Track

**Status:** Superseded

Superseded by [[001-test-track|001]].
""")

# Production pattern
(_test_vault / "production-flows" / "kick-bass-foundation.md").write_text("""\
# Kick/Bass Foundation Pass

Used in [[001-test-track|Test Track]].

## The Move

1. Replace weak kick
2. Build bass around kick
3. Split sub and upper bass
""")

# Reference
(_test_vault / "references" / "marching-groove.md").write_text("""\
# Marching Groove

The north star reference track style.
""")

# Session note
(_test_vault / "sessions" / "2026-05-20-wrapup.md").write_text("""\
# Session Wrap-Up

Worked on [[001-test-track|Test Track]].
""")

# Set env before importing server
os.environ["CREATIVE_MEMORY_VAULT_PATH"] = str(_test_vault)
os.environ["CREATIVE_MEMORY_READ_ONLY"] = "true"

import server  # noqa: E402

# Ensure the module uses our test vault
server.VAULT_PATH = _test_vault

_graph = server.VaultGraph(_test_vault)
_graph._scan()

PASS = 0
FAIL = 0


def check(name: str, condition: bool, detail: str = ""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name}  — {detail}")


# ═══════════════════════════════════════════════════════════════════════
# VaultGraph tests
# ═══════════════════════════════════════════════════════════════════════

print("─── VaultGraph ───")

check("nodes count", len(_graph.nodes) == 5, f"got {len(_graph.nodes)}")
check("edges count", len(_graph.edges) > 2, f"got {len(_graph.edges)}")

# Node types
track_nodes = [r for r, n in _graph.nodes.items() if n["type"] == "track"]
pattern_nodes = [r for r, n in _graph.nodes.items() if n["type"] == "pattern"]
check("track nodes", len(track_nodes) == 2, f"got {len(track_nodes)}")
check("pattern nodes", len(pattern_nodes) == 1, f"got {len(pattern_nodes)}")

# find_track
check("find_track by ID", _graph.find_track("001") is not None)
check("find_track by partial", _graph.find_track("test") is not None)
check("find_track miss", _graph.find_track("nonexistent") is None)

# resolve_target
resolved = _graph.resolve_target("marching-groove")
check("resolve_target by stem", resolved is not None,
      f"resolved to {resolved}")
check("resolve_target miss", _graph.resolve_target("nonexistent") is None)

# backlinks
bl = _graph.get_backlinks("references/marching-groove.md")
check("backlinks count", len(bl) == 1,
      f"got {len(bl)}: {[b['source'] for b in bl]}")
check("backlinks dedup", len(bl) <= len([e for e in _graph.edges
      if e["target"] == "marching-groove"]),
      "backlinks should be deduped by source")

# outgoing
out = _graph.get_outgoing("track-notes/001-test-track.md")
check("outgoing links", len(out) >= 2, f"got {len(out)}")

# neighbourhood
nb = _graph.get_neighbourhood("track-notes/001-test-track.md", depth=1)
check("neighbourhood has nodes", len(nb["nodes"]) >= 2)
check("neighbourhood has edges", len(nb["edges"]) >= 2)

# stats
stats = _graph.get_stats()
check("stats total_edges", stats["total_edges"] > 0)
check("stats total_nodes", stats["total_nodes"] == 5)

# ═══════════════════════════════════════════════════════════════════════
# Security: _resolve_vault_path
# ═══════════════════════════════════════════════════════════════════════

print("─── Security ───")

# Valid relative path
try:
    p = server._resolve_vault_path("track-notes/001-test-track.md")
    check("valid relative path", p == _test_vault / "track-notes/001-test-track.md")
except Exception as e:
    check("valid relative path", False, str(e))

# Absolute path rejection
try:
    server._resolve_vault_path("/etc/passwd")
    check("absolute path rejected", False, "should have raised")
except ValueError as e:
    check("absolute path rejected", "absolute" in str(e).lower())

# Traversal rejection
try:
    server._resolve_vault_path("../../../etc/passwd")
    check("traversal rejected", False, "should have raised")
except ValueError as e:
    check("traversal rejected", "inside the configured vault" in str(e))

# Empty path
try:
    server._resolve_vault_path("")
    check("empty path rejected", False, "should have raised")
except ValueError:
    check("empty path rejected", True)


# ═══════════════════════════════════════════════════════════════════════
# Tool handler tests
# ═══════════════════════════════════════════════════════════════════════

print("─── Tools ───")

# read_creative_status
r = json.loads(server._handle_read_creative_status(_graph))
check("creative_status has tracks", len(r["tracks"]) == 2)
check("creative_status has patterns", r["production_patterns"] == 1)

# read_track_dashboard
d = json.loads(server._handle_read_track_dashboard(_graph, {"track": "001"}))
check("dashboard status", d["status"] == "Generate")
check("dashboard key", "E minor" in d["key"])
check("dashboard outgoing", len(d["outgoing_links"]) >= 2)
check("dashboard backlinks", len(d["backlinks"]) >= 0)
check("dashboard reflections", len(d["session_reflections"]) == 2,
      f"got {len(d['session_reflections'])}")
check("dashboard next prompts", len(d["next_session_prompts"]) > 10)
check("dashboard decisions", len(d["decisions_log"]) > 10)

# Dashboard for superseded track
d2 = json.loads(server._handle_read_track_dashboard(_graph, {"track": "000"}))
check("superseded status", d2["status"] == "Unknown" or d2["status"] == "Superseded")

# read_link_graph
ls = json.loads(server._handle_read_link_graph(_graph, {"format": "summary"}))
check("link_graph summary", ls["total_nodes"] == 5)

le = json.loads(server._handle_read_link_graph(_graph, {"format": "edges"}))
check("link_graph edges", len(le["edges"]) > 0)

la = json.loads(server._handle_read_link_graph(_graph, {"format": "adjacency"}))
check("link_graph adjacency", len(la["adjacency"]) > 0)

# read_backlinks
bl2 = json.loads(server._handle_read_backlinks(_graph, {
    "note_path": "references/marching-groove.md"
}))
check("backlinks tool", bl2["incoming_count"] >= 1)

# read_search_vault
sr = json.loads(server._handle_read_search_vault(_graph, {
    "query": "bass", "scope": "all"
}))
check("search finds results", sr["total_matches"] >= 1)

sr2 = json.loads(server._handle_read_search_vault(_graph, {
    "query": "bass", "scope": "tracks"
}))
check("search scoped to tracks", sr2["total_matches"] >= 1)

sr3 = json.loads(server._handle_read_search_vault(_graph, {
    "query": "nonexistent_xyz_123", "scope": "all"
}))
check("search no results", sr3["total_matches"] == 0)

# read_patterns
pat = json.loads(server._handle_read_patterns(_graph, {}))
check("patterns count", pat["pattern_count"] == 1)
check("pattern used_by", pat["patterns"][0]["used_by_count"] >= 1)

# read_cross_track_query
ct = json.loads(server._handle_read_cross_track_query(_graph, {
    "pattern": "kick-bass", "type": "pattern"
}))
check("cross_track pattern", ct["match_count"] >= 1)

ct2 = json.loads(server._handle_read_cross_track_query(_graph, {
    "pattern": "Generate", "type": "status"
}))
check("cross_track status", ct2["match_count"] >= 1)

# read_link_health
lh = json.loads(server._handle_read_link_health(_graph, {}))
check("link_health has density", "density" in lh)
check("link_health has broken_count", "broken_count" in lh)

# read_find_orphans
fo = json.loads(server._handle_read_find_orphans(_graph, {}))
check("find_orphans returns list", "orphans" in fo)

# read_suggest_links
sl = json.loads(server._handle_read_suggest_links(_graph, {
    "note_path": "track-notes/001-test-track.md"
}))
check("suggest_links returns suggestions", "suggestions" in sl)

# read_next_actions
na = json.loads(server._handle_read_next_actions(_graph, {}))
check("next_actions returns actions", "actions" in na)
check("next_actions has momentum", len(na["actions"]) >= 1)
if na["actions"]:
    a = na["actions"][0]
    check("action has recommendation", len(a["recommendation"]) > 0)


# ═══════════════════════════════════════════════════════════════════════
# Cleanup
# ═══════════════════════════════════════════════════════════════════════

import shutil
shutil.rmtree(_test_dir)

print()
print(f"Results: {PASS} passed, {FAIL} failed, {PASS + FAIL} total")
if FAIL:
    print("SOME TESTS FAILED")
    exit(1)
else:
    print("ALL TESTS PASSED")
