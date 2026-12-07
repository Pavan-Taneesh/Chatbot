"""YOMI - Streamlit chat UI (Member 2) with saved chat history."""
import json
import time
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

from chatbot import watchlist as wl
from chatbot.dataset import load_titles, DATASET_PATH
from chatbot.dataset import load_titles, DATASET_PATH

# Use Member 1's real controller if it exists; otherwise fall back to the stub
# so the UI can always be built and demoed.
try:
    from chatbot.controller import handle_message
    USING_STUB = getattr(handle_message, "is_stub", False)
except Exception as exc:  # missing file, import error in their code, etc.
    handle_message = None
    USING_STUB = False
    IMPORT_ERROR = str(exc)
else:
    IMPORT_ERROR = ""

st.set_page_config(page_title="YOMI", page_icon="🎞️", layout="centered")

st.markdown(
    """
    <style>
      .block-container { max-width: 760px; padding-top: 2rem; }
      .rv-sub { color: #5b6075; margin-top: -0.6rem; margin-bottom: 1.2rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

GREETING = (
    "Hi, I'm YOMI! Ask me about anime or manga, movies or series, or books and "
    "webnovels. I can also recommend something based on what you like."
)
EXAMPLES = [
    "Tell me about Attack on Titan",
    "Recommend a thriller movie",
    "What is 1984 about?",
    "Something similar to Death Note, but less violent",
    "Show my watchlist",
    "Recommend something dark and mysterious",
]

CHATS_PATH = Path(__file__).resolve().parent / "data" / "chats.json"
MAX_CHATS = 50

SPOILER_LEVELS = {"Off": "off", "Light": "light", "Strict": "strict"}

# ---------- data ----------
@st.cache_data(show_spinner=False)
def get_titles():
    return load_titles()


titles, data_error = None, ""
try:
    titles = get_titles()
except FileNotFoundError:
    data_error = f"Dataset not found at `{DATASET_PATH}`. Ask Member 3 for titles.csv."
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

def ask_bot(message: str) -> str:
    """Call the chatbot and always return a displayable string."""
    if handle_message is None:
        return f"The chatbot module could not be loaded: `{IMPORT_ERROR}`"
    # history = everything before this message, as [{"role", "content"}, ...]
    history = [dict(m) for m in st.session_state.messages]
    try:
        level = SPOILER_LEVELS.get(st.session_state.get("spoiler_ui", "Off"), "off")
        answer = handle_message(message, history, spoiler_level=level)
    except Exception as exc:
        return (
            "Something went wrong while generating the answer "
            f"(`{type(exc).__name__}`). Check the AI/API settings and try again."
        )
    answer = (answer or "").strip()
    return answer or "I couldn't come up with an answer. Try rephrasing your question."


# ---------- sidebar ----------
with st.sidebar:
    st.button("➕ New chat", use_container_width=True, on_click=reset_chat)

    st.subheader("Recent chats")
    ordered = sorted(
        st.session_state.chats.items(),
        key=lambda kv: kv[1].get("updated", 0),
        reverse=True,
    )
    if not ordered:
        st.caption("No saved chats yet.")
    for cid, chat in ordered:
        col_open, col_del = st.columns([5, 1])
        col_open.button(
            chat.get("title", "Chat"),
            key=f"open_{cid}",
            use_container_width=True,
            type="primary" if cid == st.session_state.current_id else "secondary",
            on_click=open_chat,
            args=(cid,),
        )
        col_del.button("✕", key=f"del_{cid}", help="Delete chat", on_click=delete_chat, args=(cid,))

    st.divider()
    with st.expander("📚 My watchlist"):
        if "wl_goto" in st.session_state:
            st.session_state.wl_view = st.session_state.pop("wl_goto")
        view = st.radio(
            "List", wl.LISTS, format_func=wl.LIST_LABELS.get, key="wl_view",
            horizontal=True, label_visibility="collapsed",
        )
        for name in [view]:
            if True:
                items = wl.entries(name)
                items = wl.entries(name)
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
                    c_del.button("✕", key=f"wl_del_{k}_{e['status']}", help="Remove",
                                 on_click=wl_remove, args=(k,))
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
    st.header("Try asking")
    for i, example in enumerate(EXAMPLES):
        if st.button(example, key=f"ex{i}", use_container_width=True):
            st.session_state.pending = example
    st.selectbox(
        "Spoiler mode",
        list(SPOILER_LEVELS),
        key="spoiler_ui",
        help="Best effort. Not a guarantee.",
    )  
    with st.expander("Dataset used by the bot"):
        if titles is not None:
            st.caption(f"{len(titles)} titles")
            st.dataframe(pd.DataFrame(titles)[["title", "domain", "genre"]], hide_index=True)
        else:
            st.caption("Not loaded.")

# ---------- main ----------
st.title("YOMI")
st.markdown(
    '<p class="rv-sub">One chatbot for anime and manga, movies and series, and books.</p>',
    unsafe_allow_html=True,
)

if data_error:
    st.warning(data_error)
if USING_STUB:
    st.info("Running with a placeholder bot. Member 1's controller isn't connected yet.")

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

typed = st.chat_input("Ask about a title or request a recommendation")
user_text = typed if typed is not None else st.session_state.pending
st.session_state.pending = None

if user_text is not None:
    user_text = user_text.strip()
    if not user_text:
        st.toast("Type a question first.")
    else:
        with st.chat_message("user"):
            st.markdown(user_text)
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                t0 = time.time()
                reply = ask_bot(user_text)
            st.markdown(reply)
        # jump the watchlist view to the list the chat command just touched
        newest = wl.entries()
        if newest and newest[0].get("updated", 0) >= t0:
            st.session_state.wl_goto = newest[0]["list"]
        # Save after the call so `history` above excludes the current message.
        st.session_state.messages.append({"role": "user", "content": user_text})
        st.session_state.messages.append({"role": "assistant", "content": reply})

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