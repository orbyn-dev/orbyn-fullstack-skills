"""Check whether a trusted completed run matches today's optional verification."""
import argparse
from pathlib import Path
import sys

from run_identity import FIELDS, identity, read_object


def rejection(expected, record):
    identity(expected)
    actual = identity(record.get("inputs"))
    if expected != actual:
        changed = [field for field in FIELDS if expected[field] != actual[field]]
        return "changed inputs: " + (", ".join(changed) or "additional dimensions")
    if record.get("status") != "passed" or record.get("complete") is not True:
        return "run did not finish successfully"
    count = record.get("selected")
    if type(count) is not int or count < 1:
        return "no confirmed selection"
    for key, required in (("passed", count), ("failed", 0), ("skipped", 0)):
        if type(record.get(key)) is not int or record[key] != required:
            return "incomplete or inconsistent result counts"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected", type=Path)
    parser.add_argument("record", type=Path)
    parser.add_argument("--required", action="store_true", help="Always require fresh gate evidence")
    args = parser.parse_args()
    if args.required:
        return "required checks cannot be replaced"
    reason = rejection(read_object(args.expected), read_object(args.record))
    if reason:
        return reason
    print("Matching optional evidence. Preserve all required checks.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as error:
        sys.exit(f"Cannot reuse evidence: {error}")
