"""YOMI - Streamlit chat UI with saved chat history."""
import json
import re
import random
import time
import uuid
from pathlib import Path
from rapidfuzz import fuzz

import streamlit as st
import csv, io

from collections import Counter
from chatbot import watchlist as wl
from chatbot import facts, posters
from faster_whisper import WhisperModel
from rapidfuzz import fuzz
from chatbot import facts
import wave
import numpy as np
from chatbot.dataset import load_titles, DATASET_PATH, find_named_title
from chatbot.domain_detector import detect_domain

try:
    from chatbot.controller import handle_message
except Exception as exc:  # missing file or import error in the controller
    handle_message = None
    IMPORT_ERROR = str(exc)
else:
    IMPORT_ERROR = ""

st.set_page_config(
    page_title="YOMI - what to watch and read next",
    page_icon="🎞️",
    layout="centered",
)

@st.cache_resource
def _whisper():
    return WhisperModel("small", device="cpu", compute_type="int8")


def transcribe(audio_file) -> str:
    audio_file.seek(0)
    with wave.open(audio_file) as w:
        sr, ch = w.getframerate(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        n = int(len(x) * 16000 / sr)
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
    segments, _ = _whisper().transcribe(x.astype(np.float32), vad_filter=False, language="en")
    return " ".join(s.text.strip() for s in segments).strip()

PALETTE = dict(
    BG="#03050A", GLOW="#0A2A66", SURF="#0B1424", SIDE="#060A13", LINE="#1D2B45",
    TEXT="#E6EAF2", MUTED="#8F9BB3", ACC="#FF8A3D", ACCTXT="#1F0E02",
)

CSS_TEMPLATE = """
:root { --r-ctl: 12px; --r-card: 16px; }
.stApp { background: radial-gradient(ellipse at center, %GLOW% 0%, %BG% 100%) fixed; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stBottom"], [data-testid="stBottom"] > div { background: transparent; }
.block-container { max-width: 860px; padding-top: 3rem; }
[data-testid="stSidebar"] { background: %SIDE%; border-right: 1px solid %LINE%; }
[data-testid="stSidebar"] .block-container { padding-top: 1rem; }

/* header: enters once on load */
.yomi-head { display: flex; align-items: center; gap: 0.8rem; animation: yomi-in 0.5s ease-out both; }
.yomi-mark { width: 42px; height: 42px; border-radius: 11px; background: %ACC%; position: relative; flex: none; }
.yomi-mark::after { content: ""; position: absolute; left: 16px; top: 12px;
  border-left: 14px solid %ACCTXT%; border-top: 9px solid transparent; border-bottom: 9px solid transparent; }
.yomi-word { font-size: 2.4rem; font-weight: 800; letter-spacing: 0.06em; line-height: 1; color: %TEXT%; }
.yomi-tag { font-size: 1.1rem; font-weight: 400; color: %MUTED%; margin: 0.9rem 0 0.15rem 0;
  animation: yomi-in 0.5s ease-out 0.08s both; }
.yomi-fact { font-size: 0.92rem; color: %MUTED%; margin: 0 0 1.6rem 0;
  animation: yomi-in 0.5s ease-out 0.16s both; }
@keyframes yomi-in { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }

/* chat bubbles: one radius; user bubbles tinted with the accent */
[data-testid="stChatMessage"] { background: %SURF%; border: 1px solid %LINE%;
  border-radius: var(--r-card); padding: 0.9rem 1.1rem; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  background: color-mix(in srgb, %ACC% 12%, %SURF%);
  border-color: color-mix(in srgb, %ACC% 30%, %LINE%); }
[data-testid="stChatInput"] { background: %SURF%; border: 1px solid %LINE%; border-radius: var(--r-card);
  min-height: 3.6rem; transition: border-color 0.12s ease, box-shadow 0.12s ease; }
[data-testid="stChatInput"] textarea { background: transparent; color: %TEXT%;
  padding: 1rem 1.2rem; box-shadow: none; }
[data-testid="stChatInput"] textarea:focus,
[data-testid="stChatInput"] textarea:focus-visible { outline: none; box-shadow: none; }
[data-testid="stChatInput"]:focus-within { border-color: %ACC%;
  box-shadow: 0 0 0 3px color-mix(in srgb, %ACC% 18%, transparent); }
[data-testid="stBottom"] > div { padding-bottom: 1.4rem; }

/* buttons: one shape, step on hover, press on click, 44px tap size */
button[data-testid^="stBaseButton"] { border-radius: var(--r-ctl); min-height: 44px;
  transition: transform 0.12s ease, border-color 0.12s ease, background 0.12s ease; }
[data-testid="stBaseButton-secondary"] { background: %SURF%; border: 1px solid %LINE%; color: %TEXT%; }
[data-testid="stBaseButton-secondary"]:hover { border-color: %ACC%; color: %TEXT%; transform: translateY(-1px); }
[data-testid="stBaseButton-secondary"]:active { transform: translateY(1px) scale(0.98); }
[data-testid="stBaseButton-tertiary"] { color: %TEXT%; }
[data-testid="stBaseButton-tertiary"]:hover { background: color-mix(in srgb, %TEXT% 8%, transparent); color: %TEXT%; }
[data-testid="stBaseButton-primary"] { background: %ACC%; border: 1px solid %ACC%; color: %ACCTXT%; }
[data-testid="stBaseButton-primary"] p { color: %ACCTXT%; }
[data-testid="stBaseButton-primary"]:hover { filter: brightness(1.08); color: %ACCTXT%; }

/* sidebar chat rows: left aligned, one line; delete buttons centred and quiet */
[data-testid="stSidebar"] [data-testid="stBaseButton-tertiary"],
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] { justify-content: flex-start; }
[data-testid="stSidebar"] [data-testid="stBaseButton-tertiary"] p,
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] p {
  text-align: left; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
[data-testid="stSidebar"] [class*="st-key-del_"] button,
[data-testid="stSidebar"] [class*="st-key-wl_del_"] button { justify-content: center; color: %MUTED%; }

/* tabs */
[data-baseweb="tab-highlight"] { background-color: %ACC%; }
button[role="tab"][aria-selected="true"] { color: %ACC%; }

/* welcome cards: equal height, lift 2px on hover */
[class*="st-key-welcome_card"] { background: %SURF%; border: 1px solid %LINE%; border-radius: var(--r-card);
  padding: 1rem; transition: transform 0.15s ease, border-color 0.15s ease; }
[class*="st-key-welcome_card"]:hover { transform: translateY(-2px); border-color: %ACC%; }
[class*="st-key-welcome_card"] button { background: transparent; justify-content: flex-start; min-height: 5rem; }
[class*="st-key-welcome_card"] button p { text-align: left; }

/* keyboard focus */
button:focus-visible, input:focus-visible, textarea:focus-visible, [role="tab"]:focus-visible {
  outline: 2px solid %ACC%; outline-offset: 2px; }

@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
"""


def build_css() -> str:
    out = CSS_TEMPLATE
    for key, val in PALETTE.items():
        out = out.replace(f"%{key}%", val)
    return out


st.markdown(f"<style>{build_css()}</style>", unsafe_allow_html=True)

GREETING = (
    "Hi, I'm YOMI! Ask me about anime or manga, movies or series, or books and "
    "webnovels. I can also recommend something based on what you like."
)
WELCOME_CARDS = [
    ("Anime and manga", [
        "Tell me about Attack on Titan",
        "Something similar to Death Note, but less violent",
    ]),
    ("Movies and series", [
        "Recommend a thriller movie",
        "Recommend something dark and mysterious",
    ]),
    ("Books and more", [
        "What is 1984 about?",
        "Show my watchlist",
    ]),
]
LOADING_TEXTS = [
    "Searching the library...",
    "Flipping through the archives...",
    "Rewinding the tape...",
]
USER_AVATAR = "🙂"
BOT_AVATAR = "🎞️"
AVATARS = {"user": USER_AVATAR, "assistant": BOT_AVATAR}

# Start of the plain-text replies the backend gives when the AI is unavailable.
# Lowercase. Verify against chatbot/ (see grep in the instructions).
FALLBACK_MARKERS = ("here is what i found in my dataset", "i couldn't find a match")
FALLBACK_NOTE = "Answered from the dataset only. The AI may be busy or unavailable."

CHATS_PATH = Path(__file__).resolve().parent / "data" / "chats.json"
MAX_CHATS = 50


# ---------- data ----------
@st.cache_data(show_spinner=False)
def get_titles():
    return load_titles()


titles, data_error = None, ""
try:
    titles = get_titles()
except FileNotFoundError:
    data_error = f"Dataset file not found at `{DATASET_PATH}`. Check that data/titles.csv exists."
except Exception as exc:
    data_error = f"Could not read the dataset: {exc}"


# ---------- saved chats (data/chats.json) ----------
def load_chats() -> dict:
    try:
        data = json.loads(CHATS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_chats(chats: dict) -> None:
    """Keep only the newest MAX_CHATS and write to disk. Never crash the UI."""
    try:
        newest = sorted(chats.items(), key=lambda kv: kv[1].get("updated", 0), reverse=True)
        for old_id, _ in newest[MAX_CHATS:]:
            chats.pop(old_id, None)
        tmp = CHATS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(chats, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(CHATS_PATH)
    except Exception as exc:
        print(f"[app] could not save chats: {exc}")


# ---------- state ----------
if "chats" not in st.session_state:
    st.session_state.chats = load_chats()
if "current_id" not in st.session_state:
    st.session_state.current_id = None  # None = new chat, not saved yet
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": GREETING}]
if "pending" not in st.session_state:
    st.session_state.pending = None


def reset_chat():
    st.session_state.current_id = None
    st.session_state.messages = [{"role": "assistant", "content": GREETING}]
    st.session_state.pending = None


def open_chat(chat_id: str):
    chat = st.session_state.chats.get(chat_id)
    if chat:
        st.session_state.current_id = chat_id
        st.session_state.messages = [dict(m) for m in chat["messages"]]
        st.session_state.pending = None


def delete_chat(chat_id: str):
    st.session_state.chats.pop(chat_id, None)
    save_chats(st.session_state.chats)
    if st.session_state.current_id == chat_id:
        reset_chat()


# ---------- watchlist callbacks ----------
def wl_change_status(entry_key: str, widget_key: str):
    wl.set_status_by_key(entry_key, st.session_state[widget_key])


def wl_change_rating(entry_key: str, widget_key: str):
    wl.set_rating_by_key(entry_key, st.session_state[widget_key])


def wl_remove(entry_key: str):
    wl.remove_by_key(entry_key)


def wl_add():
    rec = next(
        (r for r in (titles or []) if wl.list_of(r) == st.session_state.get("wl_add_list")
         and r["title"] == st.session_state.get("wl_add_title")),
        None,
    )
    if rec:
        wl.set_status(rec, st.session_state.get("wl_add_status", "Want"))


def wl_add_custom(title: str, list_name: str, status: str):
    title = " ".join((title or "").split())
    if not title or list_name not in wl.LISTS:
        return
    # if it is really in the dataset, use that record instead of making a custom one
    rec = next(
        (r for r in (titles or []) if r["title"].lower() == title.lower() and wl.list_of(r) == list_name),
        None,
    ) or wl.custom_record(title, list_name)
    wl.set_status(rec, status)


# ---------- chat helpers ----------
def ask_bot(message: str) -> str:
    """Call the chatbot and always return a displayable string."""
    if handle_message is None:
        return f"The chatbot module could not be loaded: `{IMPORT_ERROR}`"
    # history = everything before this message; only role and content go to the bot
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
    try:
        answer = handle_message(message, history)
    except Exception as exc:
        return (
            "Something went wrong while generating the answer "
            f"(`{type(exc).__name__}`). Check the AI/API settings and try again."
        )
    answer = (answer or "").strip()
    return answer or "I couldn't come up with an answer. Try rephrasing your question."


def is_fallback(reply: str) -> bool:
    return (reply or "").strip().lower().startswith(FALLBACK_MARKERS)


POSTER_ASK = re.compile(
    r"^\s*(?:tell me about|what(?:'s| is)|who(?:'s| is)|explain|describe|summari[sz]e)\b",
    re.IGNORECASE,
)
POSTER_SKIP = re.compile(r"recommend|suggest|similar|like|\bbest\b|\bnext\b", re.IGNORECASE)
CHAR_ASK = re.compile(
    r"^\s*(?:who(?:'s| is)|tell me about|describe)\s+(.+?)\s+(?:in|from|of)\s+(.+?)\s*\??\s*$",
    re.IGNORECASE,
)

_TYPE_WORDS = {
    "film": "movie", "movie": "movie", "series": "series", "show": "series",
    "tv": "series", "anime": "anime", "manga": "manga", "book": "book", "novel": "book",
}


def _poster_guess(raw: str, full: str = "", year: str = "") -> str | None:
    """Title not in dataset: try cover lookup across lists."""
    kept, hint = [], ""
    for w in re.sub(r"[^\w\s':&-]", " ", raw).split():
        t = _TYPE_WORDS.get(w.lower())
        if t:
            hint = hint or t
        else:
            kept.append(w)
    had_the = bool(kept) and (
        kept[0].lower() == "the"
        or bool(re.search(r"\bthe\s+" + re.escape(kept[0]) + r"\b", full, re.I))
    )
    while kept and kept[0].lower() in ("the", "a", "an"):
        kept = kept[1:]
    if not 1 <= len(kept) <= 6:
        return None
    name = " ".join(kept)
    if hint == "anime":
        img = posters.anime_first(name)
        if img:
            return img
    if hint:
        order = [hint]
    else:
         order = ["movie", "series", "anime", "manga", "book"]

    def _try(nm: str) -> str | None:
        for ln in order:
            for n in (("The " + nm, nm) if had_the else (nm, "The " + nm)):
                try:
                    url = posters.get_poster(n, ln, year if ln in ("movie", "series") else "")
                except Exception:
                    continue
                if url:
                    return url
        return None

    url = _try(name)
    if url:
        return url
    fixed = posters.spell_fix(name)  # typo: retry once with corrected spelling
    if fixed.lower() != name.lower():
        return _try(fixed)
    return None

def _bare_title_poster(user_text: str, reply: str):
    """Poster for a bare title message. Only if reply names the same title."""
    if not reply or len(user_text.split()) > 8:
        return None
    info = facts.lookup(user_text, detect_domain(user_text, []))
    if info and info.get("poster") and info["title"].lower() in reply.lower():
        return info["poster"]
    return None

def find_poster(user_text: str, reply: str = "") -> str | None:
    """Character image for 'who is X in Title'. Title cover for plain title questions."""
    try:
        ym = re.search(r"\b((?:19|20)\d{2})\b", reply or "") 
        year = ym.group(1) if ym else ""
        cm = CHAR_ASK.match(user_text)
        if cm and re.search(r"\b(character|role|who|plays?|played|portray\w*)\b", user_text, re.I):
            char, ttl = cm.group(1).strip(), cm.group(2).strip()
            rec = find_named_title(ttl, titles or [], detect_domain(ttl, []))
            if rec:
                img = posters.get_character_image_any(char, rec["title"], wl.list_of(rec))
            else:
                img = posters.get_character_image_any(char, ttl)
            if img:
                return img
            info = facts.lookup("tell me about " + ttl, detect_domain(ttl, []))
            return (info or {}).get("poster") or None
        m = POSTER_ASK.match(user_text)
        if POSTER_SKIP.search(user_text):
            return None
        if not m:
            return _bare_title_poster(user_text, reply)
        rec = find_named_title(user_text, titles or [], detect_domain(user_text, []))
        tail = user_text[m.end():]
        print("POSTER rec:", rec and rec["title"], flush=True)  # debug, remove later
        drop = {"the", "a", "an", "about", "is"}

        def toks(s):
            return [t for t in re.sub(r"[^\w\s]", " ", s.lower()).split() if t not in drop]
        typed = " ".join(toks(tail))
        if rec and fuzz.ratio(typed, " ".join(toks(rec["title"]))) >= 85:
            return posters.get_poster(rec["title"], wl.list_of(rec)) or None
        # not in dataset, or dataset match only fuzzy: verified lookup first
        info = facts.lookup(user_text, detect_domain(user_text, []))
        if info and info.get("poster"):
            return info["poster"]
        return _poster_guess(posters.spell_fix(tail), user_text, year)    
    except Exception as e:
        print("POSTER ERR", repr(e), flush=True)
        return None


@st.cache_data(show_spinner=False, max_entries=200)
def _img_bytes(url: str) -> bytes:
    return posters.fetch_image_bytes(url)


def show_body(text: str, poster: str | None):
    if poster:
        try:
            img = _img_bytes(poster)
        except Exception as e:
            print("IMG ERR", repr(e), flush=True)
            img = poster  # fall back to browser fetch
        c_img, c_txt = st.columns([1, 4])
        c_img.image(img, width="stretch")
        c_txt.markdown(text)
    else:
        st.markdown(text)


def render_message(m: dict):
    with st.chat_message(m["role"], avatar=AVATARS.get(m["role"])):
        show_body(m["content"], m.get("poster"))
        if m.get("fallback"):
            st.caption(FALLBACK_NOTE)


# ---------- sidebar ----------
with st.sidebar:
    tab_chats, tab_wl = st.tabs(["💬 Chats", "📚 Watchlist"])

    # --- Chats ---
    with tab_chats:
        st.button("Start a new chat", key="new_chat_side", use_container_width=True, on_click=reset_chat)
        ordered = sorted(
            st.session_state.chats.items(),
            key=lambda kv: kv[1].get("updated", 0),
            reverse=True,
        )
        if not ordered:
            st.caption("No saved chats yet.")
        else:
            st.caption(f"{len(ordered)} saved chats")
        for cid, chat in ordered:
            col_open, col_del = st.columns([5, 1])
            col_open.button(
                chat.get("title", "Chat"),
                key=f"open_{cid}",
                use_container_width=True,
                type="primary" if cid == st.session_state.current_id else "tertiary",
                on_click=open_chat,
                args=(cid,),
            )
            col_del.button("✕", key=f"del_{cid}", help="Delete chat", type="tertiary", on_click=delete_chat, args=(cid,))

    # --- Watchlist ---
    with tab_wl:
        if "wl_goto" in st.session_state:
            st.session_state.wl_view = st.session_state.pop("wl_goto")
        view = st.radio(
            "List", wl.LISTS, format_func=wl.LIST_LABELS.get, key="wl_view",
            horizontal=True, label_visibility="collapsed",
        )
        all_items = wl.entries()
        cnt = Counter(x["status"] for x in all_items)
        st.caption(f"{cnt['Completed']} completed, {cnt['Currently']} currently, {cnt['Want']} want")
        items = wl.entries(view)
        if not items:
            st.caption("Nothing here yet.")
        for e in items:
            k = wl.entry_key(e)
            # status is part of the widget key so the box follows changes made in chat
            wkey = f"wl_st_{k}_{e['status']}"
            st.markdown(f"**{e['title']}**")
            if e.get("custom"):
                st.caption("not in dataset")
            c_status, c_del = st.columns([4, 1])
            c_status.selectbox(
                "Status", wl.STATUSES, index=wl.STATUSES.index(e["status"]),
                key=wkey, label_visibility="collapsed",
                on_change=wl_change_status, args=(k, wkey),
            )
            c_del.button("✕", key=f"wl_del_{k}_{e['status']}", help="Remove", type="tertiary",
                         on_click=wl_remove, args=(k,))
            if e["status"] == "Completed":
                cur = e.get("rating")
                opts = [None, 1, 2, 3, 4, 5]
                rkey = f"wl_rt_{k}_{e['status']}_{cur}"
                st.selectbox(
                    "Rating", opts, index=opts.index(cur),
                    format_func=lambda r: "No rating" if r is None else "★" * r,
                    key=rkey, label_visibility="collapsed",
                    on_change=wl_change_rating, args=(k, rkey),
                )
        st.divider()
        st.markdown("**Add a title**")
        add_list = st.selectbox(
            "List", wl.LISTS, format_func=wl.LIST_LABELS.get, key="wl_add_list",
        )
        options = sorted(r["title"] for r in (titles or []) if wl.list_of(r) == add_list)
        if options:
            st.selectbox("Title", options, key="wl_add_title")
            st.selectbox("Status", wl.STATUSES, key="wl_add_status")
            st.button("Add to watchlist", use_container_width=True, on_click=wl_add)
        else:
            st.caption("No titles in this list in the dataset.")
        st.markdown("**Add a title not in the dataset**")
        with st.form("wl_custom_form", clear_on_submit=True):
            c_title = st.text_input("Title", placeholder="e.g. Dune")
            c_list = st.selectbox("List", wl.LISTS, format_func=wl.LIST_LABELS.get)
            c_status = st.selectbox("Status", wl.STATUSES)
            c_submit = st.form_submit_button("Add custom title", use_container_width=True)
        if c_submit:
            wl_add_custom(c_title, c_list, c_status)
            st.rerun()
        st.divider()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["title", "list", "status", "rating"])
        for x in all_items:
            w.writerow([x["title"], x.get("list", ""), x["status"], x.get("rating") or ""])
        st.download_button(
            "Download watchlist (CSV)",
            data=buf.getvalue().encode("utf-8-sig"),
            file_name="yomi_watchlist.csv",
            mime="text/csv",
            use_container_width=True,
        )


# ---------- main: header ----------
fact = (
    f'<p class="yomi-fact">{len(titles)} titles across anime, manga, movies, series and books.</p>'
    if titles else ""
)
st.markdown(
    '<div class="yomi-head"><div class="yomi-mark"></div>'
    '<span class="yomi-word">YOMI</span></div>'
    '<p class="yomi-tag">Find your next anime, movie, series or book.</p>' + fact,
    unsafe_allow_html=True,
)

if data_error:
    st.warning(data_error)

# ---------- main: history ----------
for m in st.session_state.messages:
    if m["content"] == GREETING:
        continue
    render_message(m)

# ---------- main: welcome cards (only before the first user message) ----------
welcome_slot = st.empty()
has_user_msg = any(m["role"] == "user" for m in st.session_state.messages)
if not has_user_msg:
    with welcome_slot.container():
        st.markdown("**Start with a question**")
        cols = st.columns(len(WELCOME_CARDS))
        for ci, (col, (label, prompts)) in enumerate(zip(cols, WELCOME_CARDS)):
            with col:
                with st.container(key=f"welcome_card_{ci}"):
                    st.markdown(f"**{label}**")
                    for pi, prompt in enumerate(prompts):
                        if st.button(prompt, key=f"welcome_{ci}_{pi}", use_container_width=True):
                            st.session_state.pending = prompt
        st.caption("Say \"add Dune to my watchlist\" to save a title.")
        st.caption("YOMI can make mistakes. Double-check important details.")

# ---------- main: input ----------
audio = st.audio_input("Speak your query")
voice_text = None
if audio is not None:
    key = hash(audio.getvalue())
    if st.session_state.get("last_audio") != key:
        st.session_state["last_audio"] = key
        with st.spinner("Transcribing..."):
            heard = transcribe(audio)
        st.caption(f"Heard: {heard!r}")
        voice_text = heard or None

typed = st.chat_input("Ask about a title or describe what you want to watch or read") or voice_text
user_text = typed if typed is not None else st.session_state.pending
st.session_state.pending = None

if user_text is not None:
    user_text = user_text.strip()
    if not user_text:
        st.toast("Type a question first.")
    else:
        welcome_slot.empty()  # hide the cards as soon as a message is sent
        with st.chat_message("user", avatar=USER_AVATAR):
            st.markdown(user_text)
        with st.chat_message("assistant", avatar=BOT_AVATAR):
            with st.spinner(random.choice(LOADING_TEXTS)):
                t0 = time.time()
                reply = ask_bot(user_text)
                poster = find_poster(user_text, reply)
            fallback = is_fallback(reply)
            show_body(reply, poster)
            if fallback:
                st.caption(FALLBACK_NOTE)
        # jump the watchlist view to the list the chat command just touched
        newest = wl.entries()
        if newest and newest[0].get("updated", 0) >= t0:
            st.session_state.wl_goto = newest[0]["list"]
        # Save after the call so `history` above excludes the current message.
        st.session_state.messages.append({"role": "user", "content": user_text})
        st.session_state.messages.append(
            {"role": "assistant", "content": reply, "fallback": fallback, "poster": poster}
        )
        # save this chat; first message creates it and names it
        cid = st.session_state.current_id
        if cid is None:
            cid = uuid.uuid4().hex[:8]
            st.session_state.current_id = cid
            one_line = " ".join(user_text.split())
            title = one_line if len(one_line) <= 32 else one_line[:30].rstrip() + "…"
            st.session_state.chats[cid] = {"title": title, "messages": [], "updated": 0}
        chat = st.session_state.chats[cid]
        chat["messages"] = [dict(m) for m in st.session_state.messages]
        chat["updated"] = time.time()
        save_chats(st.session_state.chats)
        st.rerun()  # redraw sidebar so the chat shows up in the list
