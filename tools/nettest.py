import requests

TESTS = [
    ("AniList", "POST", "https://graphql.anilist.co",
     {"query": "{ Media(search: \"Akira\", type: ANIME) { id } }"}),
    ("Kitsu", "GET", "https://kitsu.io/api/edge/anime?filter[text]=akira&page[limit]=1", None),
    ("Wikipedia", "GET", "https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=akira&format=json", None),
    ("Jikan", "GET", "https://api.jikan.moe/v4/anime?q=akira&limit=1", None),
]

for name, method, url, body in TESTS:
    try:
        if method == "POST":
            r = requests.post(url, json=body, timeout=10)
        else:
            r = requests.get(url, timeout=10)
        print(name, "OK", r.status_code)
    except Exception as exc:
        print(name, "FAIL", type(exc).__name__)