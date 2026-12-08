import re
from pathlib import Path

import unicodedata
from rapidfuzz import fuzz

import pandas as pd

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "titles.csv"
DATASET_PATH = DATA_PATH  # alias: app.py imports this name

STOPWORDS = {
    "a", "an", "the", "is", "are", "of", "to", "for", "and", "or", "me",
    "i", "you", "can", "what", "who", "about", "tell", "give", "suggest",
    "recommend", "good", "best", "some", "something", "like", "similar",
    "anime", "manga", "movie", "film", "series", "show", "book", "novel",
}

MOOD_HINTS = {
    "less violent": "light hearted wholesome comedy",
    "lighter": "light hearted wholesome comedy",
    "wholesome": "light hearted wholesome comedy",
    "funny": "comedy light hearted",
    "light": "light hearted",
    "animated": "animation",
    "cartoon": "animation",
}

def load_titles(path: Path = DATA_PATH) -> list[dict]:
    df = pd.read_csv(path, dtype=str).fillna("")
    return df.to_dict(orient="records")


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9']+", text.lower())
    return {w for w in words if w not in STOPWORDS and len(w) > 2}


def _contains_title(msg: str, title: str) -> bool:
    pattern = r"(?<![a-z0-9])" + re.escape(title.lower()) + r"(?![a-z0-9])"
    return re.search(pattern, msg) is not None


def _norm(text: str) -> str:
    # lowercase, strip accents and punctuation: "Spider-Man: No Way Home" -> "spider man no way home"
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _fuzzy_score(msg_words: list[str], title: str) -> int:
    t = _norm(title)
    n = len(t.split())
    best = 0
    for size in {max(1, n - 1), n, n + 1}:
        for i in range(len(msg_words) - size + 1):
            chunk = " ".join(msg_words[i:i + size])
            best = max(best, fuzz.ratio(chunk, t))
    return int(best)


def _is_seed_title(msg: str, title: str) -> bool:
    # "like Pink", "similar to Pink": title is a seed, not an answer
    pattern = (
        r"(?<![a-z0-9])(?:like|similar to|similar)\s+(?:the\s+)?"
        + re.escape(title.lower())
        + r"(?![a-z0-9])"
    )
    return re.search(pattern, msg) is not None


def search_titles(
    message: str,
    domain: str,
    titles: list[dict],
    limit: int = 5,
    exclude: set[tuple[str, str]] | None = None,
    named: dict | None = None,
) -> list[dict]:
    # exclude: (title, domain) pairs to skip (finished or dropped), unless user names them
    msg = (message or "").lower()
    query = _tokens(msg)
    for phrase, extra in MOOD_HINTS.items():
        if phrase in msg:
            query |= _tokens(extra)

    # seed titles: borrow their genre/themes, never recommend them back
    seeds = [r for r in titles if _is_seed_title(msg, r["title"])]
    for s in seeds:
        query |= _tokens(f"{s['genre']} {s['themes']}")
    seed_keys = {(s["title"], s["domain"]) for s in seeds}

    scored = []
    for rec in titles:
        if domain != "unknown" and rec["domain"] != domain:
            continue
        if (rec["title"], rec["domain"]) in seed_keys:
            continue
        if exclude and (rec["title"], rec["domain"]) in exclude and not _contains_title(msg, rec["title"]):
            continue

        score = 0
        if _contains_title(msg, rec["title"]):
            score += 10  # user named this title

        blob = " ".join(str(rec.get(k, "")) for k in ("title", "genre", "description", "themes", "premise", "creator"))
        score += len(query & _tokens(blob))

        scored.append((score, rec))

    scored.sort(key=lambda x: x[0], reverse=True)
    hits = [rec for score, rec in scored if score > 0][:limit]

    # nothing matched: return few same-domain records so AI has something to work with
    if not hits:
        hits = [rec for _, rec in scored][:limit]
    return hits


def find_named_title(message: str, titles: list[dict], preferred_domain: str = "unknown") -> dict | None:
    msg = (message or "").lower()

    # 1. exact match first (old behavior)
    hits = [rec for rec in titles if _contains_title(msg, rec["title"])]
    if hits:
        preferred = [r for r in hits if r["domain"] == preferred_domain]
        if preferred:
            hits = preferred
        return max(hits, key=lambda r: len(r["title"]))

    # 2. fuzzy match: typo tolerant
    words = _norm(msg).split()
    scored = []
    for rec in titles:
        t = _norm(rec["title"])
        if len(t) < 5:
            continue  # short titles ("It", "Up") must match exactly, or fuzzy gives false hits
        threshold = 88 if len(t) < 8 else 85
        s = _fuzzy_score(words, rec["title"])
        if s >= threshold:
            scored.append((s, rec["domain"] == preferred_domain, len(t), rec))
    if not scored:
        return None
    scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
    return scored[0][3]