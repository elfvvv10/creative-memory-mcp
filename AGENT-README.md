# Creative Memory — a guide for the AI agent

You have an MCP server called **`creative-memory`**. It gives you 22 tools over a folder of markdown notes: a producer's creative vault. This guide tells you what the vault contains, the conventions the tools expect, which tool to call when, and the house rules for writing into someone's creative memory without bending it.

Read this once, then call `read_creative_status` to see where things stand.

## The session skill — use it

If the **`creative-session`** skill is available to you, follow it. It is the recommended routine for a real working session and the producer's preferred script for using this vault: check status and next prompts at the start, capture notes as they happen, then close with the guided five-question wrap-up (or let the producer talk it through and confirm your draft) and write the reflection into the track note. This guide gives you the conventions; the skill is the routine that applies them.

The Hermes plugin installs the skill automatically (it appears as `creative-memory:creative-session`). No skill installed? You can still do all of this yourself with the tools below — the skill is recommended, not required.

## What this is

A vault is an Obsidian-style folder of plain `.md` files. The producer writes notes about their tracks; you read them, keep them current, and write new ones. The server reads and writes those files through the tools — no database, no cloud, no audio.

The point is not "an assistant that takes notes". The point is that things written months apart stay findable, linked, dated and honest.

## Vault layout

| Folder | Holds | Note type |
|---|---|---|
| `track-notes/` | One file per track — the master note | track |
| `production-flows/` | One file per documented production pattern or technique | pattern |
| `references/` | Reference tracks, design notes, external material | reference |
| `intentions/` | Commitments, obligations, scheduled tasks | intention |
| `constraints/` | Executable rules that prevent repeating known mistakes | constraint |
| `sessions/` | Optional standalone session wrap-up notes (template `templates/session-note.md`; the `read_search_vault` `sessions` scope). The normal session loop does **not** write here — it records `## Session Note — YYYY-MM-DD` inside the track note and the log in `meta/session-log.md`, so this folder stays empty unless you choose to use a separate per-day note | session |
| `prompts/` | Rituals the producer uses (e.g. a session wrap-up) | — |
| `templates/` | Starting templates for new notes | template |
| `meta/` | session log, timer state | meta |

## Note conventions

### Track notes — `track-notes/<id>-<slug>.md`

YAML frontmatter, then markdown. Fields the server reads:

```yaml
title: "260101 — Example Track (working title)"
track_id: "260101-example-track"
status: "Seed"
bpm: 120
key: "A minor"
genre: ""
created: 2026-01-01
```

`status` is a short label — Seed, Generate, Arrangement, Mix, Complete, or whatever vocabulary the producer uses. `last_worked` is derived from session dates, not stored truth.

`##` sections the dashboard understands (these exact headings). **Only a little is actually required** — frontmatter `title`, `track_id`, `status`, and the `## Session Note — YYYY-MM-DD` headings. A missing section is simply an empty field, not an error: use what is useful and skip the rest.

- `## Vibe & Direction` — what the track is for, in the producer's words. Keep a dated current-state line: `**Current state (YYYY-MM-DD):** …`. Also carries a `**Last worked:** YYYY-MM-DD` stamp.
- `## Arrangement Sketch` — structure in words
- `## Sound Design` — instruments, presets, processing
- `## Mix Notes`
- `## Next Session Prompts` — the next session's starting points, in priority order
- `## Decisions Log` — dated bullets: `### YYYY-MM-DD` then `- **Decision** — what was decided, and why`
- `## Session Note — YYYY-MM-DD` — one per session day (see below)

Other conventional sections: `## Element Inventory`, `## Scope Discipline`, `## Parking Lot` (deferred items — not next-session work; revisit before the track is done).

### Session notes

Heading: `## Session Note — YYYY-MM-DD` (an en dash, em dash or hyphen all work; `## Session —` and `## Session Reflection —` are recognised too). Sub-details go in `###` headings.

- **One session = one calendar day.** Three notes on the same day count as one session.
- **Session count = distinct session dates**, and **last worked = the newest date** (derived from the headings — never argue with it).
- **Order:** entries are dated, so either order works — `write_capture_session` appends to the end of the note. Newest-first at the top is a nicer read if you are writing the section yourself (update `**Last worked:**` to the session date when you do); it is not required.
- A session note records **what happened and what the producer said**. Quote their words where the wording matters. Do not write a debrief they didn't give.

`## Session Reflection — YYYY-MM-DD` is for the producer's answers to a wrap-up (see `prompts/session-wrapup.md`). A wrap-up can run two ways, and the producer chooses on the day: **guided** — you ask the five questions from that file one at a time — or **verbal** — they give a freeform debrief and you pre-populate the five answers from what they said for them to confirm or edit. If the producer already gave a freeform brain-dump for capture this session, treat that as the start of verbal mode: draft the five from their words and ask them to confirm or fill the gaps rather than asking all five cold. In both: never answer a question they didn't answer (leave it blank, "not answered"), and if they skip the wrap-up, record "wrap-up declined" in one line rather than writing one.

### Pattern notes — `production-flows/*.md`

One documented pattern or technique per file. Frontmatter `title:` and `type: pattern`. Body: what it is, when it applies, how. Link the tracks it appears in with wikilinks.

### Reference notes — `references/*.md`

Reference tracks or design principles. Frontmatter `title:`, `type: reference`.

### Intentions — `intentions/*.md`

```yaml
---
type: intention
status: pending            # pending → done
created: 2026-12-17T10:00:00
due: 2026-12-20
recurrence: none
author: ""
resolved_at: null
resolution: null
---
```

`##` body: what the commitment is. The tools parse the frontmatter — keep the keys exactly as above.

### Constraints — `constraints/*.md`

```yaml
---
constraint_type: constraint     # a lesson (needs interpretation) vs a constraint (prevents a mistake)
scope: global                   # track | project | global
status: active                  # active | draft | deprecated
created: 2026-12-17T10:00:00
author: ""
related_notes: ""
---
```

Body: the rule, stated so it can be checked.

### Wikilinks

`[[note-stem]]` or `[[note-stem|display text]]`. Use one the moment you mention another note by name — the link graph, backlinks, orphan detection and unlinked-mention tools all depend on them.

## The tools — when to call which

**Reading the vault**
- `read_creative_status` — start here. Snapshot of the vault: active tracks, patterns, link stats, what needs attention
- `read_track_dashboard` — the full dashboard for one track. **Call this before writing anything to a track.** Sections are trimmed to ~500–800 characters, so it is a safe way to orient without loading the file. (`session.current_session` is the optional legacy `## Current Session` scratch section, which may carry `**valid_until:** YYYY-MM-DD`; it is empty when the note has no such section — it is not today's Session Note.)
- `read_search_vault` — search, scoped to `tracks`, `patterns`, `references`, `sessions` or `all`
- `read_patterns` — every pattern and which tracks use them
- `read_cross_track_query` — tracks sharing a pattern, reference, technique, key or status
- `read_backlinks` — everything that links to a note
- `read_link_graph` — graph summary, edges, adjacency, or a note's neighbourhood
- `read_creativity_streak` — consecutive-day streak computed from session dates

**Link-graph health**
- `read_link_health` — broken links, orphans, dead-ends, hub notes, density
- `read_find_orphans` — notes with no incoming links, with suggested parents
- `read_suggest_links` — mentions that should be links (`auto_fix=true` writes high-confidence ones)

**What to do next**
- `read_next_actions` — momentum-ranked tracks, stalled-bottleneck detection, cross-track opportunities, a recommendation

**Session loop**
- `start_session_timer` / `check_session_timer` / `mark_session_pending` — timer and pending flags
- `log_session` — append a 3–5 bullet entry to `meta/session-log.md`
- `write_capture_session` — append a dated `## Session Note — <today>` to a track note, auto-linking patterns it detects

Track-note creation and other note edits (reflection, Next Session Prompts, Decisions Log, current state) are plain markdown edits with your file tools — **only when `read_creative_status` has confirmed `read_only: false`**; if read-only is true or unknown, draft in chat and do not touch files. There is no MCP tool that creates or rewrites a whole track note.

**Intentions and constraints**
- `read_intentions` / `write_intention` / `resolve_intention`
- `read_constraints` / `write_constraint`

## House rules

1. **Read before you write.** `read_track_dashboard` first; know what's there before adding to it.
2. **Record, don't invent.** A session note is what happened and what the producer said. Quote their words. If they didn't answer the wrap-up questions, don't answer them for them — note that the wrap-up wasn't taken. (The wrap-up can be guided — you ask the five questions — or verbal — they debrief and you pre-populate the five for them to confirm. Either way only their words go in.)
3. **Date everything.** `## Session Note — YYYY-MM-DD`; dated Decision bullets; a current-state line that says when it was true.
4. **One session = one calendar day.** Don't create a second heading for the same day and don't count headings as sessions.
5. **Contradictions are settled by date.** The newest dated entry wins. The current-state line at the top of `Vibe & Direction` is the truth; `Decisions Log` is history. If two statements conflict and the dates don't settle it, *flag it to the producer* — don't quietly pick one.
6. **Supersede, don't delete.** Correct a decision with a new dated entry ("… — superseded 2026-01-04").
7. **Mind the link graph.** Wikilink notes you mention; the graph tools can't see plain text.
8. **Writes need opt-in.** The server defaults to `CREATIVE_MEMORY_READ_ONLY=true`: note write tools are hidden and refuse; with `false`, all 22 tools work and each note overwrite requires a successful backup to `<name>.md.bak` first (if the backup cannot be written, the write is refused). **Direct markdown edits with your own file tools need the same opt-in:** call `read_creative_status` and only create/edit vault files when `read_only` is explicitly `false`; if it is `true` or unknown, draft in chat instead. The MCP server can enforce its tools but cannot sandbox your file tools. One documented exception: `log_session`, `start_session_timer` and `mark_session_pending` still write their small `meta/` bookkeeping files (`session-log.md`, `session-state.json`, `session-timer.json`) in read-only mode — they never touch your notes.
9. **Token discipline.** Notes grow long over months. Read dashboards and search results, not whole files; don't dump a track note unless asked.
10. **The producer is the author.** You keep the memory; they make the calls.
11. **Settings come from the environment, not the code.** Optional: `CREATIVE_MEMORY_ATTRIBUTION` (a name included in capture lines: `— <name>, captured via Creative Memory MCP`) and `CREATIVE_MEMORY_AUTHOR_DEFAULT` (default author for new intentions/constraints). Leave unset when the producer has no preference.

## First run — an empty vault

1. `read_creative_status` → it will say the vault is empty or nearly empty.
2. The vault skeleton came from `vault-starter/` in the repo you installed from — use its folder layout and `templates/`. (If there is no vault yet, `server.py --init-vault <path>` creates one from the starter; it will not write into a non-empty directory.)
3. Creating a track note from `templates/track-note.md`: first confirm the read-only gate (`read_creative_status` → `read_only: false`), then fill the frontmatter placeholders (`title`, `track_id`, `created`) and write real content (including a dated `**Current state (YYYY-MM-DD):**` line). In read-only or when you cannot check, draft the note in chat instead of writing files. `write_capture_session` fills `**Last worked:**` and the `## Session Note — YYYY-MM-DD` heading on first capture — or date them yourself when you create the note.
4. Backfill nothing. The first session note is what *they* did and said today.

## If something looks wrong

The vault is plain text — you can open any note directly. If a tool returns something odd (a missing title, an empty section), check the frontmatter and headings first: the tools are literal about `## Vibe & Direction`, `## Session Note — YYYY-MM-DD` and `[[wikilinks]]`.
