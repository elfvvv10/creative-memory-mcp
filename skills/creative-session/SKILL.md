---
name: creative-session
description: Run a production session with Creative Memory — start, capture during, and close with a guided or verbal wrap-up.
---

# Creative Session

A repeatable routine for working alongside a producer who keeps a Creative Memory vault — markdown notes read and written through the `creative-memory` MCP server. The note conventions and house rules live in `AGENT-README.md`; this file is the *routine* that uses them.

## When to use

When the producer starts a session, checks in mid-session, or finishes one ("I'm going in on <track>", "just had a session", "wrap this up"), or asks what to work on next.

## Read-only gate — before any direct file edit

The server defaults to read-only (`CREATIVE_MEMORY_READ_ONLY=true`). MCP write tools enforce this themselves, but plain markdown edits with your own file tools do not pass through the server. **Before creating or editing any vault file directly, call `read_creative_status` and require `read_only` to be explicitly `false`.**

- If `read_only` is `true`, missing, or you cannot check it: make **no** file edits. Show the draft in chat and tell the producer you will write it once they enable write mode (`CREATIVE_MEMORY_READ_ONLY=false`, then restart/reload).
- If `read_only` is `false`: the direct edits in steps 3 and 4 below are allowed.

## The loop

### 1. Start of session

1. `read_creative_status` — where things stand (and the read-only gate above).
2. `read_next_actions` (if they're asking what to work on) or `read_track_dashboard` for the chosen track.
3. If the chosen track has no note yet (first run, or a new track), create it as a plain markdown file from `templates/track-note.md` — only after the read-only gate confirms write mode. Fill the frontmatter placeholders (`title`, `track_id`, `created`) and give it real content; there is no MCP tool that creates a track note.
4. Read the top items of `Next Session Prompts` back to them — they are starting points already written down, not a plan you invented.
5. Let the producer decide what happens. Don't hand them a schedule.

### 2. During the session

- Capture as it happens: `write_capture_session` with the producer's words. One session = one calendar day — you can add to the same day's note.
- If they mention a pattern or another note by name, wikilink it.
- Don't interrupt the work to tidy the vault.

### 3. End of session — the wrap-up

The producer chooses the style on the day. Both modes produce the same written record.

**Guided — the five questions.** Ask them in order, one at a time, and wait for each answer before asking the next. Read the exact list from `prompts/session-wrapup.md` in the vault rather than relying on memory:

1. What went well, and why?
2. What surprised you?
3. What decision changed the track's direction?
4. What can improve, and how?
5. What's the next thing you want to hear differently?

**Verbal — pre-populate the five.** If they would rather just talk it through, let them give a freeform debrief, then draft the five answers **from what they said**, in their words, and show them: "Here are the five from what you said — confirm, adjust, or tell me to change any." Their confirmation is the answer. If the producer already gave a freeform brain-dump for capture this session, treat that as the start of verbal mode — draft the five from it and ask them to confirm or fill the gaps rather than asking all five cold.

Rules for either mode:

- Only record what the producer actually said. Never answer a question they didn't answer — leave it blank and mark it "not answered" (or "wrap-up declined" if they don't want one). Never invent a surprise, a decision, or a rating.
- Quote their phrasing where the wording matters.
- Any observation that is yours, not theirs, is labelled as an observation — never passed off as their answer.
- If the session didn't produce answers (they skipped the wrap-up), one line saying so is the record. Don't fill it in.

### 4. Write it down

- Track-note creation and these edits (reflection, Next Session Prompts, Decisions Log, current state) are plain markdown edits with your file tools — only after the read-only gate above confirms `read_only: false`. There is no MCP tool that creates or rewrites a whole track note. `write_capture_session`, `log_session` and the timer tools are the tool-backed parts.
- Put the reflection under `## Session Reflection — YYYY-MM-DD` — or fold it into that day's `## Session Note — YYYY-MM-DD` when it is one write-up. (The server only recognises `##`-level session headings.)
- Rewrite `## Next Session Prompts` when the session changed the next step — top item first, concrete enough to start without having to decide.
- Add dated bullets to `## Decisions Log` for anything that changed direction.
- `write_capture_session` already stamps `**Last worked:**` to today — confirm it reads today (fix any other stale stamp by hand). When creating a note from `templates/track-note.md`, write the `**Current state (YYYY-MM-DD):**` line with today's date.
- `log_session` — 3–5 bullets: what worked, what didn't, surprises, things worth knowing.

## Don't

- Don't answer the wrap-up questions on the producer's behalf, and don't pad the record.
- Don't turn a capture into an essay — short and accurate beats long and polished.
- Don't start a new session heading for the same calendar day.
