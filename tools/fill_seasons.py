"""Copy series-level data from the base show to its "Season N" rows. No API calls."""
import re
from pathlib import Path

import pandas as pd

PATH = Path(__file__).resolve().parent.parent / "data" / "dataset_v3.xlsx"
COPY = ["format", "creator", "language", "premise", "source_url"]  # not year: it is season specific

d = pd.read_excel(PATH).astype(object).fillna("")
base_rows = {
    str(r["title"]).strip().lower(): i
    for i, r in d.iterrows()
    if r["domain"] == "movies_series" and str(r["source_url"]).startswith("http")
}

filled = 0
for i, r in d.iterrows():
    if r["domain"] != "movies_series" or str(r["source_url"]).startswith("http"):
        continue
    m = re.match(r"^(.*?)\s+Season\s+\d+$", str(r["title"]).strip(), flags=re.IGNORECASE)
    if not m:
        continue
    j = base_rows.get(m.group(1).strip().lower())
    if j is None:
        continue
    for col in COPY:
        if str(d.at[i, col]).strip() == "":
            d.at[i, col] = d.at[j, col]
    d.at[i, "match_note"] = f"copied from base show: {d.at[j, 'title']}"
    d.at[i, "check"] = "ok"
    filled += 1
    print("filled:", r["title"], "<-", d.at[j, "title"])

d.to_excel(PATH, index=False)
print(filled, "season rows filled")