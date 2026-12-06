def handle_message(message: str, history: list[dict]) -> str:
    """
    Main entry point. UI calls only this.

    message: latest user text
    history: list of {"role": "user" | "assistant", "content": str}
    returns: assistant reply as plain string
    """
    message = (message or "").strip()
    if not message:
        return "Please type a question."

    return f"[stub] You said: {message}"