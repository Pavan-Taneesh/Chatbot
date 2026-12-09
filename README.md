# YOMI

One chatbot for anime/manga, movies/series, and books. It detects the topic, answers or recommends from a local dataset (`data/titles.csv`, about 1500 titles), and uses Gemini to word the reply. Titles outside the dataset are checked online (TMDB, AniList, Open Library) so the bot does not invent facts. You can type or speak your questions. Streamlit UI.

## Features

- Domain detection (anime/manga, movies/series, literature). Asks when unclear.
- Title info and recommendations from the dataset. "Like X" never recommends X back.
- Verified info for titles outside the dataset, taken from TMDB, AniList and Open Library. If nothing is found online, the bot says so and does not invent a year, creator, cast or plot.
- Posters and book covers next to the answer. If a title is not in the dataset, the poster comes from the online lookup.
- Character questions, for example "who is Rishi in Maharshi" or "character played by Prabhas in Maharshi". If no character image exists, the film poster is shown.
- Voice input: record a question with the microphone, or type it. Speech is transcribed locally with faster-whisper, so no extra API key is needed.
- Outside suggestions are labeled `(general knowledge)`.
- Source links only when you ask for them. The bot never adds link lines on its own.
- Saved chat history (sidebar).
- Spoiler mode: Off / Light / Strict in the sidebar, or say "without spoilers".
- Personal watchlist: 5 lists (movie, series, anime, manga, book), 4 statuses (Want, Currently, Completed, Dropped), and your own 1 to 5 star rating for Completed titles. Completed and Dropped titles are not recommended again.

### Watchlist chat commands

These run locally and do not use the Gemini quota.

```
add Death Note to my watchlist
add Dune to my watchlist as a book
I finished Death Note
I'm watching Dark
I dropped Pink
I want to read 1984
mark Dune as completed
Oopiri completed in my watchlist
add 5 star rating to Oopiri in my watchlist
remove Pink from my watchlist
show my watchlist
show my anime list
```

You can also ask about a title first and then say "add it to my watchlist". The bot uses the most recent title you asked about.

The sidebar section "My watchlist" does the same with buttons.

How titles are matched:

- Titles in the dataset are added directly.
- Titles outside the dataset can be added too. They are saved as "not in dataset". If the bot does not know the type, it asks, and you answer with the type, for example "movie". Types: movie, series, anime, manga, book.
- If the name looks misspelled or differs from the official title, the bot asks "Did you mean X?" and you answer yes. Nothing is saved until you confirm.
- Filler words such as "the Telugu film" are ignored when the title is read.
- Ratings are 1 to 5 stars and work only for Completed titles. Titles outside the dataset have no public rating, only your own.
- One title per message.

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

The poster and title lookups may need extra keys. Check `.env.example` for the names the lookups read.

Without a key the bot still runs and answers with plain text from the dataset. Watchlist commands work either way.

Voice input needs Streamlit 1.39 or newer. `requirements.txt` installs `faster-whisper`.

## Run

```powershell
venv\Scripts\activate
streamlit run app.py
```

Restart Streamlit after changing `data/titles.csv` (it is cached).

## Voice input

Use the "Speak your query" recorder above the chat box. Record, stop, and the transcript runs as a normal question. The line "Heard: ..." shows what the model understood, so you can spot a misheard title. Typing in the chat box still works.

Notes:

- Allow the microphone in the browser. If the transcript is empty or always the same word, the browser is probably using the wrong input device. Pick the correct microphone in the browser site settings and in Windows Sound settings, then record again.
- The first voice query downloads the speech model. The `medium` model is about 1.5 GB and the first run is slow. For a faster, less accurate model, change `"medium"` to `"small"` in the `_whisper()` function in `app.py`.
- Titles and names can be misheard, especially non-English ones. The `initial_prompt` text in `transcribe()` in `app.py` lists titles the model should favor. Add your common titles there.
- Silent clips are ignored, so the model cannot invent text from silence.
- The microphone works on `localhost`. A deployed app needs HTTPS.
- The language is set to English. Remove `language="en"` in `transcribe()` to allow other languages.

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
app.py                      Streamlit UI, chat history, voice input, spoiler selector, watchlist sidebar, poster logic
chatbot/
  controller.py             handle_message(): the only function the UI calls
  domain_detector.py        keyword domain detection
  dataset.py                load_titles, search_titles, find_named_title
  facts.py                  verified online lookup (TMDB, AniList, Open Library)
  posters.py                posters and book covers, with a cache
  response_generator.py     prompt, Gemini call, plain-text fallback, spoiler rules
  watchlist.py              watchlist storage (data/watchlist.json)
  watchlist_commands.py     chat commands for the watchlist
data/
  titles.csv                dataset used by the bot
  posters.json              poster cache (can be rebuilt)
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
- Needs internet for Gemini wording, online title lookups, posters and covers.
- Spoiler mode is best effort, not a guarantee.
- Outside facts labeled `(general knowledge)` can be wrong. The bot sees only the top 5 dataset matches, so it may label a real dataset title as general knowledge.
- Online lookups can pick the wrong title when several share a name (for example books called "The Alchemist"). Check the poster and the first line of the answer.
- Speech recognition can mishear unusual titles. The bot asks "Did you mean ...?" when you add a title that looks misspelled, so check the confirmation before you say yes.
- Some book rows have wrong author or year from Open Library (for example Narnia).
- All chats and the watchlist on one machine share one file each.
