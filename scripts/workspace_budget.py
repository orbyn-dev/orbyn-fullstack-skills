"""Per-volume build admission and retention ordering for managed outputs."""
from dataclasses import dataclass
from datetime import UTC, datetime
import math


@dataclass(frozen=True)
class RetentionCandidate:
    generation: str
    allocated_bytes: int
    rebuild_seconds: float
    warm_until: datetime
    preview_pinned: bool


def nonnegative_seconds(value):
    try:
        return type(value) in (int, float) and value >= 0 and math.isfinite(value)
    except OverflowError:
        return False


def retention_unprotected(candidate, now):
    """A pinned preview or an unexpired warm deadline holds a candidate."""
    return (isinstance(now, datetime) and now.utcoffset() is not None
            and isinstance(candidate, RetentionCandidate) and candidate.preview_pinned is False
            and isinstance(candidate.warm_until, datetime) and candidate.warm_until.utcoffset() is not None
            and candidate.warm_until.astimezone(UTC) <= now.astimezone(UTC))


def rank_candidates(candidates, now, *, eligible):
    """Order current eligible entries for a read-only retention report."""
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError('Supply a timezone-aware retention time')
    available = []
    for entry in candidates:
        if (not isinstance(entry.generation, str) or not entry.generation.strip()
                or not retention_unprotected(entry, now)
                or type(entry.allocated_bytes) is not int or not 0 < entry.allocated_bytes < (1 << 63)
                or not nonnegative_seconds(entry.rebuild_seconds)):
            continue
        try:
            current = eligible(entry.generation)
        except (OSError, ValueError):
            continue
        if current is True:
            available.append(entry)
    return sorted(available, key=lambda item: (item.rebuild_seconds / item.allocated_bytes,
                                              item.rebuild_seconds, item.generation))
