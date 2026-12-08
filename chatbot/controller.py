import re
import traceback

from chatbot import watchlist
from chatbot.watchlist_commands import handle_watchlist_command
from chatbot.dataset import find_named_title, load_titles, search_titles
from chatbot.domain_detector import detect_domain
from chatbot.response_generator import generate_response

_TITLES = None

_NO_SPOILER = re.compile(
    r"no spoilers?|spoiler[- ]?free|without (any )?spoilers?"
    r"|without (revealing|spoiling)|(do not|don'?t) spoil"
    r"|(do not|don'?t) want (any )?spoilers?",
    re.IGNORECASE,
)
_ASKS_SPOILER = re.compile(
    r"\b(ending|the end|finale|how (does|did) .{0,40} (end|die)|dies?|death of|"
    r"twist|who (is|was) the (killer|culprit|villain)|what happens (at|in) the end)\b",
    re.I,
)

_SPOILER_BLOCK = {
    "on": (
        "Spoiler mode is on, so I can only share the opening premise. "
        "Switch it to Off in the sidebar if you want the ending."
    ),
}
_ABOUT_ASK = re.compile(
    r"^\s*(?:tell me about|what is|what's|who is|who's|describe|explain)\s+\S", re.I
)
_REC_WORDS = re.compile(
    r"\b(?:like|similar|recommend|suggest|something|anything|best|good|any|"
    r"difference|vs|versus|than)\b", re.I
)


def _get_titles() -> list[dict]:
    global _TITLES
    if _TITLES is None:
        _TITLES = load_titles()
    return _TITLES


def _spoiler_level(message: str, chosen: str) -> str:
    """Sidebar setting wins. Else detect a spoiler-free request in the message."""
    if chosen == "on":
        return "on"
    if _NO_SPOILER.search(message):
        return "message"
    return "off"

def handle_message(message: str, history: list[dict], spoiler_level: str = "off") -> str:
    """
    Main entry point. UI calls only this.

    message: latest user text
    history: previous turns, list of {"role": "user" | "assistant", "content": str}
    spoiler_level: "off" | "on" (sidebar setting)
    returns: assistant reply as plain string
    """
    message = (message or "").strip()
    if not message:
        return "Please type a question."

    history = history or []

    try:
        titles = _get_titles()

        # watchlist commands are answered locally, no AI call
        try:
            reply = handle_watchlist_command(message, titles, history)
        except Exception as e:
            print(f"[controller] watchlist command error: {e!r}")
            traceback.print_exc()
            reply = None
        if reply:
            return reply

        level = _spoiler_level(message, spoiler_level)
        print(f"[ctl] chosen={spoiler_level!r} level={level!r} asks={bool(_ASKS_SPOILER.search(message))}")
        if level in _SPOILER_BLOCK and _ASKS_SPOILER.search(message):
            return _SPOILER_BLOCK[level]

        hint = detect_domain(message, [])  # message only, no history
        named = find_named_title(message, titles, hint)
        domain = named["domain"] if named else detect_domain(message, history)

        # spoiler mode on: "tell me about X" = premise only, no AI call
        if level == "on" and named and _ABOUT_ASK.match(message) and str(named.get("premise", "")).strip():
            return f"**{named['title']}**: {named['premise'].strip()}"

        if not named and _ABOUT_ASK.match(message) and not _REC_WORDS.search(message):
            records = []  # asked about one title not in dataset: no unrelated records
        else:
            records = search_titles(message, domain, titles, exclude=watchlist.skip_keys(), named=named)
        return generate_response(
            message, domain, records, history, level,
            watchlist_note=watchlist.prompt_context(),
        )
    except Exception as e:
        print(f"[controller] error: {e}")
        return "Sorry, something went wrong. Please try again."