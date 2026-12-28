#!/usr/bin/env python3
"""Save and recover a private, per-task handoff. No network or host hooks."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys

from check_handoff import validate


EVENTS = ('steering', 'milestone', 'failure', 'action-start', 'action-result',
          'pause', 'precompact', 'transfer', 'decision', 'ownership')
LIMIT = 65536


def database(store, create):
    if create:
        store.mkdir(mode=0o700, exist_ok=True)
    info = store.lstat()
    if (not stat.S_ISDIR(info.st_mode)
            or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError('Choose a private directory without links')
    if os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise ValueError('Use an owner-only directory')
    path = store / 'checkpoints.sqlite3'
    if path.is_symlink():
        raise ValueError('Refusing a linked database')
    if path.exists():
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError('Expected an ordinary private database file')
    return sqlite3.connect(path.absolute().as_uri() + ('?mode=rwc' if create else '?mode=ro'),
                           uri=True, isolation_level=None)


def checked(raw, task):
    if len(raw) > LIMIT:
        raise ValueError('Handoff exceeds 64 KiB')
    record = validate(json.loads(raw.decode('utf-8')))
    contract = record.get('contract')
    if contract and contract['task_id'] != task:
        raise ValueError('Handoff belongs to another task')
    return record


def latest(db, task, previous=False):
    row = db.execute('SELECT task, generation, event, handoff, pending FROM snapshots '
                     'ORDER BY generation DESC LIMIT 1 OFFSET ?', (int(previous),)).fetchone()
    if row and row[0] != task:
        raise ValueError('Store belongs to another task')
    return row


def scope(record):
    contract = record['contract']
    return (record['goal'], record['excluded'], record['allowed_actions'],
            record['run']['original_goal'], record['run']['deadline'],
            {key: value for key, value in contract.items() if key != 'next'})


def save(db, task, event, raw, expected, started):
    record = checked(raw, task)
    db.execute('PRAGMA synchronous=FULL')
    with db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS snapshots (task TEXT NOT NULL, '
                   'generation INTEGER PRIMARY KEY, event TEXT NOT NULL, handoff BLOB NOT NULL, pending INTEGER)')
        current = latest(db, task)
        if expected != (current[1] if current else 0):
            raise ValueError('Stale generation. Reconcile with the latest checkpoint')
        if current:
            prior = json.loads(current[3])
            old = prior.get('contract')
            if old:
                new = record.get('contract')
                if not new or new['generation'] < old['generation']:
                    raise ValueError('Cannot drop or rewind the saved contract')
                if new['generation'] == old['generation'] and scope(prior) != scope(record):
                    raise ValueError('Advance contract generation on scope changes')
        generation = expected + 1
        pending = current[4] if current else None
        if event == 'action-result':
            if pending is None or started != pending:
                raise ValueError('Match the pending action-start generation with --started')
            pending = None
        elif started is not None:
            raise ValueError('--started belongs to action-result')
        elif event == 'action-start':
            if pending is not None:
                raise ValueError('Reconcile the pending action first')
            pending = generation
        if pending and record['status'] == 'complete':
            raise ValueError('Cannot complete with a pending action')
        db.execute('INSERT INTO snapshots VALUES (?, ?, ?, ?, ?)', (task, generation, event, raw, pending))
        db.execute('DELETE FROM snapshots WHERE generation < ? AND generation IS NOT ?',
                   (generation - 1, pending))
    return generation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store', type=Path, required=True)
    parser.add_argument('--task', required=True)
    commands = parser.add_subparsers(dest='command', required=True)
    writer = commands.add_parser('save')
    writer.add_argument('event', choices=EVENTS)
    writer.add_argument('handoff', type=Path)
    writer.add_argument('--expected', required=True, type=int)
    writer.add_argument('--started', type=int)
    commands.add_parser('status')
    reader = commands.add_parser('read').add_mutually_exclusive_group()
    reader.add_argument('--previous', action='store_true')
    reader.add_argument('--pending', action='store_true')
    args = parser.parse_args()
    if not args.task.strip():
        parser.error('Task identity is required')
    try:
        writing = args.command == 'save'
        with closing(database(args.store, writing)) as db:
            if writing:
                with args.handoff.open('rb') as source:
                    raw = source.read(LIMIT + 1)
                generation = save(db, args.task, args.event, raw, args.expected, args.started)
                print(json.dumps(dict(generation=generation, event=args.event)))
                return
            row = latest(db, args.task, getattr(args, 'previous', False))
            if not row:
                raise ValueError('No matching checkpoint')
            if args.command == 'status':
                print(json.dumps(dict(generation=row[1], event=row[2], pending_start=row[4])))
            else:
                raw = row[3]
                if args.pending:
                    pending = db.execute('SELECT handoff FROM snapshots WHERE task=? AND generation=?',
                                         (args.task, row[4])).fetchone()
                    if not pending:
                        raise ValueError('No matching pending action')
                    raw = pending[0]
                checked(raw, args.task)
                sys.stdout.buffer.write(raw)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, RecursionError) as exc:
        reason = str(exc) if type(exc) is ValueError else 'Check storage, permissions and input format'
        parser.exit(1, f'Checkpoint stopped. {reason}\n')


if __name__ == '__main__':
    main()
