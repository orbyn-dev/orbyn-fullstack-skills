#!/usr/bin/env python3
# Adapted from Lelekhoa1812/Liam-SKILL.MD (MIT License, Copyright (c) 2026 Lelekhoa1812;
# see LICENSE-liam-skill-md.txt alongside this script).
# Orbyn adaptations by Anh Dang and contributors.
"""Check an operations design file for a backend service before it is built.

The design lists every operation (endpoint, RPC method or command) with the decisions
that are easy to skip: who may call it, who may touch which object, how input is
parsed, how repeats and races are handled, which errors a client sees, and how each
downstream call is bounded. The file is either JSON (a non-empty list of operation
objects or {"operations": [...]}) or a Markdown pipe table with 'method' and 'path'
columns (plus auth, object_authz, validation, unknown_fields, idempotency,
concurrency, errors, downstream, deadline/deadline_ms, pagination and publishes).
See ../references/service-contracts.md for the contract rules behind these checks.

Errors (always fail):
- a required decision is missing or a placeholder (TBD, n/a, -);
- an unsafe operation (POST, PATCH) with no idempotency decision and no justification;
- a write with no concurrency control, or one that names no mechanism ("a transaction");
- a path with an object id whose object-level rule only restates authentication;
- unknown request fields accepted on a write (mass assignment);
- a retryable error on an operation that is not idempotent;
- a retryable error whose status a retry cannot change (400, 401, 403, 404, 422 ...);
- an error code that is not a stable identifier, or a status outside 400-599;
- a list operation with no maximum page size, or a default above the maximum;
- a downstream call with no timeout, retries with no backoff, retries of a call that
  is not idempotent, or a retry budget larger than the operation deadline;
- a message published from a write without an outbox or the same transaction;
- a safe method (GET, HEAD) that publishes or calls a non-idempotent downstream;
- duplicate operations.

Warnings (fail only with --strict): missing jitter, no deadline with downstream calls,
no stable tie-breaker in a list order, unknown fields silently stripped, no conflict,
validation or not-found error declared where the design implies one, and similar gaps.

Usage:
  python3 operation_check.py operations.json
  python3 operation_check.py design.md --strict --json

Exit codes: 0 no findings that fail, 1 findings that fail, 2 unreadable or invalid input.
Standard library only; no network access.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

METHODS = {"GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"}
SAFE = {"GET", "HEAD", "OPTIONS"}
UNSAFE_NON_IDEMPOTENT = {"POST", "PATCH"}
WRITES = {"POST", "PUT", "PATCH", "DELETE"}
WITH_BODY = {"POST", "PUT", "PATCH"}
KINDS = {"read", "list", "create", "update", "delete", "action"}

# Statuses whose outcome a blind retry of the same request cannot change.
NOT_RETRYABLE_STATUS = {400, 401, 403, 404, 405, 406, 410, 411, 412, 413, 414, 415, 422}

PLACEHOLDER = re.compile(r"^\s*(tbd|tbc|todo|n/?a|none|unknown|later|\?+|-+|\.+)\s*\.?\s*$", re.I)
CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:/-]*$")
PARAM_SEGMENT = re.compile(r"^(\{[^}]+\}|:[A-Za-z_]\w*|<[^>]+>)$")

JUSTIFIED_NONE = re.compile(r"^\s*(not (required|needed)|none|no)\b\s*[:\-,(]\s*\S.{8,}", re.I)
IDEMPOTENCY_MECHANISM = re.compile(
    r"\b(idempotency[- ]key|request[- ]id|operation[- ]id|client[- ]generated id|dedup\w*|"
    r"natural(ly)?( idempotent)?|unique (key|constraint|index)|upsert|on conflict|put replaces|"
    r"same (result|state)|key|keyed by|processed[- _](events?|messages?|ids?)|(event|message)[- _]id)\b",
    re.I,
)
CONCURRENCY_MECHANISM = re.compile(
    r"\b(version|etag|if-match|if-unmodified-since|unique|constraint|for update|row lock|"
    r"select .{0,40}for (update|share)|compare[- ]and[- ]set|cas|conditional|where .{0,60}=|"
    r"serial\w*|fencing|single writer|partition\w* by|upsert|on conflict|optimistic \w+|"
    r"pessimistic \w+|lock(s|ed)? (the )?(row|record)|state (check|transition|guard))\b",
    re.I,
)
VAGUE_CONCURRENCY = re.compile(
    r"^\s*(in |use |wrapped in |inside )?(an? |the )?(db |database )?(transaction|lock|locking|mutex|"
    r"optimistic|pessimistic|database handles it|orm handles it|atomic)\s*\.?\s*$",
    re.I,
)
LAST_WRITE_WINS = re.compile(r"\blast[- ]write[- ]wins\b", re.I)
VAGUE_OBJECT_AUTHZ = re.compile(
    r"^\s*(must be |user is |caller is |requires? )?(an? )?(authenticated|logged[- ]in|signed[- ]in|"
    r"valid (token|jwt|session|api key)|has (a )?(session|token)|any (user|caller)|same as auth\w*|"
    r"auth(enticated)? (user|caller)|checked by (the )?(gateway|middleware))\s*\.?\s*$",
    re.I,
)
PUBLIC = re.compile(r"^\s*(none|public|anonymous|unauthenticated|open)\b", re.I)
UNKNOWN_ALLOWED = re.compile(r"^\s*(allow\w*|accept\w*|pass\w*|keep|merge)\b", re.I)
UNKNOWN_STRIPPED = re.compile(r"^\s*(strip\w*|ignore\w*|drop\w*|discard\w*)\b", re.I)
UNKNOWN_REJECTED = re.compile(r"^\s*(reject\w*|deny|error|fail\w*|strict|forbid\w*)\b", re.I)
VALIDATION_PERMISSIVE = re.compile(
    r"(passthrough|additionalproperties\s*[:=]\s*true|allow[- ]unknown|extra\s*=\s*allow)", re.I
)
SAFE_DELIVERY = re.compile(r"\b(outbox|same transaction|transactional|change data capture|cdc)\b", re.I)
JITTER = re.compile(r"jitter", re.I)
BACKOFF = re.compile(r"\b(backoff|exponential|linear|fixed|constant|decorrelated)\b", re.I)
DURATION = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(ms|s|sec|secs|seconds|m|min)?\s*$", re.I)
TRUE_WORDS = {"true", "yes", "y", "1", "idempotent"}
FALSE_WORDS = {"false", "no", "n", "0", "not idempotent"}


class InputError(Exception):
    """The design file cannot be read or has no operations."""


# ---------------------------------------------------------------- parsing helpers


def blank(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip() or bool(PLACEHOLDER.match(value))
    if isinstance(value, (list, dict)):
        return not value
    return False


def duration_ms(value: object) -> float | None:
    """Return milliseconds for 2000, "2000ms", "2s", "1.5 s", "1m"; None when unknown."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    if not isinstance(value, str):
        return None
    match = DURATION.match(value)
    if not match:
        return None
    number = float(match.group(1))
    unit = (match.group(2) or "ms").lower()
    if unit in ("s", "sec", "secs", "seconds"):
        number *= 1000
    elif unit in ("m", "min"):
        number *= 60000
    return number if number > 0 else None


def as_bool(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in TRUE_WORDS:
            return True
        if text in FALSE_WORDS:
            return False
    return None


def as_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def first(op: dict, *names: str) -> object:
    for name in names:
        if name in op and op[name] is not None:
            return op[name]
    return None


def key_values(text: str) -> tuple[list[str], dict[str, str]]:
    """Split "payments timeout=2s retries=2 backoff=exponential+jitter" into words and pairs."""
    words: list[str] = []
    pairs: dict[str, str] = {}
    for token in text.split():
        if "=" in token:
            key, _, value = token.partition("=")
            pairs[key.strip().lower()] = value.strip()
        else:
            words.append(token)
    return words, pairs


def parse_errors_cell(text: str) -> list[dict]:
    """"not_found 404, upstream_unavailable 503 retryable" -> list of error objects."""
    if blank(text):
        return []
    errors = []
    for item in re.split(r"[,;]", text):
        tokens = [token.strip("`()") for token in item.split()]
        if not tokens:
            continue
        code_words: list[str] = []
        entry: dict = {}
        for token in tokens:
            if token.isdigit():
                entry["status"] = int(token)
            elif token.lower() in ("retryable", "retry", "retriable"):
                entry["retryable"] = True
            elif "status" not in entry:
                code_words.append(token)
        # Words before the status form the code, so message text such as "Not Found 404"
        # stays visible as a code with a space instead of silently becoming "Not".
        entry["code"] = " ".join(code_words)
        errors.append(entry)
    return errors


def parse_downstream_cell(text: str) -> list[dict]:
    if blank(text):
        return []
    calls = []
    for item in text.split(";"):
        if not item.strip():
            continue
        words, pairs = key_values(item)
        call: dict = {"name": " ".join(words).strip("`")}
        if "timeout" in pairs:
            call["timeout"] = pairs["timeout"]
        if "retries" in pairs:
            call["retries"] = pairs["retries"]
        if "backoff" in pairs:
            call["backoff"] = pairs["backoff"].replace("+", " ")
        if "idempotent" in pairs:
            call["idempotent"] = pairs["idempotent"]
        calls.append(call)
    return calls


def parse_pagination_cell(text: str) -> dict | None:
    if blank(text):
        return None
    words, pairs = key_values(text)
    page: dict = {"style": " ".join(words)}
    if "max" in pairs:
        page["max_limit"] = pairs["max"]
    if "default" in pairs:
        page["default_limit"] = pairs["default"]
    if "order" in pairs:
        page["order"] = [part for part in pairs["order"].split(",") if part]
    return page


def parse_publishes_cell(text: str) -> list[dict]:
    if blank(text):
        return []
    out = []
    for item in text.split(";"):
        if not item.strip():
            continue
        words, pairs = key_values(item)
        out.append({"topic": " ".join(words).strip("`"), "delivery": pairs.get("delivery", "")})
    return out


HEADER_ALIASES = {
    "id": "id", "operation": "id", "name": "id", "op": "id",
    "method": "method", "path": "path", "route": "path", "kind": "kind", "type": "kind",
    "auth": "auth", "authentication": "auth", "authn": "auth",
    "object_authz": "object_authz", "object_authorisation": "object_authz",
    "object_authorization": "object_authz", "object_level_authz": "object_authz",
    "object_level_authorisation": "object_authz", "object_level_authorization": "object_authz",
    "authz": "object_authz", "authorisation": "object_authz", "authorization": "object_authz",
    "validation": "validation", "schema": "validation", "validation_schema": "validation",
    "unknown_fields": "unknown_fields", "idempotency": "idempotency",
    "concurrency": "concurrency", "concurrency_control": "concurrency",
    "errors": "errors", "error_codes": "errors",
    "downstream": "downstream", "downstream_calls": "downstream", "calls": "downstream",
    "pagination": "pagination", "deadline": "deadline", "publishes": "publishes",
    "messages": "publishes", "events": "publishes", "transaction": "transaction",
}


def header_key(cell: str) -> str:
    norm = re.sub(r"[^a-z0-9]+", "_", cell.strip().strip("*`").lower()).strip("_")
    return HEADER_ALIASES.get(norm, norm)


def split_row(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    cells = re.split(r"(?<!\\)\|", body)
    return [cell.replace("\\|", "|").strip() for cell in cells]


def parse_markdown(text: str) -> list[dict]:
    lines = text.splitlines()
    for index, line in enumerate(lines[:-1]):
        if not line.strip().startswith("|"):
            continue
        headers = [header_key(cell) for cell in split_row(line)]
        separator = lines[index + 1].strip()
        if "method" not in headers or "path" not in headers:
            continue
        if not re.match(r"^\|?\s*:?-{3,}", separator):
            continue
        operations = []
        for row in lines[index + 2:]:
            if not row.strip().startswith("|"):
                break
            cells = split_row(row)
            raw = {headers[i]: cells[i] if i < len(cells) else "" for i in range(len(headers))}
            op: dict = {k: v for k, v in raw.items() if k not in ("errors", "downstream", "pagination", "publishes")}
            if "errors" in raw:
                op["errors"] = parse_errors_cell(raw["errors"]) if not blank(raw["errors"]) else raw["errors"]
            if "downstream" in raw:
                op["downstream"] = parse_downstream_cell(raw["downstream"])
            if "pagination" in raw:
                op["pagination"] = parse_pagination_cell(raw["pagination"])
            if "publishes" in raw:
                op["publishes"] = parse_publishes_cell(raw["publishes"])
            operations.append(op)
        if operations:
            return operations
    raise InputError("no Markdown table with 'method' and 'path' columns and at least one row")


def load(path: Path, fmt: str | None) -> list[dict]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if fmt is None:
        fmt = "markdown" if path.suffix.lower() in (".md", ".markdown") else "json"
    if fmt == "markdown":
        return parse_markdown(text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise InputError(f"invalid JSON: {exc}") from exc
    operations = data.get("operations") if isinstance(data, dict) else data
    if not isinstance(operations, list) or not operations:
        raise InputError("JSON must be a non-empty list of operations or an object with 'operations'")
    return operations


# ---------------------------------------------------------------- checks


class Report:
    def __init__(self) -> None:
        self.findings: list[dict] = []

    def error(self, op: str, message: str) -> None:
        self.findings.append({"severity": "error", "operation": op, "message": message})

    def warn(self, op: str, message: str) -> None:
        self.findings.append({"severity": "warning", "operation": op, "message": message})


def kind_of(op: dict, method: str, path: str) -> str:
    kind = str(op.get("kind") or "").strip().lower()
    if kind in KINDS:
        return kind
    segments = [s for s in path.split("?")[0].split("/") if s]
    last_is_param = bool(segments) and bool(PARAM_SEGMENT.match(segments[-1]))
    if method in SAFE:
        return "read" if last_is_param or not segments else "list"
    return {"POST": "create", "PUT": "update", "PATCH": "update", "DELETE": "delete"}.get(method, "action")


def has_object_param(path: str) -> bool:
    return any(PARAM_SEGMENT.match(s) for s in path.split("/") if s)


def idempotency_state(value: object) -> str:
    """Return 'mechanism', 'justified', 'vague' or 'missing'."""
    if isinstance(value, dict):
        if not blank(value.get("mechanism")) or not blank(value.get("key")):
            return "mechanism"
        if not blank(value.get("justification")):
            return "justified"
        return "vague"
    if blank(value):
        return "missing"
    text = str(value)
    if JUSTIFIED_NONE.match(text):
        return "justified"
    if IDEMPOTENCY_MECHANISM.search(text):
        return "mechanism"
    return "vague"


def check_idempotency(name: str, op: dict, method: str, rep: Report) -> bool:
    """Check the idempotency decision; return True when the operation is idempotent."""
    value = op.get("idempotency")
    state = idempotency_state(value)
    if method in UNSAFE_NON_IDEMPOTENT:
        if state == "missing":
            rep.error(name, f"{method} is not idempotent by HTTP semantics; give an idempotency mechanism "
                      "(for example an Idempotency-Key header) or 'not required: <reason>'")
        elif state == "vague":
            rep.error(name, "idempotency names no mechanism (key, natural key, deduplication) and no justification")
        if isinstance(value, dict) and state == "mechanism":
            for field, why in (("scope", "which principal or tenant a key belongs to"),
                               ("retention", "how long keys are kept (the deduplication window)"),
                               ("on_mismatch", "what a reused key with a different payload returns")):
                if blank(value.get(field)):
                    rep.warn(name, f"idempotency has no '{field}': say {why}")
        return state == "mechanism"
    if method in WRITES and state == "missing":
        rep.warn(name, f"{method} is idempotent by HTTP semantics, but side effects may not be; "
                 "say why a repeat is safe ('natural: ...')")
    return state != "justified"


def check_concurrency(name: str, op: dict, method: str, rep: Report) -> None:
    if method not in WRITES:
        return
    value = op.get("concurrency")
    text = value if isinstance(value, str) else json.dumps(value) if isinstance(value, dict) else ""
    if blank(value):
        rep.error(name, "write has no concurrency control; say how a lost update or duplicate is prevented "
                  "(version check, If-Match, unique constraint, row lock, conditional update)")
        return
    if JUSTIFIED_NONE.match(text):
        rep.warn(name, "concurrency control waived; confirm two concurrent calls cannot lose or duplicate data")
        return
    if LAST_WRITE_WINS.search(text):
        rep.warn(name, "last-write-wins discards a concurrent update silently; confirm that is acceptable")
        return
    if VAGUE_CONCURRENCY.match(text):
        rep.error(name, f"concurrency '{text.strip()}' names no mechanism; a transaction at the default "
                  "isolation level does not stop a lost update")
        return
    if not CONCURRENCY_MECHANISM.search(text):
        rep.error(name, f"concurrency '{text.strip()}' names no recognisable mechanism")


def check_auth(name: str, op: dict, method: str, path: str, rep: Report) -> None:
    auth = op.get("auth")
    authz = op.get("object_authz")
    if blank(auth):
        rep.error(name, "missing 'auth': who may call this operation (or 'public: <reason>')")
    public = isinstance(auth, str) and bool(PUBLIC.match(auth))
    if public and method in WRITES:
        rep.warn(name, "unauthenticated write; confirm abuse controls (rate limit, captcha, signed link)")
    if has_object_param(path) and not public:
        if blank(authz):
            rep.error(name, "path has an object id but no object-level authorisation rule "
                      "(who may act on which object)")
        elif isinstance(authz, str) and (VAGUE_OBJECT_AUTHZ.match(authz)
                                         or (isinstance(auth, str) and authz.strip().lower() == auth.strip().lower())):
            rep.error(name, f"object-level rule '{authz.strip()}' only restates authentication; name the "
                      "ownership or role check made on the loaded object (broken object-level authorisation)")
    elif not public and (method in WRITES or op.get("_kind") == "list"):
        what = "which rows the caller may see" if method in SAFE else "which tenant or owner the data belongs to"
        if blank(authz):
            rep.warn(name, f"no object-level rule; say {what}")
        elif isinstance(authz, str) and VAGUE_OBJECT_AUTHZ.match(authz):
            rep.warn(name, f"object-level rule '{authz.strip()}' only restates authentication; say {what}")


def check_validation(name: str, op: dict, method: str, rep: Report) -> None:
    validation = op.get("validation")
    if method in WITH_BODY and blank(validation):
        rep.error(name, "missing 'validation': the schema that parses the request at the trust boundary")
    elif method in SAFE and blank(validation) and op.get("_kind") == "list":
        rep.warn(name, "list has no validation reference for its query parameters (filters, limit, cursor)")
    if isinstance(validation, str) and VALIDATION_PERMISSIVE.search(validation) and method in WRITES:
        rep.error(name, "validation lets unknown fields through on a write (mass assignment)")
    unknown = op.get("unknown_fields")
    if method in WITH_BODY:
        if blank(unknown):
            rep.warn(name, "say what happens to unknown request fields ('reject' prevents mass assignment)")
        elif UNKNOWN_ALLOWED.match(str(unknown)):
            rep.error(name, "unknown request fields are accepted on a write (mass assignment)")
        elif UNKNOWN_STRIPPED.match(str(unknown)):
            rep.warn(name, "unknown fields are stripped silently; rejecting them surfaces client mistakes")
        elif not UNKNOWN_REJECTED.match(str(unknown)):
            rep.warn(name, f"unknown_fields '{unknown}' is not one of reject, strip or allow")


def check_errors(name: str, op: dict, method: str, idempotent: bool,
                 code_status: dict[str, tuple[int, str]], rep: Report) -> None:
    errors = op.get("errors")
    if blank(errors):
        rep.error(name, "missing 'errors': the stable error codes a client can receive")
        return
    if not isinstance(errors, list):
        rep.error(name, "'errors' must be a list of {code, status, retryable}")
        return
    statuses = set()
    seen_codes = set()
    for index, entry in enumerate(errors):
        if not isinstance(entry, dict):
            rep.error(name, f"errors[{index}] must be an object with code and status")
            continue
        code = str(entry.get("code") or "").strip()
        status = as_int(entry.get("status"))
        label = code or f"errors[{index}]"
        if not code:
            rep.error(name, f"errors[{index}] has no code")
        elif not CODE_RE.match(code):
            rep.error(name, f"error code '{code}' is not a stable identifier (no spaces or message text)")
        if code in seen_codes:
            rep.error(name, f"error code '{code}' is listed twice")
        seen_codes.add(code)
        if status is None or not 400 <= status <= 599:
            rep.error(name, f"{label}: status must be an HTTP error status 400-599")
            continue
        statuses.add(status)
        if code and code in code_status and code_status[code][0] != status:
            other_status, other_op = code_status[code]
            rep.warn(name, f"error code '{code}' maps to {status} here but {other_status} in {other_op}; "
                     "keep one meaning per code")
        elif code:
            code_status.setdefault(code, (status, name))
        retryable = as_bool(entry.get("retryable"))
        if retryable and status in NOT_RETRYABLE_STATUS:
            rep.error(name, f"{label} ({status}) is marked retryable, but repeating the same request "
                      "cannot change that outcome")
        if retryable and method in WRITES and not idempotent:
            rep.error(name, f"{label} is retryable but the operation is not idempotent; a retry after an "
                      "unknown outcome can apply the effect twice")
    if method in WITH_BODY and not statuses & {400, 422}:
        rep.warn(name, "no validation error (400 or 422) declared for a request body")
    if op.get("_object") and not statuses & {403, 404}:
        rep.warn(name, "no not-found or forbidden error (404 or 403) declared for an object lookup")
    concurrency = op.get("concurrency")
    if (method in WRITES and isinstance(concurrency, str) and not blank(concurrency)
            and CONCURRENCY_MECHANISM.search(concurrency) and not VAGUE_CONCURRENCY.match(concurrency)
            and not JUSTIFIED_NONE.match(concurrency) and not LAST_WRITE_WINS.search(concurrency)
            and not statuses & {409, 412, 428}):
        rep.warn(name, "concurrency control is declared but no conflict error (409, 412 or 428) is")


def check_pagination(name: str, op: dict, kind: str, rep: Report) -> None:
    if kind != "list":
        return
    page = op.get("pagination")
    if blank(page) or not isinstance(page, dict):
        rep.error(name, "list operation has no pagination: give a style and a maximum page size")
        return
    max_limit = as_int(page.get("max_limit"))
    default = as_int(page.get("default_limit"))
    if max_limit is None or max_limit <= 0:
        rep.error(name, "list operation has no maximum page size (max_limit); a caller can ask for everything")
    elif max_limit > 1000:
        rep.warn(name, f"max_limit {max_limit} is large; check response size and query cost")
    if default is None:
        rep.warn(name, "no default page size (default_limit)")
    elif max_limit and default > max_limit:
        rep.error(name, f"default_limit {default} is above max_limit {max_limit}")
    if blank(page.get("style")):
        rep.warn(name, "pagination style not stated (cursor or offset)")
    order = page.get("order")
    if blank(order):
        rep.warn(name, "no stable order stated; pages can skip or repeat rows")
    else:
        keys = order if isinstance(order, list) else [part for part in str(order).split(",")]
        last = str(keys[-1]).strip().lower() if keys else ""
        if "id" not in re.split(r"[^a-z0-9]+", last) and not last.endswith("_id"):
            rep.warn(name, f"order {keys} has no unique tie-breaker last (for example id); "
                     "equal sort keys can skip or repeat rows between pages")


def check_downstream(name: str, op: dict, method: str, rep: Report) -> None:
    calls = op.get("downstream") or []
    if not isinstance(calls, list):
        rep.error(name, "'downstream' must be a list of calls")
        return
    deadline = duration_ms(first(op, "deadline_ms", "deadline"))
    if calls and deadline is None:
        rep.warn(name, "downstream calls but no overall deadline for the operation (deadline_ms)")
    budget = 0.0
    for index, call in enumerate(calls):
        if not isinstance(call, dict):
            rep.error(name, f"downstream[{index}] must be an object")
            continue
        label = f"downstream '{call.get('name') or index}'"
        if blank(call.get("name")):
            rep.error(name, f"downstream[{index}] has no name")
        timeout = duration_ms(first(call, "timeout_ms", "timeout"))
        if timeout is None:
            rep.error(name, f"{label} has no timeout; one slow dependency can hold every worker")
        retries = as_int(call.get("retries"))
        if retries is None:
            rep.error(name, f"{label} has no retry policy (retries: 0 is a valid answer)")
            retries = 0
        backoff = str(call.get("backoff") or "")
        idempotent = as_bool(call.get("idempotent"))
        if retries > 0:
            if not BACKOFF.search(backoff):
                rep.error(name, f"{label} retries with no backoff; immediate retries add load to a failing service")
            elif not JITTER.search(backoff):
                rep.warn(name, f"{label} backs off without jitter; synchronised retries arrive in waves")
            if idempotent is False:
                rep.error(name, f"{label} retries a call that is not idempotent; pass an idempotency key "
                          "or do not retry")
            elif idempotent is None:
                rep.warn(name, f"{label} retries; say whether the call is idempotent or carries a key")
            if retries > 5:
                rep.warn(name, f"{label} retries {retries} times; retries at several layers multiply")
        if method in SAFE and idempotent is False:
            rep.error(name, f"{method} calls {label}, which is not idempotent; a safe method must not cause effects")
        if timeout is not None:
            budget += timeout * (retries + 1)
    if deadline is not None and budget > deadline:
        rep.error(name, f"downstream timeouts times attempts add up to {budget:.0f} ms, above the "
                  f"{deadline:.0f} ms deadline; lower timeouts or retries, or pass a shrinking deadline")


def check_publishes(name: str, op: dict, method: str, rep: Report) -> None:
    publishes = op.get("publishes") or []
    if not isinstance(publishes, list):
        rep.error(name, "'publishes' must be a list")
        return
    for index, message in enumerate(publishes):
        if not isinstance(message, dict):
            rep.error(name, f"publishes[{index}] must be an object with topic and delivery")
            continue
        topic = message.get("topic") or index
        if method in SAFE:
            rep.error(name, f"{method} publishes '{topic}'; a safe method must not cause effects")
        elif not SAFE_DELIVERY.search(str(message.get("delivery") or "")):
            rep.error(name, f"'{topic}' is published outside the write's transaction; a crash between "
                      "commit and publish loses or invents the message (use an outbox)")


def check_operations(operations: list) -> list[dict]:
    rep = Report()
    seen: dict[tuple[str, str], str] = {}
    ids: set[str] = set()
    code_status: dict[str, tuple[int, str]] = {}
    for index, op in enumerate(operations):
        if not isinstance(op, dict):
            rep.error(f"operations[{index}]", "operation must be an object")
            continue
        method = str(op.get("method") or "").strip().upper()
        path = str(op.get("path") or "").strip()
        name = str(op.get("id") or f"{method} {path}".strip() or f"operations[{index}]")
        if method not in METHODS:
            rep.error(name, f"method '{op.get('method')}' is not one of {', '.join(sorted(METHODS))}")
            continue
        if blank(path):
            rep.error(name, "missing 'path'")
            continue
        if op.get("id"):
            if op["id"] in ids:
                rep.error(name, "operation id is used twice")
            ids.add(op["id"])
        signature = (method, re.sub(r"\{[^}]+\}|:[A-Za-z_]\w*|<[^>]+>", "{}", path))
        if signature in seen:
            rep.error(name, f"duplicates {seen[signature]} ({method} {path})")
        seen[signature] = name
        kind = kind_of(op, method, path)
        op = dict(op, _kind=kind, _object=has_object_param(path))
        check_auth(name, op, method, path, rep)
        check_validation(name, op, method, rep)
        idempotent = check_idempotency(name, op, method, rep)
        check_concurrency(name, op, method, rep)
        check_errors(name, op, method, idempotent, code_status, rep)
        check_pagination(name, op, kind, rep)
        check_downstream(name, op, method, rep)
        check_publishes(name, op, method, rep)
    return rep.findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check an operations design (JSON or Markdown table) for missing or contradictory "
        "decisions: auth, object-level authorisation, validation, idempotency, concurrency, "
        "errors, downstream timeouts and retries, pagination and message delivery.",
        epilog="Exit codes: 0 nothing fails, 1 findings fail, 2 unreadable or invalid input.",
    )
    parser.add_argument("design", help="path to the operations file (.json, or .md with a table)")
    parser.add_argument("--format", choices=("json", "markdown"), help="override detection by extension")
    parser.add_argument("--strict", action="store_true", help="fail on warnings as well as errors")
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    args = parser.parse_args(argv)
    try:
        operations = load(Path(args.design), args.format)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    findings = check_operations(operations)
    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = len(findings) - errors
    failed = errors > 0 or (args.strict and warnings > 0)
    if args.json:
        print(json.dumps({"ok": not failed, "operations": len(operations), "errors": errors,
                          "warnings": warnings, "findings": findings}, indent=2))
    else:
        for f in findings:
            tag = "ERROR" if f["severity"] == "error" else "WARN "
            print(f"{tag} {f['operation']}: {f['message']}")
        print(f"{len(operations)} operation(s): {errors} error(s), {warnings} warning(s)"
              + (" [strict]" if args.strict else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
