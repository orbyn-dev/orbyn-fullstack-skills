"""Read-only retirement proposals and host-specific shadow pilot readiness."""
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum
import hashlib
from itertools import islice
import json
import math
import os
from pathlib import Path
import sqlite3
import stat
from time import perf_counter

from workspace_registry import Held, overlaps_legacy
from workspace_runtime import atomic_json, checked_path, read_json


MAX_PAGE = 1000
MIN_COVERAGE = timedelta(days=7)
MAX_GAP = timedelta(days=1)


class Evidence(Enum):
    OBSERVED = 'observed'
    SIMULATED = 'simulated'


def proposals(registry, *, limit, after=''):
    """Read one bounded keyset page from the managed-resource index."""
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE or not isinstance(after, str):
        raise ValueError('Use a proposal page of 1 to 1000 rows')
    path = checked_path(registry.database)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise Held('Shadow reporting requires a regular registry file')
    root = os.path.normcase(str(registry.managed_root)).rstrip(os.sep)
    prefix = root + os.sep
    prefix_end = root + chr(ord(os.sep) + 1)
    with closing(sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True, timeout=30)) as database:
        database.row_factory = sqlite3.Row
        database.execute('BEGIN')
        if database.execute('PRAGMA user_version').fetchone()[0] != 1:
            raise Held('Unsupported registry schema')
        exclusions = registry.legacy_exclusions(database)
        rows = database.execute("""
            SELECT resource.*,
                   EXISTS(SELECT 1 FROM lease WHERE lease.generation = resource.generation)
                   OR EXISTS(SELECT 1 FROM claim WHERE claim.generation = resource.generation)
                   OR EXISTS(SELECT 1 FROM reservation WHERE reservation.generation = resource.generation)
                   AS protected
              FROM resource
             WHERE generation > ? AND path >= ? AND path < ?
               AND instr(substr(path, length(?) + 1), ?) = 0
             ORDER BY generation
             LIMIT ?
        """, (after, prefix, prefix_end, prefix, os.sep, limit)).fetchall()
    results = []
    for row in rows:
        eligible = not row['protected'] and not overlaps_legacy(Path(row['path']), row['identity'], exclusions)
        if eligible:
            try:
                registry.require_current(row)
            except Held:
                eligible = False
        results.append({'generation': row['generation'], 'path': row['path'], 'would_propose': eligible})
    return results


def compare(proposals, legacy, *, sample_limit):
    """Compare a bounded report sample. Legacy callbacks return True, False or None."""
    if type(sample_limit) is not int or not 1 <= sample_limit <= MAX_PAGE:
        raise ValueError('Use a comparison sample of 1 to 1000 rows')
    decisions = []
    for row in islice(proposals, sample_limit):
        proposed = row['would_propose']
        if type(proposed) is not bool:
            raise ValueError('Shadow proposals must provide a boolean decision')
        try:
            previous = legacy(row['path'])
        except OSError:
            previous = None
        if previous is not None and type(previous) is not bool:
            raise ValueError('Legacy comparison must report eligible, held or unknown')
        decisions.append((proposed, previous))
    return {
        'sampled': len(decisions),
        'unsafe': sum(proposed and previous is False for proposed, previous in decisions),
        'unknown': sum(previous is None for _, previous in decisions),
        'conservative': sum(not proposed and previous is True for proposed, previous in decisions),
    }


def utc_time(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError('Supply a timezone-aware shadow timestamp')
    return value.astimezone(UTC)


def finite_seconds(value):
    if type(value) not in (int, float) or value < 0:
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True)
class Observation:
    at: datetime
    evidence: Evidence
    scan_seconds: float
    overhead_seconds: float
    resume_seconds: float | None
    sampled: int
    unsafe_mismatches: int = 0
    unknown_results: int = 0

    def __post_init__(self):
        object.__setattr__(self, 'at', utc_time(self.at))
        times = [self.scan_seconds, self.overhead_seconds]
        if self.resume_seconds is not None:
            times.append(self.resume_seconds)
        if (not isinstance(self.evidence, Evidence)
                or any(not finite_seconds(value) for value in times)
                or any(type(count) is not int or count < 0
                       for count in (self.sampled, self.unsafe_mismatches, self.unknown_results))
                or self.unsafe_mismatches + self.unknown_results > self.sampled):
            raise ValueError('Invalid shadow observation')

    def record(self):
        return {'at': self.at.isoformat(), 'evidence': self.evidence.value,
                'scan_seconds': self.scan_seconds, 'overhead_seconds': self.overhead_seconds,
                'resume_seconds': self.resume_seconds, 'sampled': self.sampled,
                'unsafe': self.unsafe_mismatches, 'unknown': self.unknown_results}

    @classmethod
    def from_record(cls, entry):
        return cls(datetime.fromisoformat(entry['at']), Evidence(entry['evidence']),
                   entry['scan_seconds'], entry['overhead_seconds'], entry['resume_seconds'],
                   entry['sampled'], entry['unsafe'], entry['unknown'])


def sample_page(registry, legacy, *, at, limit, sample_limit, after='', resume=None,
                evidence=Evidence.SIMULATED):
    """Measure a registry page, its legacy comparison and an optional read-only pickup."""
    start = perf_counter()
    page = proposals(registry, limit=limit, after=after)
    scan_seconds = perf_counter() - start
    start = perf_counter()
    counts = compare(page, legacy, sample_limit=sample_limit)
    overhead_seconds = perf_counter() - start
    resume_seconds = None
    if resume is not None:
        start = perf_counter()
        resume()
        resume_seconds = perf_counter() - start
    return page, Observation(at, evidence, scan_seconds, overhead_seconds, resume_seconds,
                             counts['sampled'], counts['unsafe'], counts['unknown'])


def comparison_coverage(records, now):
    """Evaluate ordered observations against the qualifying comparison window."""
    now = utc_time(now)
    current = [entry for entry in records if entry.at <= now]
    suffix = []
    for entry in current:
        if not entry.sampled:
            continue
        if suffix and entry.at - suffix[-1].at > MAX_GAP:
            suffix.clear()
        suffix.append(entry)
    elapsed = suffix[-1].at - suffix[0].at if suffix else timedelta()
    reasons = []
    if elapsed < MIN_COVERAGE:
        reasons.append('fewer than seven days of continuous comparisons')
    if not suffix or now - suffix[-1].at > MAX_GAP:
        reasons.append('recent comparison evidence missing')
    if not any(entry.resume_seconds is not None for entry in suffix):
        reasons.append('no measured resumption workload in the comparison window')
    if any(entry.unsafe_mismatches or entry.unknown_results for entry in current):
        reasons.append('unsafe or unknown comparison result')
    if len(current) != len(records):
        reasons.append('future observation timestamps')
    return {'reasons': reasons, 'continuous_days': elapsed / timedelta(days=1),
            'sampled': sum(entry.sampled for entry in suffix)}


@dataclass
class Pilot:
    revision: str
    hosts: tuple[str, ...]
    observations: dict[str, list[Observation]] = field(default_factory=dict)

    def __post_init__(self):
        if (not isinstance(self.revision, str) or not self.revision.strip()
                or not isinstance(self.hosts, (tuple, list)) or not self.hosts
                or any(not isinstance(host, str) or not host.strip() for host in self.hosts)
                or len(set(self.hosts)) != len(self.hosts)):
            raise ValueError('Select a revision and distinct pilot hosts')
        self.hosts = tuple(self.hosts)
        if not isinstance(self.observations, dict) or not self.observations.keys() <= set(self.hosts):
            raise ValueError('Observations must belong to the selected pilot hosts')
        provided, self.observations = self.observations, {}
        for host, records in provided.items():
            for observation in records:
                self.record(host, observation)

    def record(self, host, observation):
        if host not in self.hosts:
            raise ValueError('Host is outside this pilot')
        if not isinstance(observation, Observation):
            raise ValueError('Expected a shadow observation')
        records = self.observations.setdefault(host, [])
        if records and observation.at <= records[-1].at:
            raise ValueError('Observations must be strictly ordered per host')
        records.append(observation)

    def save(self, path):
        """Checkpoint local evidence after a scheduler observation."""
        path = checked_path(Path(path).absolute(), missing=True)
        atomic_json(path, {'schema_version': 1, 'revision': self.revision, 'hosts': list(self.hosts),
                           'observations': {host: [entry.record() for entry in entries]
                                            for host, entries in self.observations.items()}})

    @classmethod
    def load(cls, path, *, revision, hosts):
        try:
            data = read_json(Path(path).absolute())
        except (UnicodeError, json.JSONDecodeError) as error:
            raise Held('Invalid shadow evidence checkpoint') from error
        roster = tuple(hosts)
        if (not isinstance(data, dict) or type(data.get('schema_version')) is not int or data['schema_version'] != 1
                or data.get('revision') != revision or data.get('hosts') != list(roster)
                or not isinstance(data.get('observations'), dict)):
            raise Held('Shadow evidence checkpoint does not match this revision and roster')
        pilot = cls(revision, roster)
        try:
            for host, records in data['observations'].items():
                if host not in roster or not isinstance(records, list):
                    raise ValueError('Invalid checkpoint observation series')
                for entry in records:
                    pilot.record(host, Observation.from_record(entry))
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise Held('Invalid shadow evidence checkpoint') from error
        return pilot

    def report_host(self, host, now):
        if host not in self.hosts:
            raise ValueError('Host is outside this pilot')
        now = utc_time(now)
        records = self.observations.get(host, [])
        observed = [entry for entry in records if entry.evidence is Evidence.OBSERVED]
        simulated = [entry for entry in records if entry.evidence is Evidence.SIMULATED]
        coverage = comparison_coverage(observed, now)
        if simulated:
            coverage['reasons'].append('simulated evidence in host record')
        return {
            **coverage, 'ready': not coverage['reasons'], 'simulation': comparison_coverage(simulated, now),
            'measurements': [entry.record() for entry in records],
        }

    def report(self, now):
        now = utc_time(now)
        report = {'schema_version': 1, 'revision': self.revision, 'generated_at': now.isoformat(),
                  'hosts': {host: self.report_host(host, now) for host in sorted(self.hosts)}}
        digest = hashlib.sha256(json.dumps(report, sort_keys=True).encode('utf-8')).hexdigest()
        return {**report, 'digest': digest}
