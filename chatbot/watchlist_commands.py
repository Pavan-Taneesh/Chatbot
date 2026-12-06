"""Chat commands for the watchlist. Handled locally, no AI call.

handle_watchlist_command(message, titles) returns a reply string, or None when
the message is not a watchlist command (the normal bot then answers).
"""
import re

from chatbot import watchlist as wl
from chatbot.dataset import find_named_title
from chatbot.domain_detector import detect_domain

_RECO = re.compile(
    r"recommend|suggest|similar|something (?:like|else)|what (?:should|next)|\bnext\b|\bany good\b",
    re.IGNORECASE,
)
_HAS_LIST = re.compile(r"watch ?list|\blist\b", re.IGNORECASE)

_REMOVE = re.compile(r"\b(?:remove|delete|take|clear)\b", re.IGNORECASE)
_MARK = re.compile(r"\bmark\b.*\bas\b", re.IGNORECASE)
_ADD = re.compile(r"\b(?:add|put|save|include)\b", re.IGNORECASE)
_SHOW = re.compile(
    r"\b(?:show|view|see|display|open|check|what'?s|whats|what is|what are)\b.*(?:watch ?list|\blist\b)"
    r"|^\s*(?:my\s+)?watch ?list\s*[?.!]?\s*$"
    r"|what (?:am i|do i) (?:currently )?(?:watching|reading)",
    re.IGNORECASE,
)

_DROPPED = re.compile(r"\b(?:dropped|quit|gave up on|abandoned|stopped (?:watching|reading))\b", re.IGNORECASE)
_COMPLETED = re.compile(
    r"\bi(?:'ve| have)?\s+(?:just\s+|already\s+)?(?:finished|completed|watched|read|seen)\b"
    r"|\bdone with\b|\bfinished\b",
    re.IGNORECASE,
)
_CURRENT = re.compile(
    r"\bi(?:'m| am)\s+(?:currently\s+|now\s+)?(?:watching|reading)\b"
    r"|\bcurrently (?:watching|reading)\b|\b(?:i\s+)?(?:just\s+)?started (?:watching|reading)\b",
    re.IGNORECASE,
)
_WANT = re.compile(
    r"\bi\s+(?:want|wanna|plan|would like|'d like)\s+to\s+(?:watch|read|see)\b", re.IGNORECASE
)

_PREP = re.compile(r"\b(?:to|on|in|into|as)\b", re.IGNORECASE)


def _tail(message: str) -> str:
    """Text after the last 'to/on/in/into/as': 'add X to my completed list' -> 'my completed list'."""
    parts = _PREP.split(message)
    return parts[-1] if len(parts) > 1 else ""


def _status_in(text: str) -> str | None:
    t = text.lower()
    if re.search(r"complet|finish|\bdone\b|watched|\bread\b|\bseen\b", t):
        return "Completed"
    if re.search(r"drop|quit|abandon", t):
        return "Dropped"
    if re.search(r"current|watching|reading|in progress|started", t):
        return "Currently"
    if re.search(r"\bwant\b|plan|to watch|to read|later|\bwatch ?list\b", t):
        return "Want"
    return None


def _find(message: str, titles: list[dict]) -> dict | None:
    return find_named_title(message, titles, detect_domain(message, []))


def _describe(rec: dict) -> str:
    return f"**{rec['title']}** ({wl.list_of(rec)})"


def _set(rec: dict, status: str) -> str:
    old = wl.get_status(rec)
    if old == status:
        return f"{_describe(rec)} is already marked **{wl.STATUS_LABELS[status]}**."
    if not wl.set_status(rec, status):
        return "I could not save your watchlist. Check that the data folder is writable."
    if old:
        return f"Moved {_describe(rec)} from {old} to **{wl.STATUS_LABELS[status]}**."
    return f"Added {_describe(rec)} as **{wl.STATUS_LABELS[status]}**."


def _not_found() -> str:
    return (
        "I could not find that title in my dataset, so I cannot add it. "
        "Check the spelling, or pick it in the sidebar under My watchlist."
    )


def _show(message: str) -> str:
    t = message.lower().replace("reading list", "list")
    status = None
    if re.search(r"\bdropped\b", t):
        status = "Dropped"
    elif re.search(r"complet|finished|watched|\bread\b", t):
        status = "Completed"
    elif re.search(r"current|watching|reading", t):
        status = "Currently"
    elif re.search(r"\bwant\b|plan to|to watch|to read", t):
        status = "Want"

    list_name = None
    for name, pattern in (
        ("anime", r"\banime\b"), ("manga", r"\bmanga\b"),
        ("book", r"\bbooks?\b|\bnovels?\b"), ("series", r"\bseries\b|\btv shows?\b"),
        ("movie", r"\bmovies?\b|\bfilms?\b"),
    ):
        if re.search(pattern, t):
            list_name = name
            break

    items = wl.entries(list_name, status)
    if not items:
        if not wl.entries():
            return (
                "Your watchlist is empty. Try \"add Death Note to my watchlist\" "
                "or use My watchlist in the sidebar."
            )
        return "Nothing on your watchlist matches that."

    lines = [f"**Your watchlist** ({len(items)} title{'s' if len(items) != 1 else ''})"]
    for name in wl.LISTS:
        group = [e for e in items if e.get("list") == name]
        if not group:
            continue
        lines.append(f"\n**{wl.LIST_LABELS[name]}**")
        for e in group:
            lines.append(f"- {e['title']}: {e['status']}")
    return "\n".join(lines)


def handle_watchlist_command(message: str, titles: list[dict]) -> str | None:
    msg = (message or "").strip()
    if not msg:
        return None

    # Explicit commands that mention a list.
    if _HAS_LIST.search(msg):
        if _REMOVE.search(msg):
            rec = _find(msg, titles)
            if not rec:
                return _not_found()
            if wl.remove(rec):
                return f"Removed {_describe(rec)} from your watchlist."
            return f"{_describe(rec)} is not on your watchlist."
        if _ADD.search(msg):
            rec = _find(msg, titles)
            if not rec:
                return _not_found()
            return _set(rec, _status_in(_tail(msg)) or "Want")

    if _MARK.search(msg):
        status = _status_in(_tail(msg))
        if status:
            rec = _find(msg, titles)
            return _set(rec, status) if rec else _not_found()

    if _SHOW.search(msg) and not _RECO.search(msg):
        return _show(msg)

    # Plain statements ("I finished Dune"). Skip questions and recommendation requests.
    if "?" in msg or _RECO.search(msg):
        return None
    for pattern, status in (
        (_DROPPED, "Dropped"), (_COMPLETED, "Completed"),
        (_CURRENT, "Currently"), (_WANT, "Want"),
    ):
        if pattern.search(msg):
            rec = _find(msg, titles)
            return _set(rec, status) if rec else None
    return None