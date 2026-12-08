"""Poster lookup. Network only, cached on disk. Never raises."""
import json
import re
import os
import urllib.parse
import urllib.request
from pathlib import Path
from rapidfuzz import fuzz

CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "posters.json"
TIMEOUT = 6


def _load() -> dict:
    try:
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(cache: dict) -> None:
    try:
        CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def _get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "YOMI-chatbot"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


def _post_json(url: str, payload: dict):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "YOMI-chatbot"},
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


def spell_fix(text: str) -> str:
    """Typo fix via Wikipedia 'did you mean'. Returns text unchanged on no suggestion or network error."""
    try:
        q = urllib.parse.quote(text)
        d = _get_json(
            "https://en.wikipedia.org/w/api.php?action=query&list=search"
            f"&srsearch={q}&srlimit=1&srinfo=suggestion&format=json"
        )
        fixed = ((d.get("query") or {}).get("searchinfo") or {}).get("suggestion") or ""
        return fixed.strip() or text
    except Exception:
        return text


def _fetch(title: str, list_name: str) -> str:
    """Return image URL, or "" when the source has none. Raises on network failure."""
    q = urllib.parse.quote(title)
    if list_name in ("movie", "series"):
        key = os.getenv("OMDB_API_KEY", "")
        if not key:
            raise RuntimeError("no OMDB key")
        kind = "movie" if list_name == "movie" else "series"
        d = _get_json(f"https://www.omdbapi.com/?t={q}&type={kind}&apikey={key}")
        p = d.get("Poster", "")
        return p if p.startswith("http") else ""
    if list_name in ("anime", "manga"):
        d = _post_json(
            "https://graphql.anilist.co",
            {
                "query": "query($s:String,$t:MediaType){Media(search:$s,type:$t){coverImage{large}}}",
                "variables": {"s": title, "t": list_name.upper()},
            },
        )
        media = (d.get("data") or {}).get("Media") or {}
        return (media.get("coverImage") or {}).get("large") or ""
    if list_name == "book":
        d = _get_json(f"https://openlibrary.org/search.json?title={q}&limit=1")
        docs = d.get("docs") or []
        cover = docs[0].get("cover_i") if docs else None
        return f"https://covers.openlibrary.org/b/id/{cover}-M.jpg" if cover else ""
    return ""


def get_poster(title: str, list_name: str) -> str:
    """Image URL or "". Misses are cached too. Network errors are not."""
    key = f"{list_name}|{title.lower()}"
    cache = _load()
    if key in cache:
        return cache[key]
    try:
        url = _fetch(title, list_name)
    except Exception:
        return ""
    cache[key] = url
    _save(cache)
    return url
def get_character_image(name: str, title: str, list_name: str) -> str:
    """Character image from AniList. Fetch title's top characters, match name here. "" on miss."""
    if list_name not in ("anime", "manga"):
        return ""
    key = f"char|{list_name}|{title.lower()}|{name.lower()}"
    cache = _load()
    if key in cache:
        return cache[key]
    try:
        d = _post_json(
            "https://graphql.anilist.co",
            {
                "query": (
                    "query($t:String,$ty:MediaType){Media(search:$t,type:$ty){"
                    "characters(perPage:50,sort:[ROLE,RELEVANCE]){nodes{"
                    "name{full native alternative} image{large}}}}}"
                ),
                "variables": {"t": title, "ty": list_name.upper()},
            },
        )
    except Exception:
        return ""
    media = (d.get("data") or {}).get("Media") or {}
    nodes = (media.get("characters") or {}).get("nodes") or []
    want = name.strip().lower()
    url = ""
    for n in nodes:
        nm = n.get("name") or {}
        full = (nm.get("full") or "").lower()
        names = [full, (nm.get("native") or "").lower()]
        names += [a.lower() for a in (nm.get("alternative") or [])]
        if want == full or want in names or want in full.split():
            url = (n.get("image") or {}).get("large") or ""
            break
    cache[key] = url
    _save(cache)
    return url

def _omdb_actors(title: str, list_name: str) -> list:
    """Lead actor names (lowercase) from OMDB. [] on any problem."""
    key = os.getenv("OMDB_API_KEY", "")
    if not key or list_name not in ("movie", "series", ""):
        return []
    kind = f"&type={list_name}" if list_name else ""
    try:
        d = _get_json(f"https://www.omdbapi.com/?t={urllib.parse.quote(title)}{kind}&apikey={key}")
    except Exception:
        return []
    return [a.strip().lower() for a in (d.get("Actors") or "").split(",")
            if a.strip() and a.strip() != "N/A"]

def _fandom_image(name: str, title: str, actors=()) -> str:
    """Character image from the franchise's Fandom wiki. Exact page title only.
    Page named after a lead actor wins, else first exact match."""
    sub = re.sub(r"[^a-z0-9]", "", title.lower())
    if not sub:
        return ""
    q = urllib.parse.quote(name)
    d = _get_json(
        f"https://{sub}.fandom.com/api.php?action=query&generator=search&gsrlimit=5"
        f"&gsrsearch={q}&prop=pageimages&piprop=thumbnail&pithumbsize=400&format=json"
    )
    pages = ((d.get("query") or {}).get("pages") or {}).values()
    want = name.strip().lower()
    first = ""
    for p in sorted(pages, key=lambda p: p.get("index", 99)):
        t = p.get("title", "").lower()
        src = (p.get("thumbnail") or {}).get("source", "")
        if not src or not (t == want or t.startswith(want + " ")):
            continue
        if any(a in t for a in actors):
            return src  # page named after the right actor wins
        first = first or src
    return first


def get_character_image_any(name: str, title: str, list_name: str = "") -> str:
    """Anime/manga: AniList. Everything else, or AniList miss: Fandom wiki. "" on miss."""
    title = re.sub(r"\s+(?:tv\s+)?(?:series|show|movie|film|anime|manga|book|novel)\s*$", "", title.strip(), flags=re.I)
    title = re.sub(r"^the\s+", "", title, flags=re.I)
    if list_name in ("anime", "manga"):
        tries = [list_name]
    elif not list_name:
        tries = ["anime", "manga"]  # title not in dataset, guess
    else:
        tries = []
    for ln in tries:
        img = get_character_image(name, title, ln)
        if img:
            return img
    key = f"fchar2|{title.lower()}|{name.lower()}"
    cache = _load()
    if key in cache:
        return cache[key]
    try:
        url = _fandom_image(name, title, _omdb_actors(title, list_name))
    except Exception:
        return ""
    cache[key] = url
    _save(cache)
    return url

def fetch_image_bytes(url: str) -> bytes:
    """Download image server-side. Raises on failure."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read()

def anime_first(name: str, kind: str = "ANIME") -> str:
    """AniList cover only if its title closely matches name. "" otherwise."""
    key = f"amatch|{kind}|{name.lower()}"
    cache = _load()
    if key in cache:
        return cache[key]
    try:
        d = _post_json(
            "https://graphql.anilist.co",
            {
                "query": "query($s:String,$t:MediaType){Media(search:$s,type:$t){"
                         "title{romaji english} synonyms coverImage{large}}}",
                "variables": {"s": name, "t": kind},
            },
        )
    except Exception:
        return ""
    m = (d.get("data") or {}).get("Media") or {}
    t = m.get("title") or {}
    names = [t.get("romaji"), t.get("english")] + (m.get("synonyms") or [])
    best = max((fuzz.ratio(name.lower(), n.lower()) for n in names if n), default=0)
    url = (m.get("coverImage") or {}).get("large") or "" if best >= 85 else ""
    cache[key] = url
    _save(cache)
    return url