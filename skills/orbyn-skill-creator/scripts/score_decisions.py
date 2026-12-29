"""Compare two offline decision exports without printing private answers."""
import argparse
import csv
import json
from pathlib import Path
import re


def load(path, labels):
    result = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for number, row in enumerate(csv.reader(stream, strict=True), 1):
            if (len(row) != 2 or not re.fullmatch(r"[A-Za-z0-9_-]+", row[0])
                    or row[0] in result or row[1] not in labels):
                raise ValueError(f"invalid or duplicate record at row {number}")
            result[row[0]] = row[1]
    if not result:
        raise ValueError("empty decision file")
    return result


def score(key_path, predictions_path):
    if key_path.samefile(predictions_path):
        raise ValueError("use separate files")
    labels = {"build", "reject", "defer"}
    key = load(key_path, labels)
    predictions = load(predictions_path, labels | {"abstain"})
    if key.keys() != predictions.keys():
        raise ValueError("case IDs differ")
    misses = []
    abstentions = []
    for case, choice in predictions.items():
        if choice == "abstain":
            abstentions.append(case)
        elif choice != key[case]:
            misses.append(case)
    matches = len(key) - len(misses) - len(abstentions)
    return {"matched": matches, "total": len(key), "agreement": matches / len(key),
            "mismatches": sorted(misses), "abstentions": sorted(abstentions)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", type=Path)
    parser.add_argument("predictions", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(score(args.key, args.predictions)))
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
