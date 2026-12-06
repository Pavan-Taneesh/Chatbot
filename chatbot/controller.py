from chatbot.dataset import find_named_title, load_titles, search_titles
from chatbot.domain_detector import detect_domain
from chatbot.response_generator import generate_response

_TITLES = None


def _get_titles() -> list[dict]:
    global _TITLES
    if _TITLES is None:
        _TITLES = load_titles()
    return _TITLES


def handle_message(message: str, history: list[dict]) -> str:
    """
    Main entry point. UI calls only this.

    message: latest user text
    history: previous turns, list of {"role": "user" | "assistant", "content": str}
    returns: assistant reply as plain string
    """
    message = (message or "").strip()
    if not message:
        return "Please type a question."

    history = history or []

    try:
        titles = _get_titles()
        hint = detect_domain(message, [])  # message only, no history
        named = find_named_title(message, titles, hint)
        domain = named["domain"] if named else detect_domain(message, history)
        records = search_titles(message, domain, titles)
        return generate_response(message, domain, records, history)
    except Exception as e:
        print(f"[controller] error: {e}")
        return "Sorry, something went wrong. Please try again."