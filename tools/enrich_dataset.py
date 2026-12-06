"""Fill format, year, creator, language, premise, source_url from free APIs.

Movies/series -> OMDb (needs OMDB_API_KEY in .env)
Anime/manga   -> Jikan (no key)
Books         -> Open Library (no key)

Only empty cells are filled, so you can rerun safely.
Always review rows where `check` says CHECK.

Usage (venv on, from the Chatbot folder):
  python tools/enrich_dataset.py --limit 50
  python tools/enrich_dataset.py --domain anime_manga --start 0 --limit 30
"""
import argparse
import os
import re
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "dataset_v3.xlsx"
OUT = ROOT / "data" / "dataset_v3.xlsx"  # edited in place, rows only filled when empty

NEW_COLS = ["format", "year", "creator", "language", "premise", "source_url", "match_note", "check"]
HEADERS = {"User-Agent": "ReelVerse-college-project/1.0"}


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def two_sentences(text: str) -> str:
    text = " ".join(str(text or "").split())
    if not text or text.upper() == "N/A":
        return ""
    parts = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(parts[:2])


def get_json(url: str, params: dict | None = None):
    last = None
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=30)
            if r.status_code == 429:
                time.sleep(5)
                continue
            r.raise_for_status()
            return r.json()
        except (requests.ConnectionError, requests.Timeout) as exc:
            last = exc
            time.sleep(3)
    raise last or RuntimeError("rate limited")


def first_year(text) -> str:
    m = re.search(r"\d{4}", str(text or ""))
    return m.group(0) if m else ""


# ---------- movies / series (OMDb) ----------
def enrich_movie(row, key: str) -> dict:
    data = get_json("https://www.omdbapi.com/", {"t": row["title"], "plot": "short", "apikey": key})
    if data.get("Response") != "True":
        return {"match_note": f"OMDb: {data.get('Error', 'no result')}", "check": "CHECK"}
    kind = data.get("Type", "")
    creator = data.get("Director", "")
    if creator in ("", "N/A"):
        creator = data.get("Writer", "")
    # our genre column looks like "Hindi; Comedy, Drama"
    lang = str(row["genre"]).split(";")[0].strip() if ";" in str(row["genre"]) else ""
    if not lang:
        lang = data.get("Language", "").split(",")[0].strip()
    same = norm(data.get("Title", "")) == norm(row["title"])
    return {
        "format": "movie" if kind == "movie" else "series",
        "year": first_year(data.get("Year")),
        "creator": "" if creator == "N/A" else creator.split(",")[0].strip(),
        "language": "" if lang == "N/A" else lang,
        "premise": two_sentences(data.get("Plot")),
        "source_url": f"https://www.imdb.com/title/{data.get('imdbID')}/",
        "match_note": f"OMDb: {data.get('Title')} ({data.get('Year')}) {kind}",
        "check": "ok" if same else "CHECK",
    }


# ---------- anime / manga (AniList) ----------
ANILIST_URL = "https://graphql.anilist.co"
ANILIST_FIELDS = """
  id format countryOfOrigin siteUrl description(asHtml: false)
  startDate { year }
  title { romaji english native }
  synonyms
  studios(isMain: true) { nodes { name } }
  staff(perPage: 4, sort: RELEVANCE) { edges { role node { name { full } } } }
"""
ANILIST_QUERY = (
    "query ($search: String) {"
    " anime: Page(perPage: 10) { media(search: $search, type: ANIME) { ...F } }"
    " manga: Page(perPage: 10) { media(search: $search, type: MANGA) { ...F } }"
    "} fragment F on Media {" + ANILIST_FIELDS + "}"
)
COUNTRY_LANG = {"JP": "Japanese", "KR": "Korean", "CN": "Chinese", "TW": "Chinese"}


def post_json(url: str, body: dict):
    last = None
    for attempt in range(3):
        try:
            r = requests.post(url, json=body, headers=HEADERS, timeout=30)
            if r.status_code == 429:
                time.sleep(20)
                continue
            r.raise_for_status()
            return r.json()
        except (requests.ConnectionError, requests.Timeout) as exc:
            last = exc
            time.sleep(3)
    raise last or RuntimeError("rate limited")


def clean_description(text) -> str:
    text = re.sub(r"~!.*?!~", " ", str(text or ""), flags=re.DOTALL)  # AniList spoiler tags
    text = re.sub(r"<[^>]+>", " ", text)  # html tags
    text = re.sub(r"\(Source:[^)]*\)", " ", text)
    return two_sentences(text)


def _anilist_pick(items: list, title: str):
    key = norm(title)

    def names(item):
        t = item.get("title") or {}
        raw = [t.get("romaji"), t.get("english"), t.get("native")] + (item.get("synonyms") or [])
        return [n for n in raw if n]

    for item in items or []:
        if any(norm(n) == key for n in names(item)):
            return item
    for item in items or []:  # partial: "Code Geass" inside "Code Geass: Hangyaku no Lelouch"
        if key and any(key in norm(n) for n in names(item)):
            item["_partial"] = True
            return item
    return None


def _creator(item: dict, is_anime: bool) -> str:
    if is_anime:
        nodes = (item.get("studios") or {}).get("nodes") or []
        return nodes[0]["name"] if nodes else ""
    edges = (item.get("staff") or {}).get("edges") or []
    story = [e for e in edges if "story" in str(e.get("role", "")).lower()]
    pick = (story or edges or [None])[0]
    return pick["node"]["name"]["full"] if pick else ""


def enrich_anime(row) -> dict:
    search = str(row["title"]).replace("’", "'")
    data = post_json(ANILIST_URL, {"query": ANILIST_QUERY, "variables": {"search": search}})
    time.sleep(0.8)  # AniList limit: 90 requests per minute
    if data.get("errors") and not data.get("data"):
        return {"match_note": "AniList: query error", "check": "CHECK"}
    d = data.get("data") or {}
    anime = _anilist_pick((d.get("anime") or {}).get("media"), row["title"])
    manga = _anilist_pick((d.get("manga") or {}).get("media"), row["title"])
    if not anime and not manga:
        return {"match_note": "AniList: no exact title match", "check": "CHECK"}
    both = bool(anime and manga)
    if anime:
        item, fmt = anime, "anime"
    else:
        item = manga
        fmt = "webnovel" if item.get("format") == "NOVEL" else "manga"
    t = item.get("title") or {}
    note = f"AniList: {t.get('romaji') or t.get('english')} ({item.get('format')})"
    if both:
        note += " | also exists as manga, check format"
    return {
        "format": fmt,
        "year": str((item.get("startDate") or {}).get("year") or ""),
        "creator": _creator(item, fmt == "anime"),
        "language": COUNTRY_LANG.get(item.get("countryOfOrigin"), "Japanese"),
        "premise": clean_description(item.get("description")),
        "source_url": item.get("siteUrl", ""),
        "match_note": note,
        "check": "CHECK" if item.get("_partial") else "ok",
    }


# ---------- books (Open Library) ----------
def enrich_book(row) -> dict:
    data = get_json(
        "https://openlibrary.org/search.json",
        {"title": row["title"], "limit": 3, "fields": "title,author_name,first_publish_year,key"},
    )
    docs = data.get("docs", [])
    if not docs:
        return {"match_note": "OpenLibrary: no result", "check": "CHECK"}
    doc = next((d for d in docs if norm(d.get("title", "")) == norm(row["title"])), docs[0])
    premise = ""
    try:
        work = get_json(f"https://openlibrary.org{doc['key']}.json")
        desc = work.get("description", "")
        premise = two_sentences(desc.get("value", "") if isinstance(desc, dict) else desc)
    except Exception:
        pass
    same = norm(doc.get("title", "")) == norm(row["title"])
    authors = doc.get("author_name") or [""]
    return {
        "format": "book",
        "year": str(doc.get("first_publish_year", "")),
        "creator": authors[0],
        "premise": premise,
        "source_url": f"https://openlibrary.org{doc['key']}",
        "match_note": f"OpenLibrary: {doc.get('title')}",
        "check": "ok" if same else "CHECK",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--domain", choices=["movies_series", "anime_manga", "literature"])
    args = ap.parse_args()

    key = os.getenv("OMDB_API_KEY", "")
    df = pd.read_excel(SRC).astype(object).fillna("")
    for col in NEW_COLS:
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].astype(object)

    idx = [i for i in df.index if not args.domain or df.at[i, "domain"] == args.domain]
    idx = idx[args.start : args.start + args.limit]
    print(f"Processing {len(idx)} rows")

    for n, i in enumerate(idx, 1):
        row = df.loc[i]
        if str(row["source_url"]).startswith("http"):
            continue  # already enriched
        try:
            if row["domain"] == "movies_series":
                if not key:
                    print("OMDB_API_KEY missing in .env, skipping movies")
                    continue
                result = enrich_movie(row, key)
            elif row["domain"] == "anime_manga":
                result = enrich_anime(row)
            else:
                result = enrich_book(row)
        except Exception as exc:
            result = {"match_note": f"ERROR {type(exc).__name__}", "check": "CHECK"}
        for col, val in result.items():
            if val != "" and str(df.at[i, col]).strip() == "":
                df.at[i, col] = val
            elif col in ("match_note", "check"):
                df.at[i, col] = val
        print(f"{n}/{len(idx)} {row['title']} -> {result.get('check')} | {result.get('match_note', '')}")
        if n % 10 == 0:
            df.to_excel(OUT, index=False)

    df.to_excel(OUT, index=False)
    print("Saved", OUT)


if __name__ == "__main__":
    main()