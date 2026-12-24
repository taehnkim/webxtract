"""Apply the frozen personal byline audit only to the designated split."""

import csv
import json
import sys
from pathlib import Path

PATH = Path(__file__).with_name("manifests") / "bylines.tsv"


def labels(split):
    result = {}
    with PATH.open(encoding="utf8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["split"] != split:
                continue
            status = row["status"]
            if row["id"] in result or status not in ("named", "unsigned", "unknown"):
                raise ValueError("Duplicate or invalid review")
            if (status == "named") != bool(row["authors"]):
                raise ValueError("Invalid byline status")
            result[row["id"]] = row
    return result


def apply(row, reviews):
    if row["lang"] not in ("zh", "ja", "ko") or row.get("source") == "body":
        return row
    label = reviews[row["id"]]
    if any(row[k] != label[k] for k in ("lang", "site", "url")):
        raise ValueError(f"Review does not match {row['id']}")
    return {
        **row,
        "author": label["authors"].split("|") if label["authors"] else [],
        "review": label["status"],
    }


def training_data(corpus):
    # Restrict training to the audited split even if a mixed file is passed.
    train = labels("train")
    held = {r["site"] for split in ("dev", "locked") for r in labels(split).values()}
    seen = set()
    with open(corpus, encoding="utf8") as f:
        for row in map(json.loads, f):
            if row["id"] not in train:
                continue
            if row["site"] in held or row["id"] in seen:
                raise ValueError("Overlapping publisher or duplicate training ID")
            seen.add(row["id"])
            row = apply(row, train)
            if row["review"] != "unknown":
                yield {**row, "split": "train"}
    if seen != train.keys():
        raise ValueError("Incomplete training corpus")


if __name__ == "__main__":
    for row in training_data(sys.argv[1]):
        print(json.dumps(row, ensure_ascii=False))
