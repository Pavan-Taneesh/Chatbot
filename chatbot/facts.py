"""Verified facts for titles not in the dataset. Network only, cached on disk. Never raises.

lookup(message, domain) -> dict or None
dict keys: title, kind, year, creator, genres, overview, poster, source
"""
import re
import urllib.parse

from rapidfuzz import fuzz

from chatbot import posters

_ORDER = {
    "movies_series": ["tmdb"],
    "anime_manga": ["anilist_anime", "anilist_manga"],
    "literature": ["book"],
}
_DEFAULT_ORDER = ["tmdb", "anilist_anime", "anilist_manga", "book"]


def _tmdb(name, lang, year):
    info = posters.tmdb_info(name, lang, year)
    if not info:
        return None
    info = dict(info)
    info["source"] = "TMDB"
    return info


def _anilist(name, kind):
    d = posters._post_json(
        "https://graphql.anilist.co",
        {
            "query": (
                "query($s:String,$t:MediaType){Media(search:$s,type:$t){"
                "title{romaji english} synonyms startDate{year} genres "
                "description(asHtml:false) studios(isMain:true){nodes{name}} "
                "staff(perPage:6){edges{role node{name{full}}}} coverImage{large}}}"
            ),
            "variables": {"s": name, "t": kind},
        },
    )
    m = (d.get("data") or {}).get("Media") or {}
    if not m:
        return None
    t = m.get("title") or {}
    names = [t.get("romaji"), t.get("english")] + (m.get("synonyms") or [])
    if max((fuzz.ratio(name.lower(), n.lower()) for n in names if n), default=0) < 85:
        return None
    if kind == "ANIME":
        creator = ", ".join(n["name"] for n in (m.get("studios") or {}).get("nodes") or [])
    else:
        edges = (m.get("staff") or {}).get("edges") or []
        story = [e for e in edges if "story" in (e.get("role") or "").lower()] or edges[:1]
        creator = ", ".join(e["node"]["name"]["full"] for e in story)
    desc = re.sub(r"<[^>]+>", " ", m.get("description") or "")
    return {
        "title": t.get("english") or t.get("romaji") or name,
        "kind": kind.lower(),
        "year": str((m.get("startDate") or {}).get("year") or ""),
        "creator": creator,
        "genres": ", ".join(m.get("genres") or []),
        "overview": " ".join(desc.split())[:400],
        "poster": (m.get("coverImage") or {}).get("large") or "",
        "source": "AniList",
    }


def _book(name):
    q = urllib.parse.quote(name)
    d = posters._get_json(
        "https://openlibrary.org/search.json?title=" + q
        + "&sort=editions&limit=5&fields=title,author_name,first_publish_year,cover_i,subject"
    )
    for doc in d.get("docs") or []:
        if fuzz.ratio((doc.get("title") or "").lower(), name.lower()) >= 85:
            cover = doc.get("cover_i")
            return {
                "title": doc["title"],
                "kind": "book",
                "year": str(doc.get("first_publish_year") or ""),
                "creator": ", ".join((doc.get("author_name") or [])[:2]),
                "genres": ", ".join((doc.get("subject") or [])[:4]),
                "overview": "",
                "poster": f"https://covers.openlibrary.org/b/id/{cover}-M.jpg" if cover else "",
                "source": "Open Library",
            }
    return None


def lookup(message: str, domain: str = ""):
    """Best verified match for the title in message, or None."""
    try:
        name, lang, year = posters.parse_title_query(message)
        if not name:
            return None
        for src in _ORDER.get(domain, _DEFAULT_ORDER):
            if src == "tmdb":
                info = _tmdb(name, lang, year)
            else:
                ck = f"facts|{src}|{name.lower()}"
                cache = posters._load()
                info = cache.get(ck) or None
                if not info:
                    try:
                        if src == "anilist_anime":
                            info = _anilist(name, "ANIME")
                        elif src == "anilist_manga":
                            info = _anilist(name, "MANGA")
                        else:
                            info = _book(name)
                    except Exception:
                        info = None
                    if info:
                        cache[ck] = info
                        posters._save(cache)
            if info:
                return info
    except Exception:
        pass
    return None


def as_prompt(info: dict) -> str:
    """Text block for the LLM prompt."""
    lines = [
        "VERIFIED FACTS (source: " + info.get("source", "web") + "). "
        "Use only these for year, creator and plot. Do not invent other details.",
        f"Title: {info['title']} ({info['kind']})",
    ]
    for label, key in (("Year", "year"), ("Language", "language"), ("Creator", "creator"),
                       ("Cast", "cast"), ("Genres", "genres"), ("Overview", "overview")):
        if str(info.get(key, "")).strip():
            lines.append(f"{label}: {info[key]}")
    return "\n".join(lines)
