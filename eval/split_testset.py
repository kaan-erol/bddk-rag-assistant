"""Split the test set into dev and test, once.

Picks TEST_PER_TYPE questions of each type at random (fixed seed, so the split
can be reproduced) and writes a `split` column ("dev" / "test") into
eval/testset.csv. Refuses to run again once the column is filled, so the split
cannot change by accident after experiments start.
"""

import csv
import random
from pathlib import Path

TESTSET_PATH = Path("eval/testset.csv")
SEED = 42
TEST_PER_TYPE = {"A": 5, "B": 5, "C": 5, "D": 5, "E": 3}  # 23 of 70 questions


def main():
    with open(TESTSET_PATH, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)

    if "split" in fields and any(row["split"] for row in rows):
        raise SystemExit("testset.csv is already split; refusing to split again.")

    rng = random.Random(SEED)
    test_ids = set()
    for question_type, count in TEST_PER_TYPE.items():
        ids = sorted(row["id"] for row in rows if row["type"] == question_type)
        test_ids.update(rng.sample(ids, count))

    if "split" not in fields:
        fields.insert(fields.index("type") + 1, "split")
    for row in rows:
        row["split"] = "test" if row["id"] in test_ids else "dev"

    with open(TESTSET_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    print(f"dev: {len(rows) - len(test_ids)}, test: {len(test_ids)}")
    print("test ids:", " ".join(sorted(test_ids)))


if __name__ == "__main__":
    main()
