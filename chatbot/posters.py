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

def _tmdb(title: str, kind: str, year: str = "") -> str:
    """TMDB poster URL, or "" on miss. Raises on network failure."""
    key = os.getenv("TMDB_API_KEY", "")
    if not key:
        raise RuntimeError("no TMDB key")
    path, ykey, tkey = (
        ("movie", "primary_release_year", "title") if kind == "movie"
        else ("tv", "first_air_date_year", "name")
    )
    url = f"https://api.themoviedb.org/3/search/{path}?api_key={key}&query={urllib.parse.quote(title)}"
    if year:
        url += f"&{ykey}={year}"
    res = [r for r in (_get_json(url).get("results") or []) if r.get("poster_path")]
    if not res:
        return ""
    want = title.strip().lower()
    exact = [r for r in res if (r.get(tkey) or "").lower() == want]
    best = max(exact or res, key=lambda r: r.get("popularity", 0))
    return "https://image.tmdb.org/t/p/w500" + best["poster_path"]


def _fetch(title: str, list_name: str, year: str = "") -> str:
    """Return image URL, or "" when the source has none. Raises on network failure."""
    q = urllib.parse.quote(title)
    if list_name in ("movie", "series"):
        if os.getenv("TMDB_API_KEY"):
            return _tmdb(title, list_name, year)
        key = os.getenv("OMDB_API_KEY", "")        
        if not key:
            raise RuntimeError("no OMDB key")
        kind = "movie" if list_name == "movie" else "series"
        d = _get_json(f"https://www.omdbapi.com/?t={q}&type={kind}{'&y=' + year if year else ''}&apikey={key}")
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
        from chatbot.dataset import load_titles
        author = next((r.get("creator") for r in load_titles()
                       if r["title"].lower() == title.lower() and r.get("format") == "book"), "") or ""
        url = ("https://openlibrary.org/search.json?title=" + q
               + ("&author=" + urllib.parse.quote(author) if author else "")
               + "&limit=10&fields=title,cover_i")
        for doc in _get_json(url).get("docs") or []:
            if doc.get("cover_i") and fuzz.ratio((doc.get("title") or "").lower(), title.lower()) >= 95:
                return f"https://covers.openlibrary.org/b/id/{doc['cover_i']}-M.jpg"
        return ""

def get_poster(title: str, list_name: str, year: str = "") -> str:
    """Image URL or "". Misses are cached too. Network errors are not."""
    key = f"{list_name}|{title.lower()}" + (f"|{year}" if year else "")
    cache = _load()
    if key in cache:
        return cache[key]
    try:
        url = _fetch(title, list_name, year)
    except Exception:
        return ""
    if url:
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

_LANGS = {
    "tamil": "ta", "hindi": "hi", "telugu": "te", "malayalam": "ml", "kannada": "kn",
    "korean": "ko", "japanese": "ja", "french": "fr", "spanish": "es",
}
_LANG_NAMES = {v: k.title() for k, v in _LANGS.items()}
_LANG_NAMES["en"] = "English"
_ABOUT_PREFIX = re.compile(
    r"^\s*(?:tell me about|what is|what's|who is|who's|describe|explain|summari[sz]e)\s+", re.I
)


def parse_title_query(message: str) -> tuple[str, str, str]:
    """'tell me about the tamil movie Leo 2023' -> ('Leo', 'ta', '2023')."""
    text = _ABOUT_PREFIX.sub("", message or "").strip(" ?.!")
    m = re.search(r"\b((?:19|20)\d{2})\b", text)
    year = m.group(1) if m else ""
    text = re.sub(r"\breleased(?:\s+in)?\b", " ", text, flags=re.I)
    text = re.sub(r"\b(?:19|20)\d{2}\b", " ", text)
    words, lang = [], ""
    for w in re.sub(r"[^\w\s':&-]", " ", text).split():
        lw = w.lower()
        if lw in _LANGS:
            lang = lang or _LANGS[lw]
        elif lw not in ("movie", "film", "series", "show", "tv"):
            words.append(w)
    title = " ".join(words)
    stripped = re.sub(r"^(?:the|a|an)\s+", "", title, flags=re.I)
    return (stripped or title), lang, year


def _tmdb_lookup(name: str, lang: str, year: str, key: str):
    base = "https://api.themoviedb.org/3"
    q = urllib.parse.quote(name)
    found = _get_json(f"{base}/search/multi?api_key={key}&query={q}").get("results") or []
    res = [r for r in found if r.get("media_type") in ("movie", "tv")]

    def title_of(r):
        return r.get("title") or r.get("name") or ""

    def year_of(r):
        return (r.get("release_date") or r.get("first_air_date") or "")[:4]

    res = [r for r in res if fuzz.ratio(title_of(r).lower(), name.lower()) >= 85]
    if lang:
        res = [r for r in res if r.get("original_language") == lang]
    if year:
        res = [r for r in res if year_of(r) == year] or res
    if not res:
        return None
    best = max(res, key=lambda r: r.get("popularity", 0))
    kind = best["media_type"]
    d = _get_json(f"{base}/{kind}/{best['id']}?api_key={key}&append_to_response=credits")
    credits = d.get("credits") or {}
    if kind == "movie":
        creator = ", ".join(c["name"] for c in (credits.get("crew") or []) if c.get("job") == "Director")
    else:
        creator = ", ".join(c["name"] for c in (d.get("created_by") or [])[:2])
    code = best.get("original_language", "")
    return {
        "title": title_of(best),
        "kind": "movie" if kind == "movie" else "series",
        "year": year_of(best),
        "language": _LANG_NAMES.get(code, code),
        "genres": ", ".join(g["name"] for g in d.get("genres") or []),
        "creator": creator,
        "cast": ", ".join(c["name"] for c in (credits.get("cast") or [])[:3]),
        "cast_roles": [f"{c['name']} as {c['character']}" for c in (credits.get("cast") or [])[:20]
                       if c.get("name") and c.get("character")],
        "overview": best.get("overview") or d.get("overview") or "",
        "poster": ("https://image.tmdb.org/t/p/w500" + best["poster_path"]) if best.get("poster_path") else "",
    }


def tmdb_info(name: str, lang: str = "", year: str = ""):
    """Movie or series facts from TMDB, or None. Cached on disk. Never raises."""
    key = os.getenv("TMDB_API_KEY", "")
    if not key or not (name or "").strip():
        return None
    ck = f"tmdbinfo2|{name.lower()}|{lang}|{year}"
    cache = _load()
    if cache.get(ck):
        return cache[ck]
    try:
        info = _tmdb_lookup(name, lang, year, key)
    except Exception:
        return None
    if info:
        cache[ck] = info
        _save(cache)
    return info or None