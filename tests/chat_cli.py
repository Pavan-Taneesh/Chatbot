import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chatbot.controller import handle_message

history = []
print("Chat test. Type 'quit' to exit.\n")

while True:
    msg = input("You: ").strip()
    if msg.lower() in {"quit", "exit"}:
        break
    reply = handle_message(msg, history)
    print(f"\nBot: {reply}\n")
    history.append({"role": "user", "content": msg})
    history.append({"role": "assistant", "content": reply})