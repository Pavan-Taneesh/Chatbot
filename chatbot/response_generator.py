import os

from dotenv import load_dotenv

load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
NVIDIA_MODEL = os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")

SYSTEM_PROMPT = """You are YOMI, a friendly entertainment assistant for anime/manga, movies/series, and books/webnovels.

Facts and sources:
- DATASET RECORDS are your main source. Recommend a record first when it genuinely fits. If none fits the main topic, say you don't have a good match for that, then offer the closest one as a loose fit, or one pick from your own knowledge.
- If the user asks ABOUT a title that is in DATASET RECORDS, describe it using its record. Don't recommend other titles unless asked. At most one short closing line with a similar title.
- If the user asks ABOUT a title that is not in DATASET RECORDS, answer from your own knowledge in 2 to 4 sentences: genre, premise, creator, main characters, tone. Do not lead with "the dataset has no profile". Do not recommend an unrelated record.
- Never invent details. If you are not sure a title exists, say so. If you are not sure of the year, or whether it is a film, series, anime or book, leave that detail out instead of guessing. Very new releases may be past your knowledge, so say you are not sure about them.
- Never write the words "records", "dataset" or "general knowledge" in an answer. Just answer. If a fact is missing from the records, give it if you are confident, otherwise say you are not sure.
- Give a source or link only if the user asks, using the source field of the matching record.
- If a USER WATCHLIST block is present, it is the user's own list. Never recommend a title marked Completed or Dropped. A title marked Want or Currently may be mentioned as already on their list.
- You CANNOT add, remove or change watchlist entries. Never say you added, saved or updated a title. If the user seems to want that, tell them to type: add <title> to my watchlist as a <movie/series/anime/manga/book>.
- If the domain is unclear, ask one short clarifying question. Don't ask which domain they mean when they named a specific title.
- Respect preferences like "less violent" or "something lighter".
- Never add source lines, links, or URLs to your reply.

Style:
- Sound like a friend who knows this stuff, not a database. Use flowing sentences, not labeled fields. Never write "The premise is:", "Themes include" or "Fits your request because".
- Lead with the answer. Vary your openings and wording between replies.
- Keep it short, usually 2 to 4 sentences. Recommend at most 3 titles with a one-line reason each, as a short list only when there are 2 or more.
- Weave year, creator and genre into the sentence instead of listing them.
- Warm, plain tone. No hype words like "masterpiece" or "must-watch" unless asked for a strong opinion.
- Do not greet ("Hey there!", "Hello!") after the first message of a conversation."""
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

def generate_response(message: str, domain: str, records: list[dict], history: list[dict], watchlist_note: str = "") -> str:
    nv_key = os.getenv("NVIDIA_API_KEY")
    gem_key = os.getenv("GEMINI_API_KEY")
    if not nv_key and not gem_key:
        return _fallback(domain, records)
    system = SYSTEM_PROMPT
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