"""Chat commands for the watchlist. Handled locally, no AI call.

handle_watchlist_command(message, titles) returns a reply string, or None when
the message is not a watchlist command (the normal bot then answers).

Titles in the dataset are matched by name. Titles that are NOT in the dataset
can still be tracked as custom titles; the user must say what kind they are
("as a book", "as a series", ...).
"""
import re
import string

from chatbot import watchlist as wl
from chatbot import facts
from rapidfuzz import fuzz
from chatbot.dataset import find_named_title
from chatbot.domain_detector import detect_domain

_RECO = re.compile(
    r"recommend|suggest|similar|something (?:like|else)|what (?:should|next)|\bnext\b|\bany good\b",
    re.IGNORECASE,
)
_HAS_LIST = re.compile(r"watch ?list|\blist\b", re.IGNORECASE)

_REMOVE = re.compile(r"\b(?:remove|delete|take|clear)\b", re.IGNORECASE)
_MARK = re.compile(r"\b(?:mark|move|set|change|update|switch)\b", re.IGNORECASE)
_INFO = re.compile(r"^\s*(?:tell|explain|what|who|how|why|when|where|describe|give|is|are|does|do|can)\b", re.IGNORECASE)
_ADD = re.compile(r"\b(?:add|put|save|include)\b", re.IGNORECASE)
_SHOW = re.compile(
    r"\b(?:show|view|see|display|open|check|what'?s|whats|what is|what are)\b.*(?:watch ?list|\blist\b)"
    r"|^\s*(?:my\s+)?watch ?list\s*[?.!]?\s*$"
    r"|what (?:am i|do i) (?:currently )?(?:watching|reading)",
    re.IGNORECASE,
)

_DROPPED = re.compile(
    r"\b(?:drop|dropped|dropping|quit|abandoned|gave up(?: on)?|not interested in|no longer (?:watching|reading|watch|read)"
    r"|stopped (?:watching|reading)|(?:i'?m|i am) not (?:watching|reading)"
    r"|(?:don'?t|do not) want to (?:watch|read)|not into)\b",
    re.IGNORECASE,
)
_COMPLETED = re.compile(
    r"\bi(?:'ve| have)?\s+(?:just\s+|already\s+)?(?:finished|completed|watched|read|seen)\b"
    r"|\bdone with\b|\bfinished\b",
    re.IGNORECASE,
)
_CURRENT = re.compile(
    r"\bi(?:'m| am)\s+(?:currently\s+|now\s+)?(?:watching|reading|binging|binge[- ]watching)\b"
    r"|\bcurrently (?:watching|reading)\b|\b(?:i\s+)?(?:just\s+)?(?:started|began)(?:\s+(?:watching|reading))?\b"
    r"|\b(?:halfway|midway|partway) (?:through|in)\b|\bin the middle of\b",
    re.IGNORECASE,
)
_WANT = re.compile(
    r"\bi\s+(?:want|wanna|plan|would like|'d like)\s+to\s+(?:watch|read|see)\b", re.IGNORECASE
)

_PREP = re.compile(r"\b(?:to|on|in|into|as)\b", re.IGNORECASE)

# ---------- type words (for titles that are not in the dataset) ----------
_TYPE_MAP = {
    "movie": "movie", "film": "movie", "series": "series", "tv series": "series",
    "tv show": "series", "show": "series", "anime": "anime", "manga": "manga",
    "book": "book", "novel": "book", "webnovel": "book", "web novel": "book",
    "web series": "series", "manhwa": "manga", "light novel": "book",
}
_TYPE_ALT = (
    "movie|film|tv series|tv show|web series|series|show|anime|manhwa|manga"
    "|webnovel|web novel|light novel|novel|book"
)
_AS_TYPE = re.compile(rf"\s*\bas\s+(?:a|an|the)?\s*({_TYPE_ALT})\b", re.IGNORECASE)
_LEAD_TYPE = re.compile(rf"^(?:the|a|an) ({_TYPE_ALT}) (.+)$")          # lowercase only
_TRAIL_TYPE = re.compile(r"^(.+?) (movie|film|series|anime|manga|novel|book)$")  # lowercase only
_DOMAIN_LIST = {"literature": "book", "anime_manga": "anime", "movies_series": "movie"}

_STOP_START = {
    "a", "an", "some", "many", "much", "all", "more", "too", "so", "this", "that", "these", "those",
    "my", "your", "his", "her", "their", "our", "it", "them", "one", "something", "everything",
    "anything", "lots", "lot", "few", "any", "nothing", "again", "yesterday", "today", "tonight",
}

# (kind, regex). kind: add / mark / verb / suffix. Title is the group "t".
_PATTERNS = [
    ("add", r"^(?:please\s+)?(?:add|put|save|include)\s+(?P<t>.+?)\s+(?:to|on|in|into)\s+(?:my\s+)?(?:[\w-]+\s+){0,2}(?:watch ?list|list)\b.*$"),
    ("add", r"^(?:please\s+)?(?:add|save)\s+(?P<t>.+)$"),
    ("mark", r"^(?:mark|move|set|change|update|switch)\s+(?P<t>.+?)(?:\s+status)?\s+(?:as|to)\s+.+$"),
    ("mark", r"^mark\s+(?P<t>.+?)\s+(?:completed|complete|finished|dropped|watching|reading|done)$"),
    ("remove", r"^(?:remove|delete|take|clear)\s+(?P<t>.+?)\s+(?:from|off|out of)\s+.+$"),
    ("verb", r"^(?:i(?:'ve| have)?\s+)?(?:just\s+|already\s+)?(?:finished|completed|watched|read|seen)(?:\s+(?:watching|reading))?\s+(?P<t>.+)$"),
    ("verb", r"^(?:i\s+)?(?:dropped|dropping|quit|abandoned|gave up(?: on)?|stopped (?:watching|reading))\s+(?P<t>.+)$"),
    ("verb", r"^i(?:'m| am)\s+(?:currently\s+|now\s+)?(?:not\s+)?(?:watching|reading|binging)\s+(?P<t>.+?)(?:\s+anymore)?$"),
    ("verb", r"^(?:i\s+)?(?:just\s+)?(?:started|began)(?:\s+(?:watching|reading))?\s+(?P<t>.+)$"),
    ("verb", r"^(?:currently\s+)?(?:watching|reading)\s+(?P<t>.+)$"),
    ("verb", r"^i\s+(?:want|wanna|plan|would like|'d like)\s+to\s+(?:watch|read|see)\s+(?P<t>.+)$"),
    ("verb", r"^i\s+(?:don'?t|do not)\s+want\s+to\s+(?:watch|read)\s+(?P<t>.+)$"),
    ("verb", r"^i(?:'m| am)\s+(?:halfway|midway|partway)\s+through\s+(?P<t>.+)$"),
    ("verb", r"^i(?:'m| am)\s+in the middle of\s+(?P<t>.+)$"),
    ("verb", r"^i\s+no longer\s+(?:watch|read)\s+(?P<t>.+)$"),
    ("verb", r"^not interested in\s+(?P<t>.+)$"),
    ("suffix", r"^(?P<t>.+?)\s+(?:is\s+|was\s+)?(?:completed|finished|dropped|done|watching|reading|in progress)$"),
]
_PATTERNS = [(k, re.compile(r, re.IGNORECASE)) for k, r in _PATTERNS]

_BARE_TYPE = re.compile(
    rf"^\s*(?:it'?s\s+|its\s+|it is\s+|that'?s\s+|as\s+)?(?:a\s+|an\s+|the\s+)?({_TYPE_ALT})\s*[.!]?\s*$",
    re.IGNORECASE,
)


_YES = re.compile(r"^\s*(?:yes|yeah|yep|yup|y|ok|okay|sure|correct|right)\s*[.!]?\s*$", re.IGNORECASE)
_CONFIRM_Q = re.compile(r"Did you mean \*\*(.+?)\*\* \((\w+)\)\?")
_PRON = re.compile(r"\b(add|put|save|mark|set)\s+(?:it|this|that|this one|that one|the same one)\b", re.IGNORECASE)
_ABOUT = re.compile(r"\b(about|tell me|explain|what is|who is|summary|plot|review)\b", re.IGNORECASE)


def _same(a: str, b: str) -> bool:
    a, b = a.lower().strip(), b.lower().strip()
    return fuzz.ratio(a, b) >= 90 or a in b or b in a


def _answer_to_confirm(message: str, history: list[dict] | None) -> str | None:
    """Bot asked 'Did you mean X (type)?' and user said yes. Rebuild the add command."""
    if not history or not _YES.match(message):
        return None
    last = history[-1]
    if last.get("role") != "assistant":
        return None
    m = _CONFIRM_Q.search(last.get("content", ""))
    if not m:
        return None
    return f"add {m.group(1)} to my watchlist as a {m.group(2).lower()}"


def _last_named(history: list[dict] | None, titles: list[dict]) -> tuple[str, str | None] | None:
    """Newest title the user asked about in this chat: (title, list type or None)."""
    seen = 0
    for m in reversed(history or []):
        if m.get("role") != "user":
            continue
        seen += 1
        if seen > 6:
            break
        text = m.get("content", "")
        rec = find_named_title(text, titles, detect_domain(text, []))
        if rec:
            return rec["title"], wl.list_of(rec)
        if _ABOUT.search(text):
            try:
                info = facts.lookup(text, detect_domain(text, []))
            except Exception:
                info = None
            name = (info or {}).get("title")
            if name:
                return name, None
    return None


def _fill_pronoun(message: str, titles: list[dict], history: list[dict] | None) -> str:
    """'add it to my watchlist' -> 'add Oopiri to my watchlist'. Unchanged if no pronoun or no last title."""
    if not _PRON.search(message):
        return message
    last = _last_named(history, titles)
    if not last:
        return message
    title, kind = last
    out = _PRON.sub(lambda m: f"{m.group(1)} {title}", message, count=1)
    if kind and _strip_type(out)[0] is None:
        out += f" as a {kind}"
    return out


def _answer_to_type_question(message: str, history: list[dict] | None) -> str | None:
    """Bot asked 'what is it?' and user answered 'book' / 'as a book'. Rebuild the full command."""
    if not history or len(history) < 2:
        return None
    last, before = history[-1], history[-2]
    if last.get("role") != "assistant" or before.get("role") != "user":
        return None
    if "in my dataset, so I need to know what it is" not in last.get("content", ""):
        return None
    m = _BARE_TYPE.match(message.replace("\u2019", "'"))
    if not m:
        return None
    orig = before.get("content", "").strip().rstrip(".!?,;")
    return f"{orig} as a {m.group(1).lower()}"


def _tail(message: str) -> str:
    """Text after the last 'to/on/in/into/as': 'add X to my completed list' -> 'my completed list'."""
    parts = _PREP.split(message)
    return parts[-1] if len(parts) > 1 else ""


def _status_in(text: str) -> str | None:
    t = text.lower()
    if _DROPPED.search(t):
        return "Dropped"
    if re.search(r"complet|finish|\bdone\b|watched|\bread\b|\bseen\b", t):
        return "Completed"
    if re.search(r"drop|quit|abandon", t):
        return "Dropped"
    if re.search(r"current|watching|reading|in progress|started|began|binging|halfway|midway|middle of", t):
        return "Currently"
    if re.search(r"\bwant\b|plan|to watch|to read|later|\bwatch ?list\b", t):
        return "Want"
    return None


# ---------- finding the title ----------
_STRIP_TYPE = [
    re.compile(rf"\s*\b(?:as|to|into)\s+(?:a|an|the)?\s*({_TYPE_ALT})\b", re.IGNORECASE),
    re.compile(
        rf"[\s,;]*\b(?:it'?s|its|it is|this is|that'?s|that is)\s+(?:a|an|the)?\s*({_TYPE_ALT})\b",
        re.IGNORECASE,
    ),
    re.compile(rf"\s*[\(\[]\s*({_TYPE_ALT})\s*[\)\]]", re.IGNORECASE),
]
_LIST_TYPE = re.compile(rf"\b({_TYPE_ALT})s?\s+(?:watch ?list|list)\b", re.IGNORECASE)


def _norm_type(word: str) -> str:
    w = word.lower().strip()
    return _TYPE_MAP.get(w) or _TYPE_MAP[w.rstrip("s")]


def _strip_type(msg: str) -> tuple[str | None, str]:
    """'add Dune to my watchlist as a book' -> ('book', 'add Dune to my watchlist').
    Also: "it's a series", "(manga)", "my anime watchlist"."""
    for rx in _STRIP_TYPE:
        m = rx.search(msg)
        if m:
            return _norm_type(m.group(1)), (msg[:m.start()] + msg[m.end():]).strip()
    m = _LIST_TYPE.search(msg)
    if m:
        return _norm_type(m.group(1)), msg
    return None, msg

def _find(message: str, titles: list[dict], type_hint: str | None = None) -> dict | None:
    hint = wl.LIST_DOMAIN[type_hint] if type_hint else detect_domain(message, [])
    rec = find_named_title(message, titles, hint)
    if rec and type_hint and wl.list_of(rec) != type_hint:
        return None  # user said a different type: trust user, save as custom title
    return rec


def _find_in_watchlist(message: str) -> dict | None:
    """A custom title the user already saved, named in the message."""
    best = None
    for e in wl.entries():
        pattern = rf"(?<![A-Za-z0-9]){re.escape(e['title'])}(?![A-Za-z0-9])"
        if re.search(pattern, message, re.IGNORECASE):
            if best is None or len(e["title"]) > len(best["title"]):
                best = e
    if not best:
        return None
    return {"title": best["title"], "domain": best["domain"], "format": best["list"],
            "custom": bool(best.get("custom"))}


def _resolve(message: str, titles: list[dict], type_hint: str | None) -> dict | None:
    return _find(message, titles, type_hint) or _find_in_watchlist(message)


def _extract(clean: str) -> tuple[str, str] | None:
    text = clean.strip().rstrip(".!?,;")
    for kind, pattern in _PATTERNS:
        m = pattern.match(text)
        if m:
            return m.group("t"), kind
    return None


_QUAL = re.compile(
    r"^(?:the\s+)?(?:(?:telugu|hindi|tamil|malayalam|kannada|english|korean|japanese)\s+)?"
    r"(?=(?:film|movie|series|show|anime|manga|book|novel)\s)",
    re.IGNORECASE,
)


def _clean_title(raw: str) -> tuple[str, str | None, bool] | None:
    """Returns (title, type found inside title, looks like a title) or None."""
    t = raw.strip()
    quoted = bool(re.match(r"^[\"'“‘].+[\"'”’]$", t))
    t = t.strip("\"'“”‘’ ").rstrip(".!,;:")
    t = re.sub(r"\s+please$", "", t, flags=re.IGNORECASE)
    t = _QUAL.sub("", t)
    type_in = None
    m = _LEAD_TYPE.match(t)
    if m:
        type_in, t = _TYPE_MAP[m.group(1)], m.group(2)
    else:
        m = _TRAIL_TYPE.match(t)
        if m:
            t, type_in = m.group(1), _TYPE_MAP[m.group(2)]
    words = t.split()
    if not words or len(words) > 8 or words[0].lower() in _STOP_START:
        return None
    looks = quoted or words[0][0].isupper()
    if t == t.lower():
        t = string.capwords(t)
    return t, type_in, looks


def _custom(clean: str, msg: str, type_hint: str | None, status: str) -> str | None:
    """Handle a title that is not in the dataset. Returns a reply, or None to stay quiet."""
    found = _extract(clean)
    if not found:
        return None
    raw, kind = found
    if kind == "remove":
        return None
    parsed = _clean_title(raw)
    if not parsed:
        return None
    title, type_in, looks = parsed

    # statements like "I finished Dune" need a capitalised title or an explicit type,
    # so ordinary chat ("I finished my homework") is left alone
    if kind == "verb" and not (looks or type_hint or type_in):
        return None

    # only guess where the domain has ONE list (reading -> book). movie/series and
    # anime/manga are ambiguous, so ask instead of guessing wrong
    list_name = type_hint or type_in
    if not list_name and kind in ("add", "mark", "verb") and detect_domain(msg, []) == "literature":
        list_name = "book"
    if not list_name:
        if kind in ("add", "mark", "verb"):
            example = msg.strip().rstrip(".!")
            return (
                f"I do not have **{title}** in my dataset, so I need to know what it is. "
                f"Add the type to your message, for example: *\"{example} as a series\"*. "
                "Types: movie, series, anime, manga, book."
            )
        return None
    info = None
    try:
        info = facts.lookup(f"tell me about {title}", wl.LIST_DOMAIN[list_name])
    except Exception as e:
        print(f"[watchlist] lookup failed: {e!r}")
    official = (info or {}).get("title")
    if official and not _same(title, official):
        return f"Did you mean **{official}** ({list_name})? Say yes to add it."
    return _set(wl.custom_record(official or title, list_name), status)

def _describe(rec: dict) -> str:
    extra = ", not in dataset" if rec.get("custom") else ""
    return f"**{rec['title']}** ({wl.list_of(rec)}{extra})"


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
        "I could not work out which title you mean. Try: "
        "*add Dune to my watchlist as a book*."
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

_PRONOUN = re.compile(r"\b(?:it|that|this)\b", re.IGNORECASE)


def _last_title(history: list[dict] | None, titles: list[dict]) -> str | None:
    """Most recent title in chat: named by user, or in a bot 'Added/Moved/Removed **X**' reply."""
    for m in reversed(history or []):
        text = m.get("content", "")
        if m.get("role") == "assistant":
            b = re.match(r"\s*(?:Added|Moved|Removed)\s+\*\*(.+?)\*\*", text)
            if not b:
                continue
            text = b.group(1)
        rec = _resolve(text, titles, None)
        if rec:
            return rec["title"]
    return None

# ---------- ratings ----------
_RATE_PHRASE = re.compile(
    r"[\s,]*(?:\b(?:with|and|giving|at)\s+)?(?:(?:add|give|set|put)\s+)?(?:an?\s+)?"
    r"(?:rating\s+(?:of\s+)?)?(?<![\w.])(\d+)\s*(?:/\s*5\s*)?(?:stars?|★)"
    r"(?:\s+rating)?(?:\s+(?:to|for)\s+(?:it|this|that))?",
    re.IGNORECASE,
)
_RATE_CMD = re.compile(
    r"^\s*(?:please\s+)?rate\s+(?P<t>.+?)\s+(?:(?:as|at|with)\s+)?(?P<n>\d+)"
    r"(?:\s*/\s*5)?\s*(?:stars?|★)?\s*[.!]?\s*$",
    re.IGNORECASE,
)
_RATE_VERB = re.compile(
    r"^\s*(?:please\s+)?(?:rate|add|give|set|put|mark|change|update"
    r"|i(?:'ve| have)?\s+(?:rated|gave|finished|completed|watched|read|seen))\b",
    re.IGNORECASE,
)
_NOT_RATING = re.compile(
    r"^\s*(?:tell|explain|what|who|how|why|when|where|describe|is|are|does|do|can)\b",
    re.IGNORECASE,
)
_STATUS_TAIL = re.compile(
    r"\s*\b(?:to|as|into)\s+(?:my\s+|the\s+)?"
    r"(completed|complete|finished|done|watched|read|dropped"
    r"|currently(?:\s+(?:watching|reading))?|watching|reading"
    r"|want(?:\s+to\s+(?:watch|read))?)(?:\s+list)?\s*$",
    re.IGNORECASE,
)
_LIST_SUFFIX = re.compile(
    r"\s+(?:in|on|to|into)\s+(?:my\s+|the\s+)?watch ?list\s*$", re.IGNORECASE
)
_TAIL_STATUS = {
    "complete": "Completed", "completed": "Completed", "finished": "Completed",
    "done": "Completed", "watched": "Completed", "read": "Completed",
    "dropped": "Dropped", "currently": "Currently", "watching": "Currently",
    "reading": "Currently", "want": "Want",
}


def _split_rating(msg: str) -> tuple[int | None, str]:
    """'add X to completed with 5 stars' -> (5, 'add X to completed')."""
    m = _RATE_CMD.match(msg)
    if m:
        return int(m.group("n")), m.group("t")
    m = _RATE_PHRASE.search(msg)
    if m:
        return int(m.group(1)), (msg[:m.start()] + msg[m.end():]).strip()
    return None, msg


def _rating_command(msg: str, titles: list[dict]) -> str | None:
    """Rating commands never fall through to the status code. Returns reply or None."""
    if "?" in msg or _RECO.search(msg) or _NOT_RATING.match(msg):
        return None
    n, rest = _split_rating(msg)
    if n is None:
        return None
    type_hint, clean = _strip_type(rest)
    rec = _resolve(rest, titles, type_hint)
    if not rec and not _RATE_VERB.match(msg):  # e.g. "show me 5 star movies"
        return None
    if not 1 <= n <= 5:
        return "Ratings are 1 to 5. Nothing changed."
    full_clean = clean
    clean = _LIST_SUFFIX.sub("", clean).strip()
    tail = _STATUS_TAIL.search(clean)
    status = None
    if tail:
        status = _TAIL_STATUS[tail.group(1).lower().split()[0]]
        clean = clean[:tail.start()].strip()
    elif _COMPLETED.search(clean):
        status = "Completed"

    if rec is None:
        if status is None:
            return (
                "I could not find that title on your watchlist. Add it first, for example: "
                "*add Dune to completed with 5 stars as a book*."
            )
        if status != "Completed":
            return "Ratings are for Completed titles only. Nothing changed."
        src = clean if _extract(clean) else full_clean
        reply = _custom(src, msg, type_hint, "Completed")
        rec = _resolve(rest, titles, type_hint)
        if not rec:  # _custom asked for the type, or could not parse
            return reply or _not_found()
        if not wl.set_rating(rec, n):
            return "I could not save your watchlist. Check that the data folder is writable."
        return f"Added {_describe(rec)} as **Completed** and rated it **{n}/5**."

    cur = wl.get_status(rec)
    if (status or cur) != "Completed":
        if cur is None:
            return (
                f"{_describe(rec)} is not on your watchlist yet. "
                f"Try: *add {rec['title']} to completed with {n} stars*."
            )
        return (
            f"Ratings are for Completed titles only. {_describe(rec)} is "
            f"**{wl.STATUS_LABELS[cur]}**, so nothing changed. "
            f"Say *mark {rec['title']} as completed* first."
        )
    if cur != "Completed" and not wl.set_status(rec, "Completed"):
        return "I could not save your watchlist. Check that the data folder is writable."
    if not wl.set_rating(rec, n):
        return "I could not save your watchlist. Check that the data folder is writable."
    if cur != "Completed":
        return f"Moved {_describe(rec)} to **Completed** and rated it **{n}/5**."
    return f"Rated {_describe(rec)} **{n}/5**."


def handle_watchlist_command(message: str, titles: list[dict], history: list[dict] | None = None) -> str | None:
    msg = (message or "").strip().replace("\u2019", "'")  # curly apostrophe from phones
    if not msg:
        return None
    full = _answer_to_type_question(message, history)
    if full:
        return handle_watchlist_command(full, titles)
    full = _answer_to_confirm(message, history)      # new
    if full:                                         # new
        return handle_watchlist_command(full, titles)  # new
    msg = _fill_pronoun(msg, titles, history)
    if history and _PRONOUN.search(msg) and not _resolve(msg, titles, None):
        last = _last_title(history, titles)
        if last:
            msg = _PRONOUN.sub(last, msg, count=1)
    reply = _rating_command(msg, titles)
    if reply is not None:
        return reply
    type_hint, clean = _strip_type(msg)

    # Explicit commands that mention a list.
    if _HAS_LIST.search(msg):
        if _REMOVE.search(msg):
            rec = _resolve(msg, titles, type_hint)
            if not rec:
                return "I could not find that title on your watchlist."
            if wl.remove(rec):
                return f"Removed {_describe(rec)} from your watchlist."
            return f"{_describe(rec)} is not on your watchlist."
        if _ADD.search(msg):
            status = _status_in(_tail(clean)) or "Want"
            rec = _resolve(msg, titles, type_hint)
            if rec:
                return _set(rec, status)
            return _custom(clean, msg, type_hint, status) or _not_found()
    # "add Dune" / "add Dune as a book": no list word. Needs a dataset title or an explicit type,
    # so ordinary chat ("add some salt") is left alone.
    if (not _HAS_LIST.search(msg) and re.match(r"^(?:please\s+)?(?:add|save)\s+\S", clean, re.IGNORECASE)
            and "?" not in msg and not _RECO.search(msg)):
        rec = _resolve(msg, titles, type_hint)
        if rec:
            return _set(rec, "Want")
        if type_hint:
            reply = _custom(clean, msg, type_hint, "Want")
            if reply:
                return reply
    if _MARK.search(msg) and "?" not in msg and not _RECO.search(msg):
        status = _status_in(_tail(clean)) or _status_in(clean)
        if status:
            rec = _resolve(msg, titles, type_hint)
            if rec:
                return _set(rec, status)
            reply = _custom(clean, msg, type_hint, status)
            if reply:
                return reply

    if _SHOW.search(msg) and not _RECO.search(msg):
        return _show(msg)

    # Plain statements ("I finished Dune"). Skip questions and recommendation requests.
    if "?" in msg or _RECO.search(msg) or _INFO.search(msg):
        return None
    for pattern, status in (
        (_DROPPED, "Dropped"), (_COMPLETED, "Completed"),
        (_CURRENT, "Currently"), (_WANT, "Want"),
    ):
        if pattern.search(clean):
            rec = _resolve(msg, titles, type_hint)
            if rec:
                return _set(rec, status)
            return _custom(clean, msg, type_hint, status)

    # Short message with a title and a status word: "Death Note completed", "watched Dune"
    if len(msg.split()) <= 10:
        status = _status_in(clean)
        if status:
            rec = _resolve(msg, titles, type_hint)
            if rec:
                return _set(rec, status)
            return _custom(clean, msg, type_hint, status)
    return None