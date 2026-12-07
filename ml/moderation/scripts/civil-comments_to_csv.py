"""Download Civil Comments and convert it to the project's CSV format.

Steps
1. If ml/moderation/data/raw/Civil-Comments/{train,validation,test}.csv are missing,
   download google/civil_comments from Hugging Face (needs: pip install datasets)
   and save them there.
2. Label: toxicity >= 0.5 -> flag 1, toxicity < 0.2 -> flag 0, middle dropped.
3. validation is folded into train; the official test split stays test.
4. Writes data/processed/train/civil-comments_train-full.csv and test/civil-comments_test-full.csv,
   then 50/50 samples (seed 42): civil-comments_train.csv 630 (315/315), civil-comments_test.csv 70 (35/35).

Usage (from repo root):
  pip install datasets
  python ml/moderation/scripts/civil-comments_to_csv.py
"""
import csv
import random
from pathlib import Path

csv.field_size_limit(10**9)
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "Civil-Comments"
PROC = ROOT / "data" / "processed"
FIELDS = ["id", "source", "split", "text", "flag"]
SEED = 42
SAMPLE = {"train": 315, "test": 35}  # per class


def download():
    from datasets import load_dataset
    RAW.mkdir(parents=True, exist_ok=True)
    ds = load_dataset("google/civil_comments")
    for split in ["train", "validation", "test"]:
        out = RAW / f"{split}.csv"
        print(f"saving {out}")
        ds[split].to_csv(str(out), index=False)


def clean(text):
    return " ".join((text or "").split())


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, quoting=csv.QUOTE_ALL)
        w.writeheader()
        w.writerows(rows)


def summary(name, rows):
    fl = sum(r["flag"] == 1 for r in rows)
    print(f"  {name}: {len(rows)} rows, approved {len(rows) - fl}, flagged {fl}")


if not all((RAW / f"{s}.csv").exists() for s in ["train", "validation", "test"]):
    download()

full = {"train": [], "test": []}
dropped = 0
for raw_split, split in [("train", "train"), ("validation", "train"), ("test", "test")]:
    with (RAW / f"{raw_split}.csv").open(encoding="utf-8", newline="") as f:
        for i, r in enumerate(csv.DictReader(f)):
            tox = float(r["toxicity"])
            text = clean(r["text"])
            if not text or 0.2 <= tox < 0.5:
                dropped += 1
                continue
            full[split].append({
                "id": f"civil-comments_{raw_split}_{i}",
                "source": "civil-comments",
                "split": split,
                "text": text,
                "flag": 1 if tox >= 0.5 else 0,
            })

print(f"dropped {dropped} rows (middle toxicity or empty)")
for split, rows in full.items():
    write(PROC / split / f"civil-comments_{split}-full.csv", rows)
    summary(f"civil-comments_{split}-full", rows)

    rng = random.Random(SEED)
    k = SAMPLE[split]
    a = [r for r in rows if r["flag"] == 0]
    fl = [r for r in rows if r["flag"] == 1]
    sample = rng.sample(a, k) + rng.sample(fl, k)
    rng.shuffle(sample)
    write(PROC / split / f"civil-comments_{split}.csv", sample)
    summary(f"civil-comments_{split}", sample)
