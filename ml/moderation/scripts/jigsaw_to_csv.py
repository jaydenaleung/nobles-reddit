"""Convert the Jigsaw Toxic Comment data to the project's CSV format.

Columns: id, source, split, text, flag
- flag = 1 if any of toxic, severe_toxic, obscene, threat, insult, identity_hate is 1
- train.csv gets a seeded 80/10/10 train/val/test split
- if test.csv + test_labels.csv exist, labeled rows (not -1) are added with split "test"

Usage (from repo root):
  python ml/moderation/scripts/jigsaw_to_csv.py [input_dir] [output_csv]
Default input_dir: ml/moderation/data/raw/Jigsaw-Toxic-Comment. Files may sit
directly in it or in train/ and test/ subfolders.
"""
import csv
import random
import sys
from collections import Counter
from pathlib import Path

csv.field_size_limit(10**8)
ROOT = Path(__file__).resolve().parents[1]
LABELS = ["toxic", "severe_toxic", "obscene", "threat", "insult", "identity_hate"]
SEED = 42

IN = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "raw" / "Jigsaw-Toxic-Comment"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "processed" / "jigsaw.csv"


def find(name):
    for p in (IN / name, IN / "train" / name, IN / "test" / name):
        if p.exists():
            return p
    return None


if find("train.csv") is None:
    sys.exit(f"train.csv not found under {IN}")


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def clean(text):
    return " ".join(text.split())


rows = []
train = read(find("train.csv"))
rng = random.Random(SEED)
rng.shuffle(train)
n = len(train)
for i, r in enumerate(train):
    split = "train" if i < 0.8 * n else "val" if i < 0.9 * n else "test"
    rows.append({
        "id": f"jigsaw_{r['id']}",
        "source": "jigsaw",
        "split": split,
        "text": clean(r["comment_text"]),
        "flag": int(any(int(r[l]) == 1 for l in LABELS)),
    })

if find("test.csv") and find("test_labels.csv"):
    labels = {r["id"]: r for r in read(find("test_labels.csv"))}
    for r in read(find("test.csv")):
        lab = labels.get(r["id"])
        if lab is None or int(lab["toxic"]) == -1:
            continue
        rows.append({
            "id": f"jigsaw_{r['id']}",
            "source": "jigsaw",
            "split": "test",
            "text": clean(r["comment_text"]),
            "flag": int(any(int(lab[l]) == 1 for l in LABELS)),
        })

rows = [r for r in rows if r["text"]]
OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["id", "source", "split", "text", "flag"], quoting=csv.QUOTE_ALL)
    w.writeheader()
    w.writerows(rows)

print(f"read from {IN}; wrote {len(rows)} rows to {OUT}")
stats = Counter((r["split"], r["flag"]) for r in rows)
for s in ["train", "val", "test"]:
    a, fl = stats[(s, 0)], stats[(s, 1)]
    print(f"  {s}: {a + fl} rows, approved {a}, flagged {fl}")
