"""Rebuild the public train/test samples with stricter approval rules (Dec 7, 2026).

Why: the original samples approved rows that would never pass on Neddit (slurs in
HateXplain "normal" posts, sniping in Civil Comments, Wikipedia noise in Jigsaw).

Rules
- No approved row may hit the bad-words regex (data/processed/regex/LDNOOBW_en_zh_es_fr.csv)
  or the extra slur/profanity list below.
- Rows with Wikipedia noise (IPs, timestamps, templates, block warnings) are dropped.
- Rows under 3 or over 250 words are dropped.
- Approved (flag 0) needs a clean source label:
    Civil Comments: toxicity and every subtype score are exactly 0.
    Jigsaw: none of the six toxicity labels.
    HateXplain: none. Even posts all 3 annotators called "normal" are mostly about race,
      rape, religion and slurs (the data was collected around hate speech), so they would
      be flagged on Neddit. HateXplain only contributes flagged rows.
- Approved rows also may not contain insult words (idiot, stupid, liar, lame, ...) or
  Wikipedia boilerplate (file/image notices, deletion and upload messages).
- Flagged (flag 1): Civil toxicity >= 0.5, any Jigsaw label, HateXplain majority
  hate/offensive.
- HateXplain <user> and <number> placeholders are removed.
- Jigsaw and Civil Comments samples lean strict: 45% approved / 55% flagged, same total
  size per file as before. HateXplain keeps the same number of flagged rows (198 train,
  22 test) and no approved rows.
- The previous samples are in git history (commit "add original public data samples").

Usage (from repo root): python ml/moderation/scripts/strict_public_samples.py [jigsaw] [civil-comments] [hatexplain]
(no arguments = all three)
"""
import csv
import json
import random
import re
from collections import Counter
from pathlib import Path

csv.field_size_limit(10**9)
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
FIELDS = ["id", "source", "split", "text", "flag"]
SEED = 42
APPROVED_SHARE = 0.45
SIZES = {  # total rows per sample file, unchanged from the first version
    "jigsaw": {"train": 810, "test": 90},
    "civil-comments": {"train": 630, "test": 70},
    "hatexplain": {"train": 360, "test": 40},
}

words = [w.strip() for w in (PROC / "regex" / "LDNOOBW_en_zh_es_fr.csv").read_text(encoding="utf-8").splitlines() if w.strip()]
BAD = re.compile(r"(?<!\w)(" + "|".join(sorted((re.escape(w) for w in words), key=len, reverse=True)) + r")(?!\w)", re.I)
EXTRA = re.compile(
    r"\b(fuck\w*|fuk\w*|f\*+k\w*|shit\w*|bitch\w*|hoes?|asshole\w*|cunt\w*|whore\w*|pussy|dick\w*|damn\w*|hell|crap\w*|wtf|stfu|"
    r"nigg\w*|faggot\w*|fags?|kikes?|spics?|gooks?|retard\w*|trann\w*|dykes?|moslems?|ragheads?|towelheads?|beaners?|wetbacks?|chinks?|"
    r"sheboons?|jewtube|heebs?|ghetto|redneck\w*|cracker|honky)\b", re.I)
NOISE = re.compile(
    r"(\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b|\(UTC\)|\{\{|\}\}|\[\[|\]\]|==|\bWP:|\bUser talk:|~~~~|"
    r"you (will|may) be blocked|blocked from editing|\|\|)", re.I)


INSULT = re.compile(r"\b(idiot\w*|stupid\w*|moron\w*|dumb\w*|loser\w*|liar\w*|lying|troll\w*|ignorant|hypocrit\w*|pathetic|lame|af|lmao|lol|"
                    r"shut up|get a life|clown\w*|imbecile\w*|nazi\w*|racist\w*|bigot\w*|disgusting|scum)\b", re.I)
WIKI = re.compile(r"(\bFile:|\bImage:|\bWikipedia:|\bTemplate:|\bCategory:|listed for deletion|speedy deletion|"
                  r"Thanks for uploading|Welcome to Wikipedia|fair use|copyright status|license tag)", re.I)


def clean(t):
    return " ".join((t or "").split())


def bad(t):
    return bool(BAD.search(t) or EXTRA.search(t))


def ok_len(t):
    return 3 <= len(t.split()) <= 250


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def civil():
    """Read the big Civil Comments CSVs in chunks so memory stays low.
    Only a seeded 3% of the clean (all-zero) rows are kept as candidates; that is still
    tens of thousands, far more than the sample needs."""
    import pandas as pd
    cols = ["text", "toxicity", "severe_toxicity", "obscene", "threat", "insult", "identity_attack", "sexual_explicit"]
    keep = random.Random(SEED)
    pools = {s: {0: [], 1: []} for s in ("train", "test")}
    for raw, split in [("train", "train"), ("validation", "train"), ("test", "test")]:
        start = 0
        for df in pd.read_csv(RAW / "Civil-Comments" / f"{raw}.csv", usecols=cols, chunksize=100_000):
            df[cols[1:]] = df[cols[1:]].fillna(0)
            idx = range(start, start + len(df))
            start += len(df)
            zero = (df[cols[1:]] == 0).all(axis=1).tolist()
            tox = df["toxicity"].tolist()
            for i, text, z, t0 in zip(idx, df["text"].tolist(), zero, tox):
                if t0 >= 0.5:
                    flag = 1
                elif z and keep.random() < 0.03:
                    flag = 0
                else:
                    continue
                t = clean(text if isinstance(text, str) else "")
                if ok_len(t):
                    pools[split][flag].append({"id": f"civil-comments_{raw}_{i}", "text": t})
    return pools


def jigsaw():
    pools = {s: {0: [], 1: []} for s in ("train", "test")}
    for split in ("train", "test"):
        for r in read(PROC / split / f"jigsaw_{split}-full.csv"):
            t = clean(r["text"])
            if not ok_len(t):
                continue
            flag = 1 if r["flag"] == "1" else 0
            pools[split][flag].append({"id": r["id"], "text": t})
    return pools


def hatexplain():
    data = RAW / "HateXplain" / "Data"
    dataset = json.loads((data / "dataset.json").read_text(encoding="utf-8"))
    div = json.loads((data / "post_id_divisions.json").read_text(encoding="utf-8"))
    split_of = {pid: ("test" if s == "test" else "train") for s, ids in div.items() for pid in ids}
    pools = {s: {0: [], 1: []} for s in ("train", "test")}
    for pid, post in dataset.items():
        if pid not in split_of:
            continue
        t = " ".join(tok for tok in post["post_tokens"] if tok not in ("<user>", "<number>"))
        t = clean(t)
        if not ok_len(t):
            continue
        labels = [a["label"] for a in post["annotators"]]
        targets = {x for a in post["annotators"] for x in a["target"]}
        label, count = Counter(labels).most_common(1)[0]
        if count >= 2 and label != "normal":
            flag = 1
        elif labels.count("normal") == len(labels) and targets <= {"None"}:
            flag = 0
        else:
            continue
        pools[split_of[pid]][flag].append({"id": f"hatexplain_{pid}", "text": t})
    return pools


def write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, quoting=csv.QUOTE_ALL)
        w.writeheader()
        w.writerows(rows)


def pick(rng, pool, n, keep):
    """Shuffle the pool and take the first n rows that pass keep(text)."""
    if n == 0:
        return []
    pool = pool[:]
    rng.shuffle(pool)
    out = []
    for r in pool:
        if keep(r["text"]):
            out.append(r)
            if len(out) == n:
                return out
    raise SystemExit(f"only {len(out)} rows passed, needed {n}")


import sys
SOURCES = [("jigsaw", jigsaw), ("civil-comments", civil), ("hatexplain", hatexplain)]
only = set(sys.argv[1:])
for name, build in SOURCES:
    if only and name not in only:
        continue
    pools = build()
    for split in ("train", "test"):
        out = PROC / split / f"{name}_{split}.csv"
        total = SIZES[name][split]
        if name == "hatexplain":
            n0, n1 = 0, total - round(total * APPROVED_SHARE)
        else:
            n0 = round(total * APPROVED_SHARE)
            n1 = total - n0
        rng = random.Random(SEED)
        rows = [dict(r, flag=0) for r in pick(rng, pools[split][0], n0, lambda t: not bad(t) and not NOISE.search(t) and not INSULT.search(t) and not WIKI.search(t))]
        rows += [dict(r, flag=1) for r in pick(rng, pools[split][1], n1, lambda t: not NOISE.search(t))]
        rng.shuffle(rows)
        rows = [{"id": r["id"], "source": name, "split": split, "text": r["text"], "flag": r["flag"]} for r in rows]
        write(out, rows)
        print(f"{name} {split}: pool approved {len(pools[split][0])}, flagged {len(pools[split][1])} -> wrote {n0}/{n1}")
