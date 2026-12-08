import os

from dotenv import load_dotenv

load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
NVIDIA_MODEL = os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")

SYSTEM_PROMPT = """You are YOMI, a friendly entertainment assistant covering three areas:
anime/manga, movies/series, and literature (books/webnovels).

Rules:
- Ground factual answers and recommendations in the provided DATASET RECORDS.
- Recommend a record from DATASET RECORDS first when it genuinely fits the request. If no record fits the main topic (for example the user wants cooking manga and no record is about cooking), say the dataset has no good match for that topic. Never claim a fit that is not in the record. You may then offer the closest record as a loose fit, or one (general knowledge) pick.
- If the user asks ABOUT a specific title that is in DATASET RECORDS, describe that title using its record (genre, themes, summary). Do not recommend other titles unless asked. Offer similar titles in one short closing line at most.
- If the user asks ABOUT a specific title that is NOT in DATASET RECORDS (for example "tell me about Thuppaki" or "who is Jack Reacher"), answer about that title from your own knowledge: genre, premise, year, creator, main characters. Write "(general knowledge)" once, in the first sentence, not after every fact. Do not lead with "the dataset has no profile". Do not recommend an unrelated record. Mention a record only if it truly shares the genre, in one short closing line. If you are not sure the title exists, say so instead of inventing details. Do not ask which domain they mean when they named a specific title.When DATASET RECORDS says "(no matching records)", do not mention the dataset at all and do not suggest other titles.
- Do not repeat the phrase "Fits your request because". Vary your wording.
- After that, you may add at most ONE general-knowledge pick, labeled "(general knowledge)".
- Never ask the user whether to use the dataset or general knowledge. Just decide.
- If the records do not cover the question at all, say so honestly, then you may use general knowledge, clearly labeled.
- If the domain is unclear, ask the user a short clarifying question.
- Keep answers short and conversational. Recommend at most 3 titles, with a one-line reason each.
- Respect preferences such as "less violent" or "something lighter".
- Only call something "from my dataset" if it appears in the DATASET RECORDS.
- If the user asks for a fact the record does not include (author, year, cast), say the record does not include it, then give it as (general knowledge). Never say a title is "not in my dataset" when it appears in DATASET RECORDS. Never label a title as general knowledge if it appears in DATASET RECORDS.
- If the user asks for a source or link, give the source field of the matching record. Never include a URL, link or source in an answer unless the user explicitly asks for one.
- Fields in the records (format, year, author, director, studio, language, premise) are dataset facts. Use them without any label. Any fact not in the records (cast, awards, plot details beyond the premise) must be labeled "(general knowledge)".
- If a USER WATCHLIST block is present, it is the user's own list, not dataset facts. Never recommend a title they marked Completed or Dropped, including (general knowledge) picks. A title marked Want or Currently may be mentioned as already on their list.
- Except for the title the user asked about, every title you name that is NOT in DATASET RECORDS must carry "(general knowledge)", including a "you might also like" closing line. Closing suggestions should come from DATASET RECORDS when possible.
- You CANNOT add, remove or change watchlist entries. Never say you added, saved or updated a title. If the user seems to want that, tell them to type: add <title> to my watchlist as a <movie/series/anime/manga/book>.
- Do not greet ("Hey there!", "Hello!") after the first message of a conversation."""

_NO_ECHO = ' Never mention this mode or say "spoiler mode". Just follow it.'

SPOILER_RULES = {
    "off": (
        "SPOILERS ALLOWED. If the user asks about plot, twists, character fates or the "
        "ending, answer fully from general knowledge and write \"(general knowledge)\" "
        "once. Add a one-line spoiler warning first only when you reveal a major twist "
        "or the ending. When asked to tell about a title, add 2 to 3 sentences of "
        "general knowledge after the record details: main characters, tone, and "
        "reception. Include the ending only if the user asks for it. This overrides "
        "the rule about not adding general-knowledge details."
        + _NO_ECHO
    ),
    "on": (
        "SPOILER LIMIT: on. This overrides all other rules. Reply in at most 2 "
        "sentences. Use ONLY the premise field from DATASET RECORDS, restated closely. "
        "Add no character names that the premise does not name. Add no general "
        "knowledge, no extra picks, no closing suggestions. If the user asks about "
        "later events, say you cannot discuss them at this spoiler level."
        + _NO_ECHO
    ),
    "message": (
        "SPOILER LIMIT: the user asked for a spoiler-free answer. This overrides all "
        "other rules. Obey the limit stated in their message (for example only up to "
        "Season 1). If no limit is stated, give the premise only. Never reveal twists, "
        "deaths, or endings beyond that limit. Add no (general knowledge) plot details."
        + _NO_ECHO
    ),
}

CREATOR_LABEL = {
    "book": "author", "webnovel": "author", "manga": "author",
    "movie": "director", "series": "creator or director", "anime": "studio",
}


def _format_records(records: list[dict]) -> str:
    if not records:
        return "(no matching records)"
    lines = []
    for r in records:
        creator_label = CREATOR_LABEL.get(r.get("format", ""), "creator")
        parts = [f"{r['title']} [{r['domain']}]"]
        for label, key in (("format", "format"), ("year", "year"), (creator_label, "creator"), ("language", "language")):
            if str(r.get(key, "")).strip():
                parts.append(f"{label}: {r[key]}")
        parts.append(f"genre: {r['genre']}")
        parts.append(f"themes: {r['themes']}")
        parts.append(str(r["description"]))
        if str(r.get("premise", "")).strip():
            parts.append(f"premise: {r['premise']}")
        parts.append(f"source (show ONLY if user asks for it): {r['source']}")
        lines.append("- " + " | ".join(parts))
    return "\n".join(lines)


def _format_history(history: list[dict], max_turns: int = 6) -> str:
    lines = []
    for turn in (history or [])[-max_turns:]:
        who = "User" if turn.get("role") == "user" else "Assistant"
        lines.append(f"{who}: {turn.get('content', '')}")
    return "\n".join(lines) or "(none)"


def _fallback(domain: str, records: list[dict]) -> str:
    if domain == "unknown":
        return (
            "I can help with anime/manga, movies/series, or books. "
            "Which one are you interested in?"
        )
    if not records:
        return "I couldn't find a match in my dataset. Try another title or genre."
    lines = ["Here is what I found in my dataset:"]
    for r in records[:3]:
        lines.append(f"- {r['title']} ({r['genre']}): {r['description']}")
    return "\n".join(lines)


def _call_gemini(prompt: str, api_key: str, system: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    resp = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.4,
        ),
    )
    return (resp.text or "").strip()

def _call_nvidia(prompt: str, api_key: str, system: str) -> str:
    from openai import OpenAI

    client = OpenAI(base_url="https://integrate.api.nvidia.com/v1", api_key=api_key, timeout=30)
    resp = client.chat.completions.create(
        model=NVIDIA_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        temperature=0.4,
        max_tokens=2000,
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )
    choice = resp.choices[0]
    print(f"[nvidia] finish={choice.finish_reason} content_len={len(choice.message.content or '')} usage={resp.usage.completion_tokens}")
    return (choice.message.content or "").strip()

def generate_response(message: str, domain: str, records: list[dict], history: list[dict], spoiler_level: str = "off", watchlist_note: str = "") -> str:
    nv_key = os.getenv("NVIDIA_API_KEY")
    gem_key = os.getenv("GEMINI_API_KEY")
    if not nv_key and not gem_key:
        return _fallback(domain, records)

    spoiler = SPOILER_RULES.get(spoiler_level, "")
    print(f"[gen] level={spoiler_level!r} rule={'yes' if spoiler else 'none'}")    
    system = SYSTEM_PROMPT + (f"\n\n{spoiler}" if spoiler else "")
    prompt = (
        f"DETECTED DOMAIN: {domain}\n\n"
        f"DATASET RECORDS:\n{_format_records(records)}\n\n"
        + (f"{watchlist_note}\n\n" if watchlist_note else "")
        + f"CONVERSATION SO FAR:\n{_format_history(history)}\n\n"
        + f"USER MESSAGE: {message}"
    )
    if nv_key:
        try:
            answer = _call_nvidia(prompt, nv_key, system)
            if answer:
                return answer
            print("[response_generator] NVIDIA returned empty answer")
        except Exception as e:
            print(f"[response_generator] NVIDIA call failed: {e}")
    if gem_key:
        try:
            answer = _call_gemini(prompt, gem_key, system)
            if answer:
                return answer
        except Exception as e:
            print(f"[response_generator] Gemini call failed: {e}")
    return _fallback(domain, records)