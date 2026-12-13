"""State transitions for a scheduler-driven workspace runtime rollout."""
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime, timedelta
from enum import Enum, IntEnum
from pathlib import Path
import re
import subprocess
from typing import Protocol
from uuid import uuid4
from zipfile import BadZipFile

from workspace_runtime import (
    UNSPECIFIED, RuntimeStore, atomic_json, checked_path, normalize_preference_arguments,
    preview_runtime_preferences, probe, read_json, store_lock,
)


DRIVER_ERRORS = (OSError, ValueError, subprocess.SubprocessError, BadZipFile)
LOCAL_ERRORS = (KeyError, TypeError, *DRIVER_ERRORS)
ROLLBACK_UNVERIFIED = '; rollback unverified'
HOST_TIMES = ('activated_at', 'observed_since', 'next_attempt_at')


def checkpoint_time(value):
    if value is None:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError('Checkpoints require timezone-aware timestamps')
    return parsed.astimezone(UTC)


class Risk(IntEnum):
    DOCUMENTATION = 0
    HELPER = 1
    RUNTIME = 2
    UNKNOWN = 3

    @property
    def observation(self):
        return timedelta(hours=(0, 24, 48, 48)[self])


class Outcome(Enum):
    READY = 'ready'
    OFFLINE = 'offline'
    FAILED = 'failed'
    INCOMPATIBLE = 'incompatible preferences'
    DISABLED = 'runtime disabled in owner preferences'


@dataclass(frozen=True)
class Candidate:
    revision: str
    risk: Risk
    attempt: str | None = field(default=None, compare=False)

    def __post_init__(self):
        if (not isinstance(self.revision, str) or not self.revision.strip() or not isinstance(self.risk, Risk)
                or (self.attempt is not None and not re.fullmatch(r'[0-9a-f]{32}', self.attempt))):
            raise ValueError('Invalid rollout candidate')


@dataclass(frozen=True)
class Health:
    outcome: Outcome
    synthetic_pass: bool = False
    workload_available: bool = False
    workload_pass: bool = False

    @property
    def passed(self):
        return (self.outcome is Outcome.READY and self.synthetic_pass is True
                and (self.workload_available is False or
                     (self.workload_available is True and self.workload_pass is True)))


class HostDriver(Protocol):
    """Adapter supplied by the scheduler. All effects must be idempotent."""

    def prepare(self, host: str, candidate: Candidate) -> Outcome:
        """Inspect connectivity and validate compatible preferences before any activation."""
        ...

    def activate(self, host: str, candidate: Candidate) -> Health:
        """Activate and check the candidate without rewriting the legacy install."""
        ...

    def observe(self, host: str, candidate: Candidate) -> Health:
        """Check synthetic health and any available workload evidence."""
        ...

    def rollback(self, host: str, candidate: Candidate) -> Health:
        """Restore the prior runtime and verify its health."""
        ...


@dataclass(frozen=True)
class LocalTarget:
    """Operator-supplied configuration, kept local to the host adapter."""

    store: RuntimeStore
    source: Path
    preferences_args: tuple[str, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, 'preferences_args', normalize_preference_arguments(self.preferences_args))


class LocalDriver:
    """A host-local adapter that the scheduler may call through its own transport."""

    def __init__(self, targets, *, available, workload):
        self.targets, self.available, self.workload = targets, available, workload

    @staticmethod
    def receipt(target, revision, attempt=None):
        if not target.store.valid_revision(revision):
            raise ValueError('Rollout requires a full Git commit ID')
        if attempt is not None and not re.fullmatch(r'[0-9a-f]{32}', attempt):
            raise ValueError('Invalid rollout attempt ID')
        suffix = f'-{attempt}' if attempt else ''
        return target.store.root / f'rollout-prior-{revision}{suffix}.json'

    @staticmethod
    def preferences(target, root):
        if not target.preferences_args:
            return Outcome.DISABLED, None
        preview = preview_runtime_preferences(root, target.preferences_args)
        if preview is None:
            return Outcome.INCOMPATIBLE, None
        enabled, digest = preview
        return (Outcome.READY, digest) if enabled else (Outcome.DISABLED, None)

    def prepared(self, target, candidate):
        receipt = read_json(self.receipt(target, candidate.revision, candidate.attempt))
        required = {'previous', 'preferences_digest'}
        if not isinstance(receipt, dict) or receipt.keys() not in (required, required | {'previous_fallback'}):
            raise ValueError('Invalid rollout receipt')
        previous = receipt['previous']
        if previous is not None and not target.store.valid_revision(previous):
            raise ValueError('Invalid prior rollout revision')
        fallback = receipt.get('previous_fallback')
        if fallback is not None and (fallback == previous or not target.store.valid_revision(fallback)):
            raise ValueError('Invalid prior fallback revision')
        return receipt

    def capture_legacy_fallback(self, target, candidate):
        path = self.receipt(target, candidate.revision, candidate.attempt)
        with store_lock(checked_path(target.store.root)):
            receipt = self.prepared(target, candidate)
            state = target.store.state()
            if ('previous_fallback' not in receipt
                    and state['active'] == receipt['previous'] != candidate.revision):
                receipt['previous_fallback'] = state['fallback']
                atomic_json(path, receipt)
        return receipt

    def check_preferences(self, target, candidate, receipt):
        outcome, digest = self.preferences(target, target.store.verify(candidate.revision))
        if outcome is Outcome.READY and digest != receipt['preferences_digest']:
            return Outcome.INCOMPATIBLE
        return outcome

    def prepare(self, host, candidate):
        if self.available(host) is not True:
            return Outcome.OFFLINE
        target = self.targets[host]
        if not target.preferences_args:
            return Outcome.DISABLED
        try:
            target.store.install(target.source, candidate.revision)
            root = target.store.verify(candidate.revision)
            outcome, digest = self.preferences(target, root)
            if outcome is not Outcome.READY:
                return outcome
            path = checked_path(self.receipt(target, candidate.revision, candidate.attempt), missing=True)
            with store_lock(checked_path(target.store.root)):
                state = target.store.state()
                active = state['active']
                if path.exists():
                    receipt = self.prepared(target, candidate)
                    if active not in (receipt['previous'], candidate.revision):
                        return Outcome.FAILED
                    if digest != receipt['preferences_digest']:
                        return Outcome.INCOMPATIBLE
                else:
                    receipt = {'previous': active, 'previous_fallback': state['fallback'],
                               'preferences_digest': digest}
                    atomic_json(path, receipt)
            previous = receipt['previous']
            probe(target.store.verify(previous) if previous else target.source)
        except LOCAL_ERRORS:
            return Outcome.FAILED
        return Outcome.READY

    def activate(self, host, candidate):
        if self.available(host) is not True:
            return Health(Outcome.OFFLINE)
        target = self.targets[host]
        try:
            receipt = self.prepared(target, candidate)
            outcome = self.check_preferences(target, candidate, receipt)
            if outcome is not Outcome.READY:
                return Health(outcome)
            if 'previous_fallback' not in receipt:
                receipt = self.capture_legacy_fallback(target, candidate)
            target.store.activate(candidate.revision, expected_active=receipt['previous'],
                                  expected_fallback=receipt.get('previous_fallback', UNSPECIFIED))
        except LOCAL_ERRORS:
            return Health(Outcome.FAILED)
        return self.observe(host, candidate)

    def observe(self, host, candidate):
        if self.available(host) is not True:
            return Health(Outcome.OFFLINE)
        target = self.targets[host]
        try:
            if target.store.state()['active'] != candidate.revision:
                return Health(Outcome.FAILED)
            outcome = self.check_preferences(target, candidate, self.prepared(target, candidate))
            if outcome is not Outcome.READY:
                return Health(outcome)
            probe(target.store.verify(candidate.revision))
            workload = self.workload(host, candidate)
        except LOCAL_ERRORS:
            return Health(Outcome.FAILED)
        return Health(Outcome.READY, True, workload is not None, workload is True)

    def rollback(self, host, candidate):
        if self.available(host) is not True:
            return Health(Outcome.OFFLINE)
        target = self.targets[host]
        try:
            receipt = self.prepared(target, candidate)
            previous = receipt['previous']
            target.store.restore_active(previous, candidate=candidate.revision, legacy=target.source,
                                        previous_fallback=receipt.get('previous_fallback', UNSPECIFIED))
            if target.store.state()['active'] != previous:
                return Health(Outcome.FAILED)
        except LOCAL_ERRORS:
            return Health(Outcome.FAILED)
        return Health(Outcome.READY, True)


@dataclass
class HostProgress:
    activated_at: datetime | None = None
    activation_verified: bool = False
    observed_since: datetime | None = None
    offline_attempts: int = 0
    next_attempt_at: datetime | None = None
    healthy: bool = False


@dataclass
class Rollout:
    """The scheduler persists this state between calls and serializes ticks."""

    stages: tuple[tuple[str, ...], ...]
    retry_interval: timedelta
    candidate: Candidate | None = None
    pending: Candidate | None = None
    stage: int = 0
    hosts: dict[str, HostProgress] = field(default_factory=dict)
    held: str | None = None
    completed: str | None = None
    last_tick: datetime | None = None

    def __post_init__(self):
        hosts = [host for stage in self.stages for host in stage]
        if (not self.stages or any(not stage for stage in self.stages)
                or any(not isinstance(host, str) or not host.strip() for host in hosts)
                or len(set(hosts)) != len(hosts) or not isinstance(self.retry_interval, timedelta)
                or self.retry_interval <= timedelta(0)):
            raise ValueError('Use nonempty stages, unique host IDs and a positive retry interval')

    def _start(self, candidate):
        self.candidate = replace(candidate, attempt=uuid4().hex)
        self.stage = 0
        self.hosts.clear()
        self.held = None

    def checkpoint(self):
        """JSON-serializable scheduler state. Transport and secrets remain host-local."""
        state = asdict(self)
        state['retry_interval_us'] = state.pop('retry_interval') // timedelta(microseconds=1)
        for values in (state, *state['hosts'].values()):
            for key in ('last_tick', *HOST_TIMES):
                if values.get(key) is not None:
                    values[key] = values[key].isoformat()
        return {'schema_version': 1, **state}

    @classmethod
    def from_checkpoint(cls, record):
        """Restore attempt identifiers, retry timing and accumulated observation state."""
        def candidate(value):
            if value is None:
                return None
            if type(value['risk']) not in (int, Risk):
                raise ValueError('Invalid checkpoint risk')
            return Candidate(value['revision'], Risk(value['risk']), value['attempt'])

        try:
            if (type(record['schema_version']) is not int or record['schema_version'] != 1
                    or type(record['retry_interval_us']) is not int
                    or any(not isinstance(stage, (list, tuple)) for stage in record['stages'])):
                raise ValueError('Unsupported checkpoint format')
            rollout = cls(tuple(tuple(stage) for stage in record['stages']),
                          timedelta(microseconds=record['retry_interval_us']))
            rollout.candidate = candidate(record['candidate'])
            rollout.pending = candidate(record['pending'])
            rollout.stage = record['stage']
            rollout.held = record['held']
            rollout.completed = record['completed']
            rollout.last_tick = checkpoint_time(record['last_tick'])
            if (type(rollout.stage) is not int or not 0 <= rollout.stage <= len(rollout.stages)
                    or (rollout.candidate and (rollout.stage == len(rollout.stages) or not rollout.candidate.attempt))
                    or (not rollout.candidate and (rollout.pending or rollout.held))
                    or any(value is not None and not isinstance(value, str)
                           for value in (rollout.held, rollout.completed))):
                raise ValueError('Invalid checkpoint scheduler state')
            known_hosts = {host for stage in rollout.stages for host in stage}
            for host, values in record['hosts'].items():
                progress = HostProgress(**{**values, **{key: checkpoint_time(values[key]) for key in HOST_TIMES}})
                if (host not in known_hosts or type(progress.offline_attempts) is not int
                        or not 0 <= progress.offline_attempts <= 4
                        or type(progress.healthy) is not bool or type(progress.activation_verified) is not bool
                        or (progress.activation_verified and progress.activated_at is None)
                        or (progress.healthy and progress.observed_since is None)):
                    raise ValueError('Invalid checkpoint host state')
                rollout.hosts[host] = progress
            return rollout
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as error:
            raise ValueError('Invalid rollout checkpoint') from error

    def offer(self, candidate):
        if candidate.revision == self.completed:
            return
        if self.candidate is None:
            self._start(candidate)
        elif candidate.revision != self.candidate.revision:
            risk = max(candidate.risk, self.pending.risk) if self.pending else candidate.risk
            self.pending = Candidate(candidate.revision, risk)

    def replace_critical(self, candidate, driver, *, owner_authorized=False, persist=None):
        """The controller supplies explicit owner authority for this replacement."""
        if owner_authorized is not True:
            raise ValueError('Critical replacement requires owner authorization')
        if self.candidate:
            self.held = 'critical replacement pending rollback'
            self._persist(persist)
            if not self.rollback_activated(driver):
                self.held = 'critical replacement held' + ROLLBACK_UNVERIFIED
                self._persist(persist)
                return False
        if self.pending and self.pending.revision == candidate.revision:
            self.pending = None
        self._start(candidate)
        self._persist(persist)
        return True

    def rollback_activated(self, driver):
        recovered = True
        for host, progress in self.hosts.items():
            if progress.activated_at is not None:
                try:
                    health = driver.rollback(host, self.candidate)
                except DRIVER_ERRORS:
                    health = Health(Outcome.FAILED)
                if isinstance(health, Health) and health.passed:
                    self.hosts[host] = HostProgress()
                else:
                    recovered = False
        if recovered and self.held:
            self.held = self.held.removesuffix(ROLLBACK_UNVERIFIED)
        return recovered

    def _persist(self, persist):
        if persist is not None:
            persist(self.checkpoint())

    def tick(self, now, driver, *, persist=None):
        if not isinstance(now, datetime) or now.utcoffset() is None:
            raise ValueError('Supply nondecreasing timezone-aware scheduler times')
        now = now.astimezone(UTC)
        if self.last_tick is not None and now < self.last_tick:
            raise ValueError('Supply nondecreasing timezone-aware scheduler times')
        self.last_tick = now
        if self.candidate is None or self.held is not None:
            return
        stage = self.stages[self.stage]
        for host in stage:
            progress = self.hosts.setdefault(host, HostProgress())
            self.advance(host, progress, now, driver, persist)
            if self.held:
                return
        if all(self.hosts[host].healthy for host in stage):
            self.stage += 1
            if self.stage == len(self.stages):
                self.completed = self.candidate.revision
                self.candidate = None
                if self.pending is not None:
                    candidate, self.pending = self.pending, None
                    self._start(candidate)
        self._persist(persist)

    def offline(self, host, progress, now, driver, persist):
        progress.healthy = False
        progress.observed_since = None
        progress.offline_attempts += 1
        progress.next_attempt_at = now + self.retry_interval
        if progress.offline_attempts >= 4:
            self.hold(host, 'offline after three scheduled retries', driver, persist)

    def hold(self, host, reason, driver, persist):
        self.held = f'{host}: {reason}'
        self._persist(persist)
        if not self.rollback_activated(driver):
            self.held += ROLLBACK_UNVERIFIED
        self._persist(persist)

    def advance(self, host, progress, now, driver, persist):
        if progress.next_attempt_at is not None and now < progress.next_attempt_at:
            return
        if progress.activated_at is None:
            try:
                ready = driver.prepare(host, self.candidate)
            except DRIVER_ERRORS:
                ready = Outcome.FAILED
            if ready is Outcome.OFFLINE:
                self.offline(host, progress, now, driver, persist)
                return
            if ready is not Outcome.READY:
                reason = ready.value if isinstance(ready, Outcome) else Outcome.FAILED.value
                self.hold(host, reason, driver, persist)
                return
            # A failed activation may have changed the host and requires rollback.
            progress.activated_at = now
        if not progress.activation_verified:
            self._persist(persist)
        action = driver.observe if progress.activation_verified else driver.activate
        try:
            health = action(host, self.candidate)
        except DRIVER_ERRORS:
            health = Health(Outcome.FAILED)
        if not isinstance(health, Health):
            health = Health(Outcome.FAILED)
        if health.outcome is Outcome.OFFLINE:
            self.offline(host, progress, now, driver, persist)
            return
        if not health.passed:
            reason = (health.outcome.value if health.outcome in (Outcome.DISABLED, Outcome.INCOMPATIBLE)
                      else 'activation or health check failed')
            self.hold(host, reason, driver, persist)
            return
        progress.activation_verified = True
        progress.offline_attempts = 0
        progress.next_attempt_at = None
        if progress.observed_since is None:
            progress.observed_since = now
        progress.healthy = now - progress.observed_since >= self.candidate.risk.observation
