"""Builds eval/data/test_set_154.csv: 2 messages per query type from the Banking77
TEST split (never used for training).

    python eval/build_test_set.py
    python eval/build_test_set.py --source path/to/test.csv   # use a downloaded copy
The file is already in the repo; the script refuses to overwrite it unless you pass --force.

Then a person checks every row by hand (Gunjan): read the text, decide whether
the label is right, and fill in the columns:
    checked        yes, once you have read it
    correct_label  only if the Banking77 label is wrong; otherwise leave empty
    notes          why (e.g. "could also be pending_transfer")
evaluate.py uses correct_label when it is filled in, and warns about unchecked rows.
"""

import argparse
import csv
import io
import random
import urllib.request
from collections import defaultdict
from pathlib import Path

URL = "https://raw.githubusercontent.com/PolyAI-LDN/task-specific-datasets/master/banking_data/test.csv"
OUT = Path(__file__).resolve().parent / "data" / "test_set_154.csv"
PER_LABEL = 2
SEED = 42


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", help="local copy of Banking77 test.csv (default: download)")
    parser.add_argument("--force", action="store_true", help="overwrite an existing test set")
    args = parser.parse_args()
    if OUT.exists() and not args.force:
        raise SystemExit(f"{OUT} already exists and may hold hand-checked rows. Use --force to overwrite it.")
    if args.source:
        raw = Path(args.source).read_text(encoding="utf-8")
    else:
        raw = urllib.request.urlopen(URL, timeout=30).read().decode("utf-8")
    by_label = defaultdict(list)
    for row in csv.DictReader(io.StringIO(raw)):
        by_label[row["category"]].append(row["text"].strip())

    rng = random.Random(SEED)
    rows = []
    for label in sorted(by_label):
        for text in rng.sample(by_label[label], PER_LABEL):
            rows.append({"id": len(rows) + 1, "text": text, "label": label,
                         "checked": "", "correct_label": "", "notes": ""})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} rows for {len(by_label)} labels to {OUT}")


if __name__ == "__main__":
    main()
