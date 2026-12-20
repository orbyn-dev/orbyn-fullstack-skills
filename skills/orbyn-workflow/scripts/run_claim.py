"""Coordinate costly local runs among cooperating sessions. Never start a job."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import uuid

from run_identity import identity, read_object


def claim_key(path):
    data = identity(read_object(path))
    canonical = json.dumps(data, sort_keys=True, allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def change(db, args):
    db.execute("BEGIN IMMEDIATE")
    db.execute("CREATE TABLE IF NOT EXISTS claims "
               "(key TEXT PRIMARY KEY, owner TEXT, output TEXT, deadline INTEGER)")
    if args.operation == "release":
        removed = db.execute("DELETE FROM claims WHERE owner=?", (args.owner,))
        return {"state": "released" if removed.rowcount else "not-owner"}
    key = claim_key(args.inputs)
    row = db.execute("SELECT output, deadline FROM claims WHERE key=?", (key,)).fetchone()
    now = int(time.time())
    if row:
        output, deadline = row
        if now < deadline:
            return {"state": "active", "output": output}
        # Time alone cannot establish that the old process stopped.
        if args.stopped_output != output:
            return {"state": "stale", "output": output}
        db.execute("DELETE FROM claims WHERE key=?", (key,))
    elif args.stopped_output:
        raise ValueError("Claim changed. Inspect the current run before retrying.")
    output = tempfile.mkdtemp(prefix="run-", dir=args.root)
    owner = uuid.uuid4().hex
    db.execute("INSERT INTO claims VALUES (?, ?, ?, ?)", (key, owner, output, now + args.seconds))
    return {"state": "acquired", "output": output, "owner": owner}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="Shared private local run directory")
    commands = parser.add_subparsers(dest="operation", required=True)
    acquire = commands.add_parser("acquire")
    acquire.add_argument("inputs", type=Path)
    acquire.add_argument("--seconds", type=int, default=3600)
    acquire.add_argument("--stopped-output", help="Exact stale path whose run you verified ended")
    commands.add_parser("release").add_argument("owner")
    args = parser.parse_args()
    if getattr(args, "seconds", 1) < 1 or not args.root.is_absolute():
        parser.error("Use positive seconds and an absolute root.")
    args.root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.root / "claims.sqlite3")) as db, db:
        result = change(db, args)
    print(json.dumps(result))
    return 0 if result["state"] in ("acquired", "released") else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, OverflowError, sqlite3.Error) as error:
        sys.exit(f"Claim unavailable: {error}")
