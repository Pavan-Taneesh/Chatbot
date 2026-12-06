# YOMI

One chatbot for anime/manga, movies/series, and books. It detects the topic, answers or recommends from a local dataset (`data/titles.csv`, 656 titles), and uses Gemini to word the reply. Streamlit UI.

## Features

- Domain detection (anime/manga, movies/series, literature). Asks when unclear.
- Title info and recommendations from the dataset. "Like X" never recommends X back.
- Outside suggestions are labeled `(general knowledge)`.
- Source links only when you ask for them.
- Saved chat history (sidebar).
- Spoiler mode: Off / Light / Strict in the sidebar, or say "without spoilers".
- Personal watchlist: 5 lists (movie, series, anime, manga, book), 4 statuses (Want, Currently, Completed, Dropped). Completed and Dropped titles are not recommended again.

### Watchlist chat commands

These run locally and do not use the Gemini quota.

```
add Death Note to my watchlist
I finished Death Note
I'm watching Dark
I dropped Pink
I want to read 1984
mark Dune as completed
remove Pink from my watchlist
show my watchlist
show my anime list
```

The sidebar section "My watchlist" does the same with buttons. Only titles in the dataset can be added, one per message.

## Setup (Windows PowerShell)

```powershell
git clone https://github.com/Pavan-Taneesh/Chatbot.git
cd Chatbot
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `.env` and set your own `GEMINI_API_KEY`. Never commit `.env` or share keys in chat.
Get a free key: https://aistudio.google.com/apikey

Without a key the bot still runs and answers with plain text from the dataset. Watchlist commands work either way.

## Run

```powershell
venv\Scripts\activate
streamlit run app.py
```

Restart Streamlit after changing `data/titles.csv` (it is cached).

## Tests

```powershell
python tests/run_domain_tests.py       # domain detection
python tests/run_watchlist_tests.py    # watchlist (uses a temp file)
python tests/chat_cli.py               # chat in the terminal
python tests/run_test_questions.py     # runs the 20 team test questions, writes tests/results.md
```

`chat_cli.py` uses your real `data/watchlist.json`. Delete that file for a clean state.

## Project layout

```
app.py                      Streamlit UI, chat history, spoiler selector, watchlist sidebar
chatbot/
  controller.py             handle_message(): the only function the UI calls
  domain_detector.py        keyword domain detection
  dataset.py                load_titles, search_titles, find_named_title
  response_generator.py     prompt, Gemini call, plain-text fallback, spoiler rules
  watchlist.py              watchlist storage (data/watchlist.json)
  watchlist_commands.py     chat commands for the watchlist
data/
  titles.csv                dataset used by the bot
  chats.json                saved chats (local, not in git)
  watchlist.json            watchlist (local, not in git)
tools/                      dataset pipeline (see below)
tests/
```

## Backend interface

```python
from chatbot.controller import handle_message
reply = handle_message(message, history, spoiler_level="off")
# history = previous turns: [{"role": "user"|"assistant", "content": "..."}]
# spoiler_level = "off" | "light" | "strict"
```

## Dataset tools (only if you edit the dataset)

The editable source is `data/dataset_v3.xlsx`. It is not in the repo, ask Member 3 for the file. The bot only needs `data/titles.csv`.

```powershell
pip install requests openpyxl
python tools/build_csv.py        # dataset_v3.xlsx -> data/titles.csv
python tools/enrich_dataset.py   # fills empty cells from OMDb, AniList, Open Library
python tools/fill_seasons.py     # copies show data to "Season N" rows
python tools/nettest.py          # checks which APIs your network can reach
```

`enrich_dataset.py` needs an OMDb key (free tier: 1000 requests per day). Data sources are listed in `data/SOURCES.md`.

## Known limits

- Gemini free tier allows about 15 requests per minute. Fast questions may return plain fallback text.
- Needs internet for Gemini wording.
- Spoiler mode is best effort, not a guarantee.
- Outside facts labeled `(general knowledge)` can be wrong. The bot sees only the top 5 dataset matches, so it may label a real dataset title as general knowledge.
- Dataset is mostly movies and series. Only 1 manga title.
- Some book rows have wrong author or year from Open Library (for example Narnia).
- All chats and the watchlist on one machine share one file each.
