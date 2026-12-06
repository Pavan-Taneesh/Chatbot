import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chatbot.domain_detector import detect_domain

CASES = [
    ("suggest a good anime", "anime_manga"),
    ("what is the manga One Piece about", "anime_manga"),
    ("recommend a light novel", "literature"),
    ("best movie about dreams", "movies_series"),
    ("any good tv show like Breaking Bad", "movies_series"),
    ("who wrote 1984", "literature"),
    ("is there an anime movie about dreams", "unknown"),
    ("hello", "unknown"),
]

passed = 0
for msg, expected in CASES:
    got = detect_domain(msg, [])
    ok = got == expected
    passed += ok
    print(f"{'PASS' if ok else 'FAIL'} | {msg!r} -> {got} (expected {expected})")

print(f"\n{passed}/{len(CASES)} passed")