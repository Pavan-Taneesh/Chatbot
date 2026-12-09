import traceback

import re

from chatbot import facts, watchlist
from chatbot import posters
from chatbot.watchlist_commands import handle_watchlist_command
from chatbot.dataset import find_named_title, load_titles, search_titles
from chatbot.domain_detector import detect_domain
from chatbot.response_generator import generate_response
from rapidfuzz import fuzz

_TITLES = None

_ABOUT_ASK = re.compile(
    r"^\s*(?:tell me about|what is|what's|who is|who's|describe|explain)\s+\S", re.I
)
_REC_WORDS = re.compile(
    r"\b(?:like|similar|recommend|suggest|something|anything|best|good|any|"
    r"difference|vs|versus|than)\b", re.I
)
_CHAR_BY_ACTOR = re.compile(
    r"(?:character|role)\s+(?:portrayed|played)\s+by\s+(?P<who>.+?)\s+in\s+(?P<title>.+?)\s*\??$", re.I)
_CHAR_WHO = re.compile(
    r"who\s+(?:is|was|plays|played)\s+(?P<who>.+?)\s+in\s+(?P<title>.+?)\s*\??$", re.I)

def _get_titles() -> list[dict]:
    global _TITLES
    if _TITLES is None:
        _TITLES = load_titles()
    return _TITLES


def _character_note(who: str, title: str, hint: str) -> str:
    info = facts.lookup("tell me about " + title, hint)
    if not info:
        return ("No verified match found for this film. Say you cannot verify "
                "the character. Never invent year, role or plot.")
    roles = info.get("cast_roles") or []  # ["Actor as Character", ...]
    best = max(roles, key=lambda r: fuzz.partial_ratio(who.lower(), r.lower()), default="")
    if best and fuzz.partial_ratio(who.lower(), best.lower()) >= 85:
        return (facts.as_prompt(info) + "\nVERIFIED ROLE: " + best +
                ". Answer only about this role. Do not invent plot beyond the overview.")
    return (facts.as_prompt(info) + "\nNo verified role found for '" + who +
            "'. Say the role is unverified. Never guess a character name.")


def handle_message(message: str, history: list[dict]) -> str:
    """
    Main entry point. UI calls only this.

    message: latest user text
    history: previous turns, list of {"role": "user" | "assistant", "content": str}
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

        hint = detect_domain(message, [])  # message only, no history
        named = find_named_title(message, titles, hint)
        domain = named["domain"] if named else detect_domain(message, history)
        facts_note = ""
        cm = _CHAR_BY_ACTOR.search(message) or _CHAR_WHO.search(message)
        if cm:
            records = []
            facts_note = _character_note(cm["who"], cm["title"], hint)
        elif not named and _ABOUT_ASK.match(message) and not _REC_WORDS.search(message):
            records = []  # asked about one title not in dataset: no unrelated records
            info = facts.lookup(message, hint)
            if info:
                facts_note = facts.as_prompt(info)
            else:
                facts_note = (
                    "No verified match found online for this title. If it may be a person "
                    "or character, answer only what you are sure of. Never invent year, "
                    "creator, cast or plot."
                )
        else:
            records = search_titles(message, domain, titles, exclude=watchlist.skip_keys(), named=named)
        note = "\n\n".join(x for x in (watchlist.prompt_context(), facts_note) if x)
        return generate_response(message, domain, records, history, watchlist_note=note)
    except Exception as e:
        print(f"[controller] error: {e}")
        return "Sorry, something went wrong. Please try again."