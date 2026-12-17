#!/usr/bin/env python3
# Adapted from Lelekhoa1812/Liam-SKILL.MD (skills/observability-audit/scripts/log_scan.py,
# rev 91ccbeb191103efc82cc5c86802b691f188d383b), MIT License.
# Copyright (c) 2026 Lelekhoa1812; Orbyn adaptations by Anh Dang and contributors.
# See LICENSE-liam-skill-md.txt in this directory for the full MIT license text.
"""Scan source files for logging calls that leak secrets, personal data or whole objects.

Standard library only (Python 3.8+). Makes no network calls and writes nothing: results go
to stdout only. Reads files under the target path. Symbolic links are not followed.

Rules (each finding names one rule):
  SENSITIVE_IN_LOG   a logging or print call whose arguments name a secret or personal-data
                     identifier (password, token, cookie, email, phone and similar). Names are
                     matched on identifier parts, and text inside plain string literals is ignored.
  UNSTRUCTURED_PRINT ad-hoc output (print, console.log, System.out, fmt.Print, puts,
                     Console.WriteLine) in non-test source. Test files are skipped for this rule.
  WHOLE_OBJECT       a logging call that passes a whole request or response object, or its
                     headers, body or cookies (req.headers, request.body, r.Header, ...).

Logging calls are recognised per language by the explicit patterns in LOG_CALLS and
ADHOC_OUTPUT below. Only the first recognised call on a line is checked, and a call that
spans several lines is checked on its first line only. Matching is a heuristic: it finds
leads for a reviewer, and a reviewer decides whether each one is a real leak.

Values are never printed. Each snippet is the source line with secret-looking literals and
sensitive assignments masked, truncated to 160 characters.

Usage:
    python3 log_scan.py <path> [--json] [--exclude GLOB]...

Exit codes: 0 no findings, 1 one or more findings, 2 usage error (bad path or flag).
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from pathlib import Path as Path_
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

MAX_FILE_BYTES = 1_000_000
MAX_SNIPPET = 160
SKIP_DIRS = {"node_modules", "vendor", ".git", "dist", "build"}
LANG_BY_EXT = {
    ".py": "python", ".js": "javascript", ".ts": "javascript", ".mjs": "javascript",
    ".cjs": "javascript", ".jsx": "javascript", ".tsx": "javascript",
    ".go": "go", ".java": "java", ".rb": "ruby", ".cs": "csharp",
}
TEST_DIR_NAMES = {"test", "tests", "__tests__"}
TEST_FILE_RE = re.compile(r"(_test\.|\.test\.|\.spec\.|^test_)")

# Logging calls, per language. The call token is matched; the arguments are what follows it.
LOG_CALLS: Dict[str, "re.Pattern[str]"] = {
    "python": re.compile(r"(?<![\w.])(?:self\.)?(?:logger|logging|log|_log|_logger|LOGGER|LOG)\.(?:debug|info|warning|warn|error|exception|critical|fatal|log)\("),
    "javascript": re.compile(r"(?<![\w.])(?:console\.(?:log|info|warn|error|debug|trace)|(?:this\.)?(?:logger|log)\.(?:trace|debug|info|warn|error|fatal|log))\("),
    "go": re.compile(r"(?<![\w.])(?:log\.(?:Print|Printf|Println|Fatal|Fatalf|Fatalln|Panic|Panicf|Panicln)|(?:slog|logger|zlog)\.(?:Debug|Info|Warn|Error)\w*)\("),
    "java": re.compile(r"(?<![\w.])(?:this\.)?(?:log|logger|LOG|LOGGER)\.(?:trace|debug|info|warn|error|fatal)\("),
    "ruby": re.compile(r"(?<![\w.])(?:Rails\.logger|logger)\.(?:debug|info|warn|error|fatal)\("),
    "csharp": re.compile(r"(?<![\w.])_?(?:logger|Logger|log|Log)\.(?:Log(?:Trace|Debug|Information|Warning|Error|Critical)|Trace|Debug|Information|Warning|Error|Fatal|Verbose)\("),
}
# Ad-hoc output, per language (UNSTRUCTURED_PRINT). These calls are also checked by the other two rules.
ADHOC_OUTPUT: Dict[str, "re.Pattern[str]"] = {
    "python": re.compile(r"(?<![\w.])print\("),
    "javascript": re.compile(r"console\.(?:log|info|warn|error|debug)\("),
    "go": re.compile(r"(?<![\w.])fmt\.(?:Print|Println|Printf)\("),
    "java": re.compile(r"System\.(?:out|err)\.(?:print|println|printf)\("),
    "ruby": re.compile(r"(?<![\w.])puts\b"),
    "csharp": re.compile(r"Console\.(?:Write|WriteLine)\("),
}
# Sensitive names are matched against identifier parts, never raw substrings: "authToken" and
# "API_KEY" match, "tokenizer" does not. Words inside a plain string literal are not identifiers
# ("password reset email sent" logs no password); interpolated expressions in f-strings, template
# literals and similar are kept, because they put a real value into the message.
SENSITIVE_PARTS = {
    "password", "passwd", "secret", "token", "authorization", "cookie", "ssn", "cvv", "email",
    "phone", "dob",
}
SENSITIVE_PAIRS = {
    ("api", "key"): "api_key", ("credit", "card"): "credit_card", ("card", "number"): "card_number",
    ("e", "mail"): "email", ("date", "of"): "date_of_birth",
}
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
CAMEL_PART = re.compile(r"[A-Z]+(?=[A-Z][a-z]|[0-9]|$)|[A-Z]?[a-z]+|[0-9]+")
STRING_LITERAL = re.compile(r"""(?P<prefix>[A-Za-z$@]{0,2})(?P<q>["'`])(?P<body>(?:\\.|(?!(?P=q))[^\\])*)(?P=q)""")
INTERPOLATION = re.compile(r"\$\{([^}]*)\}|#\{([^}]*)\}|\{([^{}]*)\}")
WHOLE_OBJECT_RE = re.compile(
    r"(?<![\w.])(?:req|request|res|response)\s*(?=[,)\]}]|$)"
    r"|\b(?:req|request|res|response)\.(?:headers|body|cookies|rawHeaders|POST|GET|COOKIES|META)\b"
    r"|\bctx\.Request\b|\br\.(?:Header|Body|Form|PostForm)\b"
)
GO_BARE_R = re.compile(r"(?<![\w.])r\s*(?=[,)]|$)")
SECRET_SHAPE = re.compile(
    r"AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|sk_(?:live|test)_[A-Za-z0-9]{8,}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_.-]*"
)
QUOTED = re.compile(r"(['\"`])((?:\\.|(?!\1)[^\\\n])*?)\1")
SENSITIVE_ASSIGN = re.compile(
    r"(?i)((?:password|passwd|secret|token|api[_-]?key|authorization|cookie)\w*\s*[:=]\s*)"
    r"(?:(?P<q>['\"])(?:\\.|(?!(?P=q))[^\\\n])*(?P=q)|[^\s,'\")]+)"
)
BEARER = re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]+")
COMMENT_START = ("#", "//", "/*", "*")


def mask(line: str) -> str:
    """Mask secret-looking literals and sensitive assignments before anything is shown."""
    def literal(match: "re.Match[str]") -> str:
        body = match.group(2)
        if len(body) >= 16:
            mixed = re.search(r"[A-Za-z]", body) and re.search(r"\d", body)
            long_token = re.fullmatch(r"[A-Za-z0-9+/=_.-]{20,}", body)
            if SECRET_SHAPE.search(body) or (long_token and mixed):
                return match.group(1) + "***MASKED***" + match.group(1)
        return match.group(0)

    def assign(match: "re.Match[str]") -> str:
        quote = match.group("q") or ""
        return match.group(1) + quote + "***MASKED***" + quote

    masked = QUOTED.sub(literal, line)
    masked = SECRET_SHAPE.sub("***MASKED***", masked)
    masked = BEARER.sub("Bearer ***MASKED***", masked)
    return SENSITIVE_ASSIGN.sub(assign, masked)


def snippet_of(line: str) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]", " ", mask(line.strip()))
    return text if len(text) <= MAX_SNIPPET else text[: MAX_SNIPPET - 3] + "..."


def code_part(args: str, lang: str) -> str:
    """The call's arguments with plain string text removed and interpolated expressions kept."""
    def keep_expressions(match: "re.Match[str]") -> str:
        prefix, quote = match.group("prefix").lower(), match.group("q")
        interpolating = ("f" in prefix or "$" in prefix or quote == "`"
                         or (lang == "ruby" and quote == '"'))
        if not interpolating:
            return " "
        found = [next(g for g in m.groups() if g is not None) for m in INTERPOLATION.finditer(match.group("body"))]
        return " " + " ".join(found) + " "
    return STRING_LITERAL.sub(keep_expressions, args)


def sensitive_names(code: str) -> List[str]:
    found = set()
    for ident in IDENT.findall(code):
        parts = [p.lower() for chunk in ident.split("_") for p in CAMEL_PART.findall(chunk)]
        for i, part in enumerate(parts):
            stem = part[:-1] if part.endswith("s") and part[:-1] in SENSITIVE_PARTS else part
            if stem in SENSITIVE_PARTS:
                found.add(stem)
            if i + 1 < len(parts) and (part, parts[i + 1]) in SENSITIVE_PAIRS:
                found.add(SENSITIVE_PAIRS[(part, parts[i + 1])])
    return sorted(found)


def is_test_file(rel: str) -> bool:
    parts = rel.replace("\\", "/").split("/")
    return any(part in TEST_DIR_NAMES for part in parts[:-1]) or bool(TEST_FILE_RE.search(parts[-1]))


def iter_files(root: Path_, excludes: Sequence[str]) -> Iterator[Tuple[Path_, str]]:
    """Yield (absolute path, path relative to the scan root), skipping excluded and generated dirs."""
    if root.is_file():
        rel = root.name
        if not any(fnmatch.fnmatch(rel, g) for g in excludes):
            yield root, rel
        return
    for dirpath, dirnames, filenames in os.walk(str(root), followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            full = Path_(dirpath) / name
            rel = os.path.relpath(str(full), str(root))
            if os.path.islink(str(full)):
                continue
            if any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(name, g) for g in excludes):
                continue
            yield full, rel


def scan_line(lang: str, line: str, rel: str, lineno: int) -> List[dict]:
    stripped = line.strip()
    if not stripped or stripped.startswith(COMMENT_START):
        return []
    findings: List[dict] = []
    log_match = LOG_CALLS[lang].search(line) if lang in LOG_CALLS else None
    adhoc_match = ADHOC_OUTPUT[lang].search(line) if lang in ADHOC_OUTPUT else None
    call = log_match or adhoc_match
    if call is None:
        return []

    args = line[call.end():]
    code = code_part(args, lang)
    if adhoc_match is not None and not is_test_file(rel):
        findings.append(_finding(rel, lineno, line, "UNSTRUCTURED_PRINT",
                                 "ad-hoc output in non-test source: use the structured logger"))
    idents = sensitive_names(code)
    if idents:
        findings.append(_finding(rel, lineno, line, "SENSITIVE_IN_LOG",
                                 "call arguments name a sensitive identifier: " + ", ".join(idents)))
    whole = WHOLE_OBJECT_RE.search(code) or (lang == "go" and GO_BARE_R.search(code))
    if whole:
        findings.append(_finding(rel, lineno, line, "WHOLE_OBJECT",
                                 "call passes a whole request or response object, or its headers, body or cookies"))
    return findings


def _finding(rel: str, lineno: int, line: str, rule: str, reason: str) -> dict:
    return {"path": rel.replace("\\", "/"), "line": lineno, "rule": rule,
            "reason": reason, "snippet": snippet_of(line)}


def scan(target: Path_, excludes: Sequence[str]) -> Tuple[List[dict], int]:
    findings: List[dict] = []
    scanned = 0
    for full, rel in iter_files(target, excludes):
        lang = LANG_BY_EXT.get(full.suffix.lower())
        if lang is None:
            continue
        try:
            if full.stat().st_size > MAX_FILE_BYTES:
                continue
            text = full.read_bytes().decode("utf-8", errors="replace")
        except OSError:
            continue
        scanned += 1
        for lineno, line in enumerate(text.splitlines(), start=1):
            findings.extend(scan_line(lang, line, rel, lineno))
    findings.sort(key=lambda f: (f["path"], f["line"], f["rule"]))
    return findings, scanned


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Find logging calls that may leak secrets, personal data or whole request objects. "
                    "Reports leads only; values are never printed. Writes nothing.",
        epilog="Exit codes: 0 no findings, 1 findings, 2 usage error.")
    parser.add_argument("path", help="file or directory to scan")
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    parser.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                        help="skip paths matching a glob (repeatable), for example 'fixtures/*'")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    target = Path_(args.path)
    if not target.exists():
        print(f"error: path does not exist: {args.path}", file=sys.stderr)
        return 2
    findings, scanned = scan(target, args.exclude)
    if args.json:
        print(json.dumps({"scanned_files": scanned, "findings": findings}, indent=2))
    else:
        for f in findings:
            print(f"{f['path']}:{f['line']}: {f['rule']}: {f['reason']}")
            print(f"    {f['snippet']}")
        print(f"scanned {scanned} source files, {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
