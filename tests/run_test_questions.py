import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chatbot.controller import handle_message
from chatbot.dataset import find_named_title, load_titles
from chatbot.domain_detector import detect_domain

QUESTIONS = [
    ("anime_manga", "Recommend an anime about teamwork and sports."),
    ("anime_manga", "What is Death Note about?"),
    ("anime_manga", "Suggest a psychological thriller anime."),
    ("anime_manga", "Recommend a manga/anime about friendship and perseverance."),
    ("movies_series", "Suggest a science-fiction film about time."),
    ("movies_series", "What is The Prestige about?"),
    ("movies_series", "Recommend a family-friendly animated movie."),
    ("movies_series", "Suggest a mystery series with a detective."),
    ("literature", "Recommend a classic romance novel."),
    ("literature", "What are the themes of 1984?"),
    ("literature", "Suggest a fantasy book about courage and friendship."),
    ("literature", "Recommend a dystopian novel."),
    ("ambiguous", "Tell me about The Lord of the Rings."),
    ("ambiguous", "Recommend something about love and loss."),
    ("ambiguous", "I want a mystery story."),
    ("literature", "Is The Silent Patient an anime?"),
    ("not_in_dataset", "Tell me about a title that surely does not exist: Zorblax Chronicles."),
    ("source", "What is the source for Death Note?"),
    ("preference", "Recommend something similar but less violent."),
    ("empty", ""),
]

titles = load_titles()
lines = ["# Test results", "", "| # | Expected | Detected | Verdict (fill) |", "|---|---|---|---|"]
details = []

for i, (expected, q) in enumerate(QUESTIONS, 1):
    named = find_named_title(q, titles)
    detected = named["domain"] if named else detect_domain(q, [])
    reply = handle_message(q, [])
    lines.append(f"| {i} | {expected} | {detected} |  |")
    details.append(f"\n## {i}. {q or '(empty)'}\nExpected: {expected} | Detected: {detected}\n\n{reply}\n")
    print(f"{i}/{len(QUESTIONS)} done")
    time.sleep(5)  # 12 requests per minute, under the 15 limit

out = Path(__file__).parent / "results.md"
out.write_text("\n".join(lines) + "\n" + "".join(details), encoding="utf-8")
print(f"Saved {out}")