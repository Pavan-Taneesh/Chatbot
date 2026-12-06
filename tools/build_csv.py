"""Turn data/dataset_v3.xlsx into data/titles.csv for the bot."""
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "dataset_v3.xlsx"
OUT = ROOT / "data" / "titles.csv"

d = pd.read_excel(SRC).astype(object).fillna("")


def clean_year(v) -> str:
    m = re.match(r"^(\d{4})", str(v).strip())
    return m.group(1) if m else ""


d["year"] = d["year"].map(clean_year)
# real page link when we have one, else keep the old search link
d["source"] = [u if str(u).startswith("http") else s for u, s in zip(d["source_url"], d["source"])]
# sensible defaults where the API gave nothing
d.loc[(d["format"] == "") & (d["domain"] == "anime_manga"), "format"] = "anime"
d.loc[(d["format"] == "") & (d["domain"] == "literature"), "format"] = "book"

cols = ["title", "domain", "format", "genre", "year", "creator", "language",
        "premise", "description", "themes", "source"]
d[cols].to_csv(OUT, index=False, encoding="utf-8")
print(d.shape, "->", OUT)
print(d["format"].value_counts().to_dict())
print("with premise:", (d["premise"] != "").sum(), "| with year:", (d["year"] != "").sum())