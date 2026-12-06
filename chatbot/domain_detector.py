import re

ANIME_MANGA = "anime_manga"
MOVIES_SERIES = "movies_series"
LITERATURE = "literature"
UNKNOWN = "unknown"

KEYWORDS = {
    ANIME_MANGA: [
        "anime", "manga", "manhwa", "shonen", "seinen", "shojo", "isekai",
        "otaku", "mangaka", "episode", "naruto", "one piece", "attack on titan",
    ],
    MOVIES_SERIES: [
        "movie", "film", "series", "tv show", "show", "netflix", "season",
        "actor", "director", "cinema", "sitcom", "documentary",
    ],
    LITERATURE: [
        "book", "novel", "webnovel", "web novel", "author", "literature",
        "poem", "fiction", "chapter", "light novel", "read", "wrote", "written", "writer", "novelist", "paperback",
    ],
}


def _clean(text: str) -> str:
    # "science fiction" must not count as a literature hint
    return re.sub(r"science[- ]fiction|sci-?fi", " ", (text or "").lower())


def detect_domain(message: str, history: list[dict] | None = None) -> str:
    text = _clean(message)
    scores = {d: 0 for d in KEYWORDS}

    for domain, words in KEYWORDS.items():
        for w in words:
            if w in text:
                scores[domain] += 1

    top = max(scores.values())
    if top == 0:
        # no hint in message: reuse domain from last user turns
        return _from_history(history)

    winners = [d for d, s in scores.items() if s == top]
    if len(winners) > 1:
        return UNKNOWN  # ambiguous: let bot ask
    return winners[0]


def _from_history(history):
    for turn in reversed(history or []):
        if turn.get("role") == "user":
            text = _clean(turn.get("content", ""))
            for domain, words in KEYWORDS.items():
                if any(w in text for w in words):
                    return domain
    return UNKNOWN