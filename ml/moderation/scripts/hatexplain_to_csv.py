"""Convert HateXplain dataset.json to the project's CSV format.

Columns: id, source, split, text, flag
- split comes from post_id_divisions.json
- text = post_tokens joined with spaces
- flag = 1 if majority label is hatespeech/offensive, 0 if normal
- posts with no majority (three different labels) are dropped

Usage (from repo root):
  python ml/moderation/scripts/hatexplain_to_csv.py
"""
import csv
import json
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "HateXplain" / "Data"
OUT = ROOT / "data" / "processed" / "hatexplain.csv"

if len(sys.argv) > 1:
    DATA = Path(sys.argv[1])
if len(sys.argv) > 2:
    OUT = Path(sys.argv[2])

dataset = json.loads((DATA / "dataset.json").read_text(encoding="utf-8"))
divisions = json.loads((DATA / "post_id_divisions.json").read_text(encoding="utf-8"))
split_of = {pid: split for split, ids in divisions.items() for pid in ids}

rows, dropped = [], 0
for pid, post in dataset.items():
    labels = [a["label"] for a in post["annotators"]]
    label, count = Counter(labels).most_common(1)[0]
    if count < 2:
        dropped += 1
        continue
    rows.append({
        "id": f"hatexplain_{pid}",
        "source": "hatexplain",
        "split": split_of.get(pid, ""),
        "text": " ".join(post["post_tokens"]),
        "flag": 0 if label == "normal" else 1,
    })

OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["id", "source", "split", "text", "flag"], quoting=csv.QUOTE_ALL)
    w.writeheader()
    w.writerows(rows)

print(f"wrote {len(rows)} rows to {OUT} (dropped {dropped} with no majority)")
stats = Counter((r["split"], r["flag"]) for r in rows)
for s in ["train", "val", "test", ""]:
    a, fl = stats[(s, 0)], stats[(s, 1)]
    if a or fl:
        print(f"  {s or '(no split)'}: {a + fl} rows, approved {a}, flagged {fl}")
