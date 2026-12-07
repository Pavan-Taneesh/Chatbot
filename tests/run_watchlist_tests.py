import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chatbot import watchlist as wl
from chatbot.dataset import load_titles, search_titles
from chatbot.watchlist_commands import handle_watchlist_command as cmd

# use a temp file, never touch the real data/watchlist.json
wl.WATCHLIST_PATH = Path(tempfile.mkdtemp()) / "watchlist.json"
titles = load_titles()

passed = failed = 0


def check(name, ok):
    global passed, failed
    passed += ok
    failed += (not ok)
    print(f"{'PASS' if ok else 'FAIL'} | {name}")


def status_of(title, domain=None):
    for e in wl.entries():
        if e["title"] == title and (domain is None or e["domain"] == domain):
            return e["status"]
    return None


# every title maps to exactly one list, no clashes inside a list
seen = {}
for r in titles:
    k = (wl.list_of(r), r["title"])
    seen[k] = seen.get(k, 0) + 1
check("no duplicate title inside one list", max(seen.values()) == 1)
check("all records map to a known list", all(wl.list_of(r) in wl.LISTS for r in titles))

check("empty show", "empty" in cmd("show my watchlist", titles))
check("add -> Want", "Added" in cmd("add Death Note to my watchlist", titles) and status_of("Death Note") == "Want")
check("add again -> already", "already" in cmd("add Death Note to my watchlist", titles))
check("add to completed list", cmd("add Pink to my completed list", titles) and status_of("Pink") == "Completed")
check("mark as currently", cmd("mark Death Note as currently watching", titles) and status_of("Death Note") == "Currently")
check("I finished X", cmd("I finished Death Note", titles) and status_of("Death Note") == "Completed")
check("I dropped X", cmd("I dropped Pink", titles) and status_of("Pink") == "Dropped")
check("I want to read 1984", cmd("I want to read 1984", titles) and status_of("1984") == "Want")
check("show lists titles", "Death Note" in cmd("show my watchlist", titles))
check("show filter anime", "1984" not in cmd("show my anime list", titles))
check("show filter dropped", "Pink" in cmd("show my dropped list", titles) and "1984" not in cmd("show my dropped list", titles))
check("odyssey book via hint", cmd("add the book The Odyssey to my watchlist", titles) and status_of("The Odyssey", "literature") == "Want")
# titles that are not in the dataset (custom titles)
before = len(wl.entries())
check("unknown title asks for type", "what it is" in cmd("add Zzzqq Nonexistent to my watchlist", titles) and len(wl.entries()) == before)
check("custom add with type", "not in dataset" in cmd("add Zzzqq Nonexistent to my watchlist as a book", titles) and status_of("Zzzqq Nonexistent") == "Want")
check("custom saved as book list", any(e["list"] == "book" and e["custom"] for e in wl.entries() if e["title"] == "Zzzqq Nonexistent"))
check("custom statement w/ type", cmd("I finished Qwerty Saga as a series", titles) and status_of("Qwerty Saga") == "Completed")
check("custom update by name", cmd("Qwerty Saga dropped", titles) and status_of("Qwerty Saga") == "Dropped")
check("custom statement no type asks", "what it is" in cmd("I finished Atomic Habits", titles) and status_of("Atomic Habits") is None)
check("custom reading hint -> book", cmd("I finished reading Atomic Habits", titles) and status_of("Atomic Habits") == "Completed")
check("ordinary chat not hijacked", cmd("I finished my homework", titles) is None and cmd("I read a lot of books", titles) is None)
check("custom in prompt context", "Qwerty Saga" in wl.prompt_context())
check("custom remove", "Removed" in cmd("remove Qwerty Saga from my watchlist", titles) and status_of("Qwerty Saga") is None)

# status phrasings
for phrase, expected in [
    ("Death Note completed", "Completed"), ("watched Death Note", "Completed"),
    ("move Death Note to completed", "Completed"), ("mark Death Note completed", "Completed"),
    ("I'm not watching Death Note anymore", "Dropped"), ("I gave up Death Note", "Dropped"),
    ("not interested in Death Note", "Dropped"), ("I don't want to watch Death Note", "Dropped"),
    ("I began Death Note", "Currently"), ("I'm halfway through Death Note", "Currently"),
    ("I'm binging Death Note", "Currently"), ("currently watching Death Note", "Currently"),
]:
    cmd(phrase, titles)
    check(f"phrase: {phrase}", status_of("Death Note") == expected)
cmd("I finished Death Note", titles)  # reset for the tests below
check("question not hijacked", cmd("Is Death Note completed?", titles) is None)
check("tell me about not hijacked", cmd("Tell me about Death Note, I watched it", titles) is None)
# must NOT be hijacked
check("question not a command", cmd("What is 1984 about?", titles) is None)
check("reco not a command", cmd("I finished Death Note, suggest something similar", titles) is None)
check("plain reco not a command", cmd("Recommend a thriller movie", titles) is None)
check("question w/ read not a command", cmd("Have I read 1984? what is it about?", titles) is None)

# exclusion in search
skip = wl.skip_keys()
check("skip has completed+dropped", ("Death Note", "anime_manga") in skip and ("Pink", "movies_series") in skip)
hits = search_titles("recommend a dark mystery thriller anime like psychological", "anime_manga", titles, exclude=skip)
check("completed not recommended", all(h["title"] != "Death Note" for h in hits))
hits = search_titles("tell me about Death Note", "anime_manga", titles, exclude=skip)
check("named completed title still answerable", any(h["title"] == "Death Note" for h in hits))

check("remove", "Removed" in cmd("remove Pink from my watchlist", titles) and status_of("Pink") is None)
check("remove missing", "not on your watchlist" in cmd("remove Pink from my watchlist", titles))
check("prompt context", "Completed: Death Note" in wl.prompt_context())

wl.WATCHLIST_PATH.write_text("{broken", encoding="utf-8")
check("corrupt file -> empty, no crash", wl.entries() == [] and wl.prompt_context() == "")

print(f"\n{passed}/{passed + failed} passed")
sys.exit(1 if failed else 0)