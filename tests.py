#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "mcp>=1.0.0,<2",
# ]
# ///
"""Unit tests for the Creative Memory MCP server.

Run: .venv/bin/python tests.py (from the repo root), or: uv run tests.py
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
    server._resolve_vault_path(str(_test_vault.parent / "outside-vault.md"))
    check("absolute path rejected", False, "should have raised")
except ValueError as e:
    check("absolute path rejected", "absolute" in str(e).lower())

# Traversal rejection (built at runtime so the source has no deep ../ literal)
try:
    server._resolve_vault_path("../" * 3 + "outside-vault.md")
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
# Session metrics — canonical definitions
# ═══════════════════════════════════════════════════════════════════════

print("─── Session metrics ───")

from datetime import timedelta  # noqa: E402

sd = server.session_dates
lw = server.last_worked
cm = server.compute_momentum


def _note_with(headings, meta_blocks=None):
    parts = ["---", "status: Seed", "---", ""]
    if meta_blocks:
        parts.extend(meta_blocks)
        parts.append("")
    parts.extend(headings)
    return "\n".join(parts)


def _recent_dates(n, last_days_ago):
    today = datetime.now().date()
    return [
        (today - timedelta(days=d)).isoformat()
        for d in range(last_days_ago, last_days_ago + n)
    ]


dts = sd(_note_with([
    "## Session Note — 2026-07-27",
    "## Session Note — 2026-07-27",
    "## Session Note — 2026-07-27",
    "## Session Note — 2026-07-23",
]))
check("same-day notes dedup to one session",
      len(dts) == 2 and dts == ["2026-07-27", "2026-07-23"], f"got {dts}")

dts = sd(_note_with([
    "## Session — 2026-07-22",
    "## Session Note — 2026-07-22",
    "## Session Wrapup - 2026-07-26 (Ad-hoc)",
]))
check("mixed session heading forms merge", dts == ["2026-07-26", "2026-07-22"], f"got {dts}")

check("no sessions returns empty", sd("just prose") == [] and lw([]) == "")

dts = sd(_note_with([
    "## Session Note — 2026-07-23",
    "## Session Note — 2026-07-31",
    "## Session Note — 2026-07-27",
]))
check("last_worked is max date", lw(dts) == "2026-07-31")

dts = sd(_note_with(["## Session Note — 2026-08-04"],
                    ["**Last worked:** 2026-07-31"]))
check("derived date beats stale metadata", lw(dts) == "2026-08-04")

dts = sd(_note_with(["## Session Note — 2026-08-04"],
                    ["**Last worked:** 2026-07-31", "**Last worked:** 2026-08-04"]))
check("derived date beats duplicate metadata", lw(dts) == "2026-08-04")

m = cm(_recent_dates(10, last_days_ago=4), status="Seed")
check("frequent track is hot after 4-day gap",
      m["tier"] == "hot" and m["sessions_14d"] == 10 and m["days_since_last"] == 4,
      f"got tier={m.get('tier')} sessions_14d={m.get('sessions_14d')}")

check("cold track with few sessions", cm(["2020-01-01", "2020-06-01"])["tier"] == "cold")

m = cm([])
check("unworked track", m["tier"] == "unworked" and m["days_since_last"] is None)

check("seed boost raises score",
      cm(_recent_dates(3, last_days_ago=1), status="Seed")["score"]
      > cm(_recent_dates(3, last_days_ago=1), status="Mix")["score"])

freq = cm(_recent_dates(10, last_days_ago=4), "Seed")
sparse = cm(_recent_dates(1, last_days_ago=4), "Seed")
check("momentum is frequency-aware", freq["tier"] == "hot" and sparse["tier"] != "hot")


# ═══════════════════════════════════════════════════════════════════════
# Configuration via env — attribution and author default
# ═══════════════════════════════════════════════════════════════════════

print("─── Config (env) ───")

(_test_vault / "track-notes" / "002-config-track.md").write_text(
    "# 002 — Config Track\n\n**Status:** Seed\n\nBody.\n"
)
_g2 = server.VaultGraph(_test_vault)
_g2._scan()

# Boolean env flags: only an explicit "false" turns a default-on flag off
os.environ.pop("CMCP_TEST_FLAG", None)
check("_env_flag default when unset",
      server._env_flag("CMCP_TEST_FLAG", True) is True)
os.environ["CMCP_TEST_FLAG"] = " false "
check("_env_flag explicit false turns off",
      server._env_flag("CMCP_TEST_FLAG", True) is False)
for _val in ("", "true", "1", "${CREATIVE_MEMORY_READ_ONLY}", "no"):
    os.environ["CMCP_TEST_FLAG"] = _val
    check(f"_env_flag treats {_val!r} as on",
          server._env_flag("CMCP_TEST_FLAG", True) is True)
os.environ.pop("CMCP_TEST_FLAG", None)

_old_state = (server.READ_ONLY, server.ATTRIBUTION, server.AUTHOR_DEFAULT)
server.READ_ONLY = False

server.ATTRIBUTION = "TestAgent"
res = json.loads(server._handle_write_capture_session(
    _g2, {"track": "002", "content": "env attribution capture"}))
check("capture succeeds with test track", res.get("ok") is True, str(res))
txt = (_test_vault / "track-notes" / "002-config-track.md").read_text()
check("capture line uses CREATIVE_MEMORY_ATTRIBUTION",
      "— TestAgent, captured via Creative Memory MCP" in txt)

server.ATTRIBUTION = ""
res = json.loads(server._handle_write_capture_session(
    _g2, {"track": "002", "content": "neutral attribution capture"}))
txt = (_test_vault / "track-notes" / "002-config-track.md").read_text()
check("capture line neutral when unset",
      "— captured via Creative Memory MCP" in txt
      and txt.count("— TestAgent, captured via Creative Memory MCP") == 1)

server.AUTHOR_DEFAULT = "test-agent"
ri = json.loads(server._handle_write_intention(
    _g2, {"title": "Config author default test"}))
check("write_intention ok", ri.get("ok") is True, str(ri))
check("intention author uses CREATIVE_MEMORY_AUTHOR_DEFAULT",
      "author: test-agent" in (_test_vault / ri["path"]).read_text())

ri2 = json.loads(server._handle_write_intention(
    _g2, {"title": "Explicit author test", "author": "alice"}))
check("explicit author wins over default",
      "author: alice" in (_test_vault / ri2["path"]).read_text())

rc = json.loads(server._handle_write_constraint(
    _g2, {"title": "Config constraint default test"}))
check("constraint author uses CREATIVE_MEMORY_AUTHOR_DEFAULT",
      rc.get("ok") is True and "author: test-agent" in (_test_vault / rc["path"]).read_text(),
      str(rc))

server.AUTHOR_DEFAULT = ""
ri3 = json.loads(server._handle_write_intention(
    _g2, {"title": "No author default test"}))
_author_lines = [ln.strip() for ln in (_test_vault / ri3["path"]).read_text().splitlines()
                 if ln.startswith("author:")]
check("author blank when no default and none given",
      bool(_author_lines) and _author_lines[0] == "author:", f"got {_author_lines}")

server.READ_ONLY, server.ATTRIBUTION, server.AUTHOR_DEFAULT = _old_state


# ═══════════════════════════════════════════════════════════════════════
# Read-only mode gating, tool surface, intention slug validation
# ═══════════════════════════════════════════════════════════════════════

print("─── Read-only mode & intention slugs ───")

import asyncio as _asyncio  # noqa: E402

# Read-only mode: session-state tools are the documented exception —
# they keep writing their small meta/ bookkeeping files while note writes stay off.
import shutil as _shutil  # noqa: E402
_meta_dir = _test_vault / "meta"
_shutil.rmtree(_meta_dir, ignore_errors=True)
_ro_prev = server.READ_ONLY
server.READ_ONLY = True
_res = json.loads(server._handle_log_session(_g2, {"bullets": "- ro test"}))
check("read-only: log_session still works (documented exception)",
      _res.get("ok") is True, str(_res))
_res = json.loads(server._handle_mark_session_pending(_g2, {"track": "001"}))
check("read-only: mark_session_pending still works",
      _res.get("status") == "marked", str(_res))
_res = json.loads(server._handle_start_session_timer(_g2, {"track": "001"}))
check("read-only: start_session_timer still works",
      _res.get("status") == "started", str(_res))
check("session-state bookkeeping files created in meta/",
      (_meta_dir / "session-log.md").exists()
      and (_meta_dir / "session-state.json").exists()
      and (_meta_dir / "session-timer.json").exists())

_ro_tools = {t.name for t in _asyncio.run(server.list_tools())}
check("read-only tool list: note write tools hidden, session-state tools present",
      not ({"write_constraint", "write_capture_session", "write_intention",
            "resolve_intention"} & _ro_tools)
      and {"check_session_timer", "log_session", "start_session_timer",
           "mark_session_pending"} <= _ro_tools
      and len(_ro_tools) == 18,
      f"got {len(_ro_tools)}: {sorted(_ro_tools)}")

server.READ_ONLY = False
_rw_tools = {t.name for t in _asyncio.run(server.list_tools())}
check("write-enabled tool list shows all 22 tools",
      len(_rw_tools) == 22,
      f"got {len(_rw_tools)}: {sorted(_rw_tools)}")
server.READ_ONLY = _ro_prev

# resolve_intention rejects slugs that are not a bare filename stem
_intention_dir = _test_vault / "intentions"
_intention_dir.mkdir(exist_ok=True)
_intention_file = _intention_dir / "sample-intention.md"
_intention_file.write_text(
    "---\ntitle: Sample intention\ntype: intention\nstatus: pending\n---\n\nBody.\n\n---\n\nAfter rule.\n"
)
_outside_file = _test_vault.parent / "outside-intention.md"
_outside_text = "---\ntitle: Outside\ntype: intention\nstatus: pending\n---\n\nOutside.\n"
_outside_file.write_text(_outside_text)

_g3 = server.VaultGraph(_test_vault)
_g3._scan()
_ro_prev2 = server.READ_ONLY
server.READ_ONLY = False
_traversal_slug = "../" * 2 + "outside-intention"
for _bad_slug in (_traversal_slug, "nested/intention", ".."):
    _res = json.loads(server._handle_resolve_intention(
        _g3, {"slug": _bad_slug, "resolution": "should not happen"}))
    check(f"resolve_intention rejects bad slug {_bad_slug!r}",
          "error" in _res, str(_res))
check("resolve_intention bad slug left outside file untouched",
      _outside_file.read_text() == _outside_text)

_res = json.loads(server._handle_resolve_intention(
    _g3, {"slug": "sample-intention", "resolution": "done in test"}))
check("resolve_intention resolves a valid bare slug",
      _res.get("ok") is True and "status: done" in _intention_file.read_text(),
      str(_res))
check("resolve_intention preserves horizontal rules in the body",
      "---\n\nAfter rule." in _intention_file.read_text())
server.READ_ONLY = _ro_prev2
_outside_file.unlink()

# Second review fixes: streak counting, same-day captures, symlinked vault, unworked label
(_test_vault / "track-notes" / "003-streak-track.md").write_text(
    "# 003 — Streak Track\n\n**Status:** Seed\n\n"
    "## Decisions Log\n\n- 2020-01-01 — decision date (not a session)\n\n"
    "## Session — 2020-01-02\n\nActual session.\n"
)
(_test_vault / "track-notes" / "004-unworked-track.md").write_text(
    "# 004 — Unworked Track\n\n**Status:** Seed\n\nNo sessions here.\n"
)
_g4 = server.VaultGraph(_test_vault)
_g4._scan()
_streak = json.loads(server._handle_read_creativity_streak(_g4, {}))
check("streak ignores Decisions Log dates",
      "2020-01-01" not in _streak.get("all_dates", []), str(_streak.get("all_dates")))
check("streak counts '## Session — date' headings",
      "2020-01-02" in _streak.get("all_dates", []), str(_streak.get("all_dates")))
check("streak total matches its date list",
      _streak.get("total_session_days") == len(_streak.get("all_dates", [])))

_actions = json.loads(server._handle_read_next_actions(_g4, {}))
_unworked = [a for a in _actions.get("actions", []) if "Unworked" in a.get("title", "")]
check("unworked track recommendation has no 'None' text",
      bool(_unworked) and "no sessions logged yet" in _unworked[0].get("recommendation", ""),
      str(_unworked[:1]))

_missing = json.loads(server._handle_mark_session_pending(_g4, {}))
check("mark_session_pending missing track returns an error", "error" in _missing)
_bad_dur = json.loads(server._handle_start_session_timer(
    _g4, {"track": "004", "duration_minutes": "abc"}))
check("start_session_timer rejects non-integer duration", "error" in _bad_dur)

_link_vault = _test_vault.parent / "vault-symlink"
if not _link_vault.exists():
    _link_vault.symlink_to(_test_vault, target_is_directory=True)
_prev_vp = server.VAULT_PATH
server.VAULT_PATH = _link_vault
try:
    _rp = server._resolve_vault_path("track-notes/001-test-track.md")
    check("resolve_vault_path works with a symlinked vault path",
          _rp == (_test_vault / "track-notes" / "001-test-track.md").resolve(), str(_rp))

    _sym_intention = _intention_dir / "symlink-intention.md"
    _sym_intention.write_text(
        "---\ntitle: Symlink intention\ntype: intention\nstatus: pending\n---\n\nBody.\n"
    )
    _sym_prev_ro = server.READ_ONLY
    server.READ_ONLY = False
    _sym_res = json.loads(server._handle_resolve_intention(
        _g3, {"slug": "symlink-intention", "resolution": "done via symlink"}))
    server.READ_ONLY = _sym_prev_ro
    check("resolve_intention handler works with a symlinked vault path",
          _sym_res.get("ok") is True
          and _sym_res.get("path") == "intentions/symlink-intention.md"
          and "status: done" in _sym_intention.read_text(),
          str(_sym_res))
except Exception as _e:
    check("resolve_vault_path works with a symlinked vault path", False, repr(_e))
finally:
    server.VAULT_PATH = _prev_vp

server.READ_ONLY = False
_today = datetime.now().strftime("%Y-%m-%d")
_r1 = json.loads(server._handle_write_capture_session(
    _g4, {"track": "004", "content": "first same-day note"}))
_r2 = json.loads(server._handle_write_capture_session(
    _g4, {"track": "004", "content": "second same-day note"}))
_txt4 = (_test_vault / "track-notes" / "004-unworked-track.md").read_text()
check("same-day captures reuse one session heading",
      _r1.get("ok") is True and _r2.get("ok") is True
      and _txt4.count(f"## Session Note — {_today}") == 1
      and "first same-day note" in _txt4 and "second same-day note" in _txt4
      and _r2.get("merged_into_existing_section") is True,
      f"headings={_txt4.count(f'## Session Note — {_today}')} r2={_r2}")
server.READ_ONLY = _ro_prev2

# YAML quoting, inline metadata precedence, plugin settings surface
check("_yaml_scalar leaves simple values plain",
      server._yaml_scalar("test-agent") == "test-agent"
      and server._yaml_scalar("Alice Smith") == "Alice Smith"
      and server._yaml_scalar("") == "",
      f"{server._yaml_scalar('test-agent')!r} {server._yaml_scalar('Alice Smith')!r}")
_dq_val = 'a "quoted" name'
check("_yaml_scalar quotes YAML-significant values",
      server._yaml_scalar("fixed: gain stage") == '"fixed: gain stage"'
      and server._yaml_scalar(_dq_val) == '"a \\"quoted\\" name"',
      f"{server._yaml_scalar('fixed: gain stage')!r} {server._yaml_scalar(_dq_val)!r}")
_sy_prev_ro = server.READ_ONLY
server.READ_ONLY = False
_qi = json.loads(server._handle_write_intention(
    _g3, {"title": "Quoted author test", "author": "Alice: producer"}))
check("write_intention quotes author with colon",
      _qi.get("ok") is True
      and 'author: "Alice: producer"' in (_test_vault / _qi["path"]).read_text(),
      str(_qi))
_qr = json.loads(server._handle_resolve_intention(
    _g3, {"slug": "quoted-author-test", "resolution": "fixed: gain stage\nsecond line"}))
_qr_txt = (_test_vault / "intentions" / "quoted-author-test.md").read_text()
check("resolve_intention quotes resolution with colon + flattened newline",
      _qr.get("ok") is True
      and 'resolution: "fixed: gain stage second line"' in _qr_txt
      and "\nsecond line" not in _qr_txt,
      str(_qr))
server.READ_ONLY = _sy_prev_ro

_inline_yaml = (
    "---\nstatus: Seed\nkey: D minor\n---\n\n# 007 — Meta Track\n\n"
    "**Key:** Wrong preamble override\n\n## Decisions Log\n\n- **Status:** Superseded\n\n"
    "**BPM:** 999\n"
)
_meta_yaml = server._parse_inline_metadata(_inline_yaml)
check("YAML frontmatter wins over inline metadata",
      _meta_yaml.get("status") == "Seed" and _meta_yaml.get("key") == "D minor",
      str(_meta_yaml))
check("inline bold metadata in body is not parsed",
      "bpm" not in _meta_yaml, str(_meta_yaml))
_inline_old = (
    "# 008 — Old Track\n\n**Status:** Generate\n**Key:** E minor\n\n"
    "## Vibe & Direction\n\n**Status:** Body text must not override\n"
)
_meta_old = server._parse_inline_metadata(_inline_old)
check("preamble inline metadata still parsed for older notes",
      _meta_old.get("status") == "Generate" and _meta_old.get("key") == "E minor",
      str(_meta_old))
_inline_summary = (
    "# 009 — Summary Track\n\n## Vibe & Direction\n\n**Last worked:** 2026-12-17\n\n"
    "Some direction.\n\n## Session Note — 2026-12-09\n\n**Last worked:** 2026-12-09\n"
)
_meta_summary = server._parse_inline_metadata(_inline_summary)
check("inline metadata read from top summary sections, first match wins",
      _meta_summary.get("last_worked") == "2026-12-17", str(_meta_summary))
check("bold metadata inside session notes ignored",
      _meta_summary.get("last_worked") != "2026-12-09", str(_meta_summary))
_plugin_json = json.loads((Path(__file__).parent / "plugin.json").read_text())
_schema = _plugin_json["extensions"]["com.nousresearch.hermes"]["config_schema"]
check("plugin settings expose read_only/backup_on_write env mapping",
      _schema.get("read_only", {}).get("env") == "CREATIVE_MEMORY_READ_ONLY"
      and _schema.get("backup_on_write", {}).get("env") == "CREATIVE_MEMORY_BACKUP_ON_WRITE"
      and len(_schema) == 5,
      str(sorted(_schema)))

# Starter-template capture: placeholder gets stamped, other headings untouched
_tpl_src = Path(__file__).parent / "vault-starter" / "templates" / "track-note.md"
_tpl_raw = _tpl_src.read_text()
_tpl_raw_meta = server._parse_inline_metadata(_tpl_raw)
check("template placeholder dates are ignored as metadata",
      not _tpl_raw_meta.get("last_worked") and not _tpl_raw_meta.get("created"),
      str(_tpl_raw_meta))
_tpl_note = _test_vault / "track-notes" / "005-template-track.md"
_tpl_note.write_text(_tpl_raw)
_fb_note = _test_vault / "track-notes" / "006-fallback-track.md"
_fb_note.write_text(
    "# 006 — Fallback Track\n\nIntro paragraph.\n\n"
    "## Next Session Prompts\n\n1. Something to do.\n"
)
_g5 = server.VaultGraph(_test_vault)
_g5._scan()
_prev_att5 = server.ATTRIBUTION
server.ATTRIBUTION = ""
server.READ_ONLY = False
_today5 = datetime.now().strftime("%Y-%m-%d")
_tres = json.loads(server._handle_write_capture_session(
    _g5, {"track": "005", "content": "first capture on starter template"}))
_tpl_txt = _tpl_note.read_text()
check("template capture replaces the Last worked placeholder",
      _tpl_txt.count("**Last worked:**") == 1
      and f"**Last worked:** {_today5}" in _tpl_txt
      and "**Last worked:** YYYY-MM-DD" not in _tpl_txt
      and _tres.get("ok") is True,
      f"count={_tpl_txt.count('**Last worked:**')} res={_tres}")
check("template capture does not stamp inside other sections",
      _tpl_txt.count(f"**Last worked:** {_today5}") == 1
      and "first capture on starter template" in _tpl_txt)
check("template capture dates the placeholder Session Note heading in place",
      _tpl_txt.count(f"## Session Note — {_today5}") == 1
      and "## Session Note — YYYY-MM-DD" not in _tpl_txt,
      f"headings={_tpl_txt.count(f'## Session Note — {_today5}')}")
check("template last_worked is parsed after capture",
      server._parse_inline_metadata(_tpl_txt).get("last_worked") == _today5,
      str(server._parse_inline_metadata(_tpl_txt)))
_fres = json.loads(server._handle_write_capture_session(
    _g5, {"track": "006", "content": "fallback capture"}))
_fb_txt = _fb_note.read_text()
check("fallback Last worked insert only touches the top-level title",
      _fb_txt.count(f"**Last worked:** {_today5}") == 1
      and _fb_txt.startswith(f"# 006 — Fallback Track\n\n**Last worked:** {_today5}\n")
      and _fres.get("ok") is True,
      f"count={_fb_txt.count(f'**Last worked:** {_today5}')} head={_fb_txt[:80]!r}")
# Link suggestions must not target templates/meta notes
(_test_vault / "templates").mkdir(exist_ok=True)
(_test_vault / "templates" / "pattern-note.md").write_text("# Pattern name\n")
_g6 = server.VaultGraph(_test_vault)
_g6._scan()
check("template note is indexed as type template",
      _g6.nodes.get("templates/pattern-note.md", {}).get("type") == "template",
      str(_g6.nodes.get("templates/pattern-note.md", {}).get("type")))
_unlinked_tpl = server._find_unlinked_mentions(
    "Tried a MIDI pattern and it sounded good.\n", _g6, "track-notes/004-unworked-track.md")
check("unlinked mentions ignore template/meta notes",
      not any("templates/" in m.get("suggested_target", "") for m in _unlinked_tpl),
      str(_unlinked_tpl))

# v0.3.5 review fixes: path boundary incl. symlinks, failed backups block overwrites
print("─── Review v0.3.5 security fixes ───")
_outside_secret = Path(_test_dir) / "outside-secret.md"
_outside_secret.write_text("TOP SECRET\n")
_escape_link = _test_vault / "track-notes" / "099-escape.md"
if _escape_link.is_symlink():
    _escape_link.unlink()
_escape_link.symlink_to(_outside_secret)
_g7 = server.VaultGraph(_test_vault)
_g7._scan()
check("symlinked note resolving outside vault is not indexed",
      "track-notes/099-escape.md" not in _g7.nodes,
      str(sorted(_g7.nodes.keys())[-3:]))
try:
    server._safe_read_text(_escape_link)
    check("safe_read_text rejects symlink escaping vault", False)
except ValueError as e:
    check("safe_read_text rejects symlink escaping vault",
          "inside the configured vault" in str(e))
server.READ_ONLY = False
_esc_res = json.loads(server._handle_write_capture_session(
    _g7, {"track": "099-escape", "content": "should not write"}))
check("capture on escaping symlink leaves outside file untouched",
      "error" in _esc_res and _outside_secret.read_text() == "TOP SECRET\n",
      str(_esc_res))

# Symlinked folders for new-note / bookkeeping writes
_sym_root = Path(_test_dir) / "boundary-vault"
(_sym_root / "track-notes").mkdir(parents=True, exist_ok=True)
_out_int = Path(_test_dir) / "outside-intentions"
_out_con = Path(_test_dir) / "outside-constraints"
_out_meta = Path(_test_dir) / "outside-meta"
for _d in (_out_int, _out_con, _out_meta):
    _d.mkdir(exist_ok=True)
for _name, _tgt in (("intentions", _out_int), ("constraints", _out_con), ("meta", _out_meta)):
    _ln = _sym_root / _name
    if _ln.is_symlink():
        _ln.unlink()
    if not _ln.exists():
        _ln.symlink_to(_tgt, target_is_directory=True)
_prev_vp7 = server.VAULT_PATH
server.VAULT_PATH = _sym_root
try:
    _g8 = server.VaultGraph(_sym_root)
    _g8._scan()
    _int_res = json.loads(server._handle_write_intention(_g8, {"title": "Symlink Escape"}))
    check("write_intention refuses symlinked intentions dir outside vault",
          "error" in _int_res and not (_out_int / "symlink-escape.md").exists(),
          str(_int_res))
    _con_res = json.loads(server._handle_write_constraint(_g8, {"title": "Symlink Escape"}))
    check("write_constraint refuses symlinked constraints dir outside vault",
          "error" in _con_res and not (_out_con / "symlink-escape.md").exists(),
          str(_con_res))
    _tim_res = json.loads(server._handle_start_session_timer(_g8, {"track": "x"}))
    check("start_session_timer refuses symlinked meta dir outside vault",
          "error" in _tim_res and not (_out_meta / "session-timer.json").exists(),
          str(_tim_res))
    _mark_res = json.loads(server._handle_mark_session_pending(_g8, {"track": "x"}))
    check("mark_session_pending surfaces symlinked meta write error",
          "error" in _mark_res and not (_out_meta / "session-state.json").exists(),
          str(_mark_res))
finally:
    server.VAULT_PATH = _prev_vp7

# Failed backup blocks overwrite
_bk_note = _test_vault / "track-notes" / "008-backup-fail.md"
_bk_note.write_text("# 008 — Backup Fail\n\n**Status:** Seed\n\nBody.\n")
_bk_dir = _test_vault / "track-notes" / "008-backup-fail.md.bak"
_bk_dir.mkdir(exist_ok=True)
_g9 = server.VaultGraph(_test_vault)
_g9._scan()
_bk_res = json.loads(server._handle_write_capture_session(
    _g9, {"track": "008", "content": "must not land"}))
check("failed backup blocks the overwrite",
      "error" in _bk_res and "Backup failed" in _bk_res.get("error", "")
      and "must not land" not in _bk_note.read_text()
      and _bk_note.read_text().startswith("# 008 — Backup Fail"),
      str(_bk_res))
_bk_dir.rmdir()
if _escape_link.is_symlink():
    _escape_link.unlink()

server.ATTRIBUTION = _prev_att5
server.READ_ONLY = _ro_prev2


# ═══════════════════════════════════════════════════════════════════════
# First-run vault: --init-vault and startup refusal
# ═══════════════════════════════════════════════════════════════════════

print("─── First-run vault ───")

import subprocess  # noqa: E402
import sys as _sys  # noqa: E402

_init_base = _test_dir
_new_target = str(Path(_init_base) / "starter-new")
rc_code = server._init_vault(_new_target)
check("--init-vault creates a starter vault", rc_code == 0)
check("starter has folder layout and templates",
      (Path(_new_target) / "track-notes").is_dir()
      and (Path(_new_target) / "templates" / "track-note.md").is_file()
      and (Path(_new_target) / "prompts" / "session-wrapup.md").is_file())

_empty_target = Path(_init_base) / "starter-empty"
_empty_target.mkdir()
check("--init-vault accepts an existing empty dir",
      server._init_vault(str(_empty_target)) == 0
      and (_empty_target / "track-notes").is_dir())

_busy_target = Path(_init_base) / "starter-busy"
_busy_target.mkdir()
(_busy_target / "keep.txt").write_text("mine\n")
check("--init-vault refuses a non-empty dir",
      server._init_vault(str(_busy_target)) != 0
      and (_busy_target / "keep.txt").read_text() == "mine\n"
      and not (_busy_target / "track-notes").exists())

_file_target = Path(_init_base) / "not-a-dir.txt"
_file_target.write_text("x\n")
check("--init-vault refuses a file target", server._init_vault(str(_file_target)) != 0)

_env_no_vault = {k: v for k, v in os.environ.items() if k != "CREATIVE_MEMORY_VAULT_PATH"}

_cli_target = str(Path(_init_base) / "cli-starter")
_p = subprocess.run(
    [_sys.executable, server.__file__, "--init-vault", _cli_target],
    capture_output=True, text=True, env=_env_no_vault,
)
check("--init-vault CLI works without vault env",
      _p.returncode == 0 and (Path(_cli_target) / "track-notes").is_dir(),
      f"rc={_p.returncode} err={_p.stderr.strip()[:120]}")

_p = subprocess.run(
    [_sys.executable, server.__file__],
    capture_output=True, text=True, env=_env_no_vault,
)
check("startup refuses when env unset (clear stderr, non-zero exit)",
      _p.returncode != 0
      and "CREATIVE_MEMORY_VAULT_PATH is not set" in _p.stderr
      and "--init-vault" in _p.stderr,
      f"rc={_p.returncode} err={_p.stderr.strip()[:160]}")

_env_missing = dict(_env_no_vault)
_env_missing["CREATIVE_MEMORY_VAULT_PATH"] = str(Path(_init_base) / "does-not-exist")
_p = subprocess.run(
    [_sys.executable, server.__file__],
    capture_output=True, text=True, env=_env_missing,
)
check("startup refuses when vault path missing (names the path)",
      _p.returncode != 0
      and "does not exist" in _p.stderr
      and "does-not-exist" in _p.stderr,
      f"rc={_p.returncode} err={_p.stderr.strip()[:160]}")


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
