"""session_metrics — session counting + momentum (single source of truth).

Used by the creative-memory MCP server (server.py):

  Session       = one calendar day worked (NOT one note/heading)
  Session count = distinct session dates
  Last worked   = max(session_dates) — DERIVED, the metadata field is only a cache
  Momentum      = compute_momentum() formula below (frequency-aware)

Pure stdlib, zero dependencies, no side effects on import.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

# Matches all session heading forms in a track note:
#   ## Session Note — 2026-07-23
#   ## Session Wrapup - 2026-07-26 (Ad-hoc)
#   ## Session — 2026-07-22
_SESSION_HEADING_RE = re.compile(
    r"^## Session(?:\s+(?:Note|Wrapup|Reflection))?\s*[—–-]?\s*(\d{4}-\d{2}-\d{2})",
    re.MULTILINE,
)


def session_dates(text: str) -> list[str]:
    """Distinct session dates from a track note, sorted newest first.

    Dedupes by DATE, not heading string: three notes on 07-27 count as one
    session; '## Session — 07-22' and '## Session Note — 07-22' also merge.
    """
    return sorted({m.group(1) for m in _SESSION_HEADING_RE.finditer(text)},
                  reverse=True)


def last_worked(dates: list[str]) -> str:
    """Most recent session date (derived). Empty string if no sessions."""
    return dates[0] if dates else ""


def compute_momentum(session_dates_list: list[str], status: str = "") -> dict:
    """Frequency-aware momentum.

    Returns: {score, tier, sessions_7d, sessions_14d, days_since_last, label}
    Tiers: hot > 0.5, warm > 0.2, cooling > 0.05, cold <= 0.05,
           unworked = no sessions ever.
    """
    today = datetime.now().date()
    parsed: list = []
    for d in session_dates_list:
        try:
            parsed.append(datetime.strptime(d, "%Y-%m-%d").date())
        except ValueError:
            continue
    parsed.sort(reverse=True)

    if not parsed:
        return {
            "score": 0.0,
            "tier": "unworked",
            "sessions_7d": 0,
            "sessions_14d": 0,
            "days_since_last": None,
            "label": "New — never opened",
        }

    last = parsed[0]
    days_since = (today - last).days

    # Recency: 1.0 today, decays hyperbolically
    recency = 1.0 / (days_since + 1)

    # Frequency: sessions in last 14 days, capped at 1.0 (daily-equivalent)
    cutoff_14 = today - timedelta(days=14)
    cutoff_7 = today - timedelta(days=7)
    sessions_14d = sum(1 for d in parsed if d >= cutoff_14)
    sessions_7d = sum(1 for d in parsed if d >= cutoff_7)
    frequency = min(sessions_14d / 7.0, 1.0)

    # Status boost: early-stage tracks get 1.5x momentum
    active_statuses = ("seed", "generate", "idea")
    boost = 1.5 if status.lower() in active_statuses else 1.0

    momentum = (recency * 0.6 + frequency * 0.4) * boost

    if momentum > 0.5:
        tier = "hot"
    elif momentum > 0.2:
        tier = "warm"
    elif momentum > 0.05:
        tier = "cooling"
    else:
        tier = "cold"

    if tier == "hot":
        label = f"Hot — worked {'today' if days_since == 0 else f'{days_since}d ago'}"
    elif tier == "warm":
        label = f"Warm — last worked {days_since}d ago"
    elif tier == "cooling":
        label = f"Cooling — last worked {days_since}d ago"
    else:
        label = f"Cold — last worked {days_since}d ago"

    return {
        "score": round(momentum, 4),
        "tier": tier,
        "sessions_7d": sessions_7d,
        "sessions_14d": sessions_14d,
        "days_since_last": days_since,
        "label": label,
    }
