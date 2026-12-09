# YOMI

One chatbot for anime/manga, movies/series, and books. It detects the topic, answers or recommends from a local dataset (`data/titles.csv`, 1500 titles), and uses an LLM (NVIDIA first, Gemini as backup) to word the reply. Titles outside the dataset are checked online (TMDB, AniList, Open Library). You can type or speak your questions. Streamlit UI.

Dataset size by format: 656 movies, 410 series, 202 books, 197 anime, 35 manga.

## Features

- Domain detection (anime/manga, movies/series, literature). Asks when unclear.
- Title info and recommendations from the dataset. "Like X" never recommends X back.
- Verified facts for titles outside the dataset: TMDB for movies and series, AniList for anime and manga, Open Library for books. If nothing is found online, the bot says so and does not invent a year, creator, cast or plot.
- Posters and book covers next to the answer. They come from the dataset match when there is one, otherwise from the online lookup. Lookups are cached in `data/posters.json`.
- Character questions, for example "who is Rishi in Maharshi" or "character played by Prabhas in Maharshi". If no character image is found, the film poster is shown.
- Voice input: record a question with the microphone, or type it. Speech is transcribed locally with faster-whisper, so no speech API key is needed.
- Outside suggestions are labeled `(general knowledge)`.
- Source links only when you ask for them. The bot never adds link lines on its own.
- Saved chat history (sidebar).
- Personal watchlist: 5 lists (movie, series, anime, manga, book), 4 statuses (Want, Currently, Completed, Dropped), and your own 1 to 5 star rating for Completed titles. Completed and Dropped titles are not recommended again. The sidebar can export the watchlist as CSV.

### Watchlist chat commands

These run locally and do not use any LLM quota.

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

How titles are matched:

- Titles in the dataset are added directly.
- Titles outside the dataset can be added too. They are saved as "not in dataset". If the bot does not know the type, it asks, and you answer with the type, for example "movie". Types: movie, series, anime, manga, book.
- If the name looks misspelled or differs from the official title, the bot asks "Did you mean X?" and you answer yes. Nothing is saved until you confirm.
- Filler words such as "the Telugu film" are ignored when the title is read.
- Ratings are 1 to 5 stars and work only for Completed titles. Titles outside the dataset have no public rating, only your own.
- One title per message.

### Watchlist sidebar

The sidebar has two tabs: Chats and Watchlist. In the Watchlist tab you can switch lists, change a title's status, rate Completed titles, remove titles, add a dataset title, add a custom title that is not in the dataset, and download the list as CSV.

## Setup (Windows PowerShell)

```powershell
git clone https://github.com/Pavan-Taneesh/Chatbot.git
cd Chatbot
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `.env` and set your own keys. Never commit `.env` or share keys in chat.

| Variable | Used for |
|---|---|
| `GEMINI_API_KEY` | Gemini replies. Free key: https://aistudio.google.com/apikey |
| `GEMINI_MODEL` | gemini-3.5-flash-lite |
| `NVIDIA_API_KEY` | NVIDIA replies. Tried first when set |
| `NVIDIA_MODEL` | nvidia/nemotron-3.5-lightning-30b-a3b |
| `TMDB_API_KEY` | Movie and series facts and posters |
| `OMDB_API_KEY` | Poster fallback and cast lookup. Also needed by `tools/enrich_dataset.py` |

`.env.example` lists only the Gemini and NVIDIA variables. Add `TMDB_API_KEY=` and `OMDB_API_KEY=` to your `.env` yourself.

Reply order: NVIDIA if its key is set, then Gemini, then plain text from the dataset. Without any key the bot still runs and answers with plain text from the dataset. Watchlist commands work either way. Without `TMDB_API_KEY`, movie and series lookups outside the dataset return nothing.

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

- Allow the microphone in the browser. If the transcript is empty, or is always the same short word such as "You", the browser is probably recording silence from the wrong input device. Pick the correct microphone in the browser site settings and in Windows Sound settings, then record again.
- The first voice query downloads the speech model. The app uses the `small` model, about 460 MB. For better accuracy on unusual titles, change `"small"` to `"medium"` in the `_whisper()` function in `app.py`. It is about 1.5 GB and slower.
- Titles and names can be misheard, especially non-English ones. Check the "Heard" line before relying on the answer.
- The language is set to English. Remove `language="en"` in `transcribe()` in `app.py` to allow other languages.
- The microphone works on `localhost`. A deployed app needs HTTPS.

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
app.py                      Streamlit UI, chat history, voice input, watchlist sidebar, poster logic
chatbot/
  controller.py             handle_message(): the only function the UI calls
  domain_detector.py        keyword domain detection
  dataset.py                load_titles, search_titles, find_named_title
  facts.py                  verified online lookup (TMDB, AniList, Open Library)
  posters.py                posters, book covers, character images, disk cache
  response_generator.py     prompt, NVIDIA and Gemini calls, plain-text fallback
  watchlist.py              watchlist storage (data/watchlist.json)
  watchlist_commands.py     chat commands for the watchlist
data/
  titles.csv                dataset used by the bot
  dataset_v3.xlsx           editable source of the dataset
  ReelVerse_Dataset_Updated.xlsx   earlier dataset file
  posters.json              lookup cache (can be rebuilt)
  chats.json                saved chats (local, not in git)
  watchlist.json            watchlist (local, not in git)
.streamlit/config.toml      dark theme
tools/                      dataset pipeline and NVIDIA test scripts (see below)
tests/
```

## Backend interface

```python
from chatbot.controller import handle_message
reply = handle_message(message, history)
# history = previous turns: [{"role": "user"|"assistant", "content": "..."}]
```

## Dataset tools (only if you edit the dataset)

The editable source is `data/dataset_v3.xlsx`. The bot only needs `data/titles.csv`.

```powershell
pip install requests openpyxl
python tools/build_csv.py        # dataset_v3.xlsx -> data/titles.csv
python tools/enrich_dataset.py   # fills empty cells from OMDb, AniList, Open Library
python tools/fill_seasons.py     # copies show data to "Season N" rows
python tools/nettest.py          # checks which APIs your network can reach
```

`enrich_dataset.py` needs `OMDB_API_KEY` (free tier: 1000 requests per day). Data sources are listed in `data/SOURCES.md`.

`tools/nvidia_models.py` and `tools/nvidia_test.py` are small scripts to list and test NVIDIA models. They read `NVIDIA_API_KEY` from `.env`.

## Known limits

- The Gemini free tier allows about 15 requests per minute. Fast questions may return plain fallback text.
- Needs internet for the LLM, online title lookups, posters and covers.
- Outside facts labeled `(general knowledge)` can be wrong. The bot sees only the top 5 dataset matches, so it may label a real dataset title as general knowledge.
- Online lookups can pick the wrong title when several share a name (for example books called "The Alchemist"). Check the poster and the first line of the answer.
- Speech recognition can mishear unusual titles. When you add a title that looks misspelled, the bot asks "Did you mean ...?", so check the confirmation before you say yes.
- Most of the dataset is movies and series. Only 35 titles are manga.
- Some book rows have wrong author or year from Open Library (for example Narnia).
- All chats and the watchlist on one machine share one file each.
