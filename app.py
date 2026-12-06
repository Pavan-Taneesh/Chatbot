"""ReelVerse - Streamlit chat UI (Member 2).

The UI only knows about `handle_message(message, history) -> str`.
Everything else (domain detection, search, AI) lives in chatbot/.
"""
import pandas as pd
import streamlit as st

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

st.set_page_config(page_title="ReelVerse", page_icon="🎞️", layout="centered")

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
    "Hi! Ask me about anime or manga, movies or series, or books and "
    "webnovels. I can also recommend something based on what you like."
)
EXAMPLES = [
    "Tell me about Attack on Titan",
    "Recommend a thriller movie",
    "What is 1984 about?",
    "Something similar to Death Note, but less violent",
    "Recommend something dark and mysterious",
]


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


# ---------- state ----------
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": GREETING}]
if "pending" not in st.session_state:
    st.session_state.pending = None


def reset_chat():
    st.session_state.messages = [{"role": "assistant", "content": GREETING}]
    st.session_state.pending = None


def ask_bot(message: str) -> str:
    """Call the chatbot and always return a displayable string."""
    if handle_message is None:
        return f"The chatbot module could not be loaded: `{IMPORT_ERROR}`"
    # history = everything before this message, as [{"role", "content"}, ...]
    history = [dict(m) for m in st.session_state.messages]
    try:
        answer = handle_message(message, history)
    except Exception as exc:
        return (
            "Something went wrong while generating the answer "
            f"(`{type(exc).__name__}`). Check the AI/API settings and try again."
        )
    answer = (answer or "").strip()
    return answer or "I couldn't come up with an answer. Try rephrasing your question."


# ---------- sidebar ----------
with st.sidebar:
    st.header("Try asking")
    for i, example in enumerate(EXAMPLES):
        if st.button(example, key=f"ex{i}", use_container_width=True):
            st.session_state.pending = example
    st.divider()
    if st.button("Clear chat", use_container_width=True):
        reset_chat()
        st.rerun()

    with st.expander("Dataset used by the bot"):
        if titles is not None:
            st.caption(f"{len(titles)} titles")
            st.dataframe(pd.DataFrame(titles)[["title", "domain", "genre"]], hide_index=True)
        else:
            st.caption("Not loaded.")

# ---------- main ----------
st.title("ReelVerse")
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
                reply = ask_bot(user_text)
            st.markdown(reply)
        # Save after the call so `history` above excludes the current message.
        st.session_state.messages.append({"role": "user", "content": user_text})
        st.session_state.messages.append({"role": "assistant", "content": reply})