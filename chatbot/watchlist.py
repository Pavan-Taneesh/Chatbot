"""Personal watchlist: 5 lists (movie, series, anime, manga, book), 4 statuses.

Saved to data/watchlist.json (local, keep out of git). Every function reads
the file fresh, so the chat commands and the sidebar always see the same data.
Never raises: a broken or missing file means an empty watchlist.
"""
import json
import time
from pathlib import Path

WATCHLIST_PATH = Path(__file__).resolve().parent.parent / "data" / "watchlist.json"

LISTS = ["movie", "series", "anime", "manga", "book"]
LIST_LABELS = {
    "movie": "Movies", "series": "Series", "anime": "Anime",
    "manga": "Manga", "book": "Books",
}
STATUSES = ["Want", "Currently", "Completed", "Dropped"]
STATUS_LABELS = {
    "Want": "Want to watch/read", "Currently": "Currently watching/reading",
    "Completed": "Completed", "Dropped": "Dropped",
}
# Never recommend these again.
SKIP_STATUSES = {"Completed", "Dropped"}

LIST_DOMAIN = {
    "movie": "movies_series", "series": "movies_series",
    "anime": "anime_manga", "manga": "anime_manga", "book": "literature",
}

_DOMAIN_DEFAULT = {"movies_series": "movie", "anime_manga": "anime", "literature": "book"}
_FORMAT_ALIAS = {"webnovel": "book", "light novel": "book", "novel": "book", "tv": "series"}


def list_of(rec: dict) -> str:
    """Which of the 5 lists a dataset record belongs to. Blank format uses domain."""
    fmt = str(rec.get("format", "")).strip().lower()
    fmt = _FORMAT_ALIAS.get(fmt, fmt)
    if fmt in LISTS:
        return fmt
    return _DOMAIN_DEFAULT.get(rec.get("domain", ""), "movie")

def custom_record(title: str, list_name: str) -> dict:
    """A title that is not in the dataset. Same shape as a dataset record."""
    return {"title": title, "domain": LIST_DOMAIN[list_name], "format": list_name, "custom": True}


def _key(title: str, domain: str) -> str:
    return f"{title}|{domain}"


def entry_key(entry: dict) -> str:
    return _key(entry["title"], entry["domain"])


def _load() -> dict:
    try:
        data = json.loads(WATCHLIST_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(data: dict) -> bool:
    try:
        WATCHLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = WATCHLIST_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(WATCHLIST_PATH)
        return True
    except Exception as exc:
        print(f"[watchlist] could not save: {exc}")
        return False


def get_status(rec: dict) -> str | None:
    item = _load().get(_key(rec["title"], rec["domain"]))
    return item["status"] if item else None


def set_status(rec: dict, status: str) -> bool:
    """Add the title or change its status."""
    if status not in STATUSES:
        raise ValueError(f"bad status: {status}")
    data = _load()
    key = _key(rec["title"], rec["domain"])
    old = data.get(key, {})
    data[key] = {
        "title": rec["title"],
        "domain": rec["domain"],
        "list": list_of(rec),
        "custom": bool(rec.get("custom")),
        "status": status,
        "updated": time.time(),
        "rating": old.get("rating"),
    }
    return _save(data)


def set_rating_by_key(key: str, rating) -> bool:
    if rating is not None and rating not in (1, 2, 3, 4, 5):
        return False
    data = _load()
    if key not in data:
        return False
    data[key]["rating"] = rating
    return _save(data)


def remove(rec: dict) -> bool:
    return remove_by_key(_key(rec["title"], rec["domain"]))


def remove_by_key(key: str) -> bool:
    data = _load()
    if key not in data:
        return False
    del data[key]
    return _save(data)


def entries(list_name: str | None = None, status: str | None = None) -> list[dict]:
    """Newest first. Optional filter by list and/or status."""
    items = [
        v for v in _load().values()
        if isinstance(v, dict) and v.get("title") and v.get("status") in STATUSES
        and (list_name is None or v.get("list") == list_name)
        and (status is None or v.get("status") == status)
    ]
    return sorted(items, key=lambda v: v.get("updated", 0), reverse=True)


def skip_keys() -> set[tuple[str, str]]:
    """(title, domain) pairs the user finished or dropped. Recommendations skip them."""
    return {(e["title"], e["domain"]) for e in entries() if e["status"] in SKIP_STATUSES}


def prompt_context(max_per_status: int = 30) -> str:
    """Short block for the AI prompt. Empty string if the watchlist is empty."""
    lines = []
    for status in STATUSES:
        names = [e["title"] for e in entries(status=status)][:max_per_status]
        if names:
            lines.append(f"- {status}: {', '.join(names)}")
    if not lines:
        return ""
    return "USER WATCHLIST (the user's own list):\n" + "\n".join(lines)

def set_status_by_key(key: str, status: str) -> bool:
    """Change status of a saved entry in place. Rating stays."""
    if status not in STATUSES:
        return False
    data = _load()
    if key not in data:
        return False
    data[key]["status"] = status
    data[key]["updated"] = time.time()
    return _save(data)

def set_rating(rec: dict, rating) -> bool:
    return set_rating_by_key(_key(rec["title"], rec["domain"]), rating)