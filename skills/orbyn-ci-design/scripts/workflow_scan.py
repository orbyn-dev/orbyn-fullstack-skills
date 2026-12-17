#!/usr/bin/env python3
# Adapted from Lelekhoa1812/Liam-SKILL.MD (MIT, rev 91ccbeb191103efc82cc5c86802b691f188d383b)
# Copyright (c) 2026 Lelekhoa1812; Orbyn adaptations by Anh Dang and contributors.
# License: MIT (see LICENSE-liam-skill-md.txt alongside this script).
"""Read-only supply-chain scanner for GitHub Actions workflow files.

Standard library only (Python 3.8+). It never runs, installs, fetches or
queries anything. It reads .github/workflows/*.yml and *.yaml under a
repository path (or one workflow file) and writes a report to stdout. The only
file it writes is the report given with --out.

It prints rule IDs, file names and line numbers. It never prints the text of
the workflow line that caused a finding, so a secret value in a file is not
echoed into the report.

LIMITS (read before trusting a clean result):
  * The parser is line-based, not a YAML parser. It reads block mappings,
    block sequences, quoted scalars, block scalars (| and >) and flat flow
    lists such as [a, b]. Other flow collections, anchors (&), aliases (*),
    merge keys (<<) and multi-line plain scalars are not resolved. Anchors and
    flow maps are reported as PARSER-LIMIT notes. Structure it cannot read is
    reported as NOT-SCANNED (high), so the file is treated as unaudited.
  * One file at a time. Reusable workflows, composite actions, repository
    settings, branch protection, environment reviewers and cloud trust
    policies are not visible here. Check them against the consuming project's
    repository settings and the orbyn-ci-design trust-boundary guidance.
  * Some rules are name-based heuristics: which event fields are
    attacker-controlled, which secret inputs look like cloud keys, and which
    runner labels are self-hosted. They produce false positives and misses.

Exit codes: 0 no finding at or above --fail-on
            1 at least one finding at or above --fail-on
            2 usage error (bad path, bad option, unwritable --out)
            3 nothing to scan (no workflow files found)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
MAX_FILE_BYTES = 2 * 1024 * 1024
SHA_RE = re.compile(r"[0-9a-f]{40}")
DOCKER_DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}$")
# Disjoint loop matching ${{ ... }} across lines without backtracking.
EXPR_RE = re.compile(r"\$\{\{([^}]*(?:\}(?!\})[^}]*)*)\}\}")
ECHO_RE = re.compile(r"\b(?:echo|printf|cat|tee)\b|set\s+-[a-z]*x")
# Event fields an outsider can write to: PR and issue text, comments, branch names, commit messages.
ATTACKER_RE = re.compile(
    r"\.(?:title|body|message|label|ref)\b|head_ref|head_branch|author\.(?:name|email)|\bpages\b"
)
# A pull_request_target checkout or script that uses the PR head (not the base).
PR_HEAD_RE = re.compile(r"pull_request\.head|head_ref")
WORKFLOW_RUN_HEAD_RE = re.compile(r"workflow_run\.head")
CLOUD_INPUT_KEY_RE = re.compile(
    r"access[-_]?key|secret[-_]?access|client[-_]?secret|service[-_]?account[-_]?key|credentials", re.I
)
CLOUD_ENV_RE = re.compile(r"^(?:AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY|ARM_CLIENT_SECRET|AZURE_CLIENT_SECRET)$")
PRIV_SCOPES = ("id-token", "contents", "packages", "deployments")
# Escape branches in double-quoted keys are disjoint; trailing spaces stay inside quoted branches only.
KEY_RE = re.compile(r'^("(?:[^"\\]|\\.)*"\s*|\'[^\']*\'\s*|[^\s:#\'"][^:#]*):(?:\s+(.*))?$')
ANCHOR_RE = re.compile(r"(?:^|[\s:-])&[A-Za-z0-9_-]+(?:\s|$)|:\s+\*[A-Za-z0-9_-]+\s*$")


class ParseError(Exception):
    def __init__(self, lineno: int, msg: str) -> None:
        super().__init__(msg)
        self.lineno = lineno
        self.msg = msg


class Map(dict):
    """A mapping node. keylines maps each key to its 1-based line number."""

    def __init__(self, lineno: int = 1) -> None:
        super().__init__()
        self.lineno = lineno
        self.keylines: Dict[str, int] = {}


class Seq(list):
    def __init__(self, lineno: int = 1) -> None:
        super().__init__()
        self.lineno = lineno


class Block(str):
    """A block scalar (| or >). Its first content line is the line after its key."""


@dataclass
class Finding:
    file: str
    line: int
    severity: str
    rule: str
    message: str


def strip_comment(s: str) -> str:
    s = s.strip()
    quote: Optional[str] = None
    escaped = False
    for i, ch in enumerate(s):
        if quote:
            if quote == '"' and escaped:
                escaped = False
            elif quote == '"' and ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or s[i - 1] in " \t"):
            return s[:i].rstrip()
    return s


def unquote(s: str) -> str:
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    return s


def flow_items(value: object) -> List[str]:
    """Return the names in a trigger list, runner list or mapping; accepts block or flat flow forms."""
    if isinstance(value, Seq):
        return [str(x) for x in value if x is not None]
    if isinstance(value, Map):
        return list(value.keys())
    if isinstance(value, str):
        v = value.strip()
        if v.startswith("[") and v.endswith("]"):
            return [unquote(x.strip()) for x in v[1:-1].split(",") if x.strip()]
        return [unquote(v)] if v else []
    return []


def as_map(value: object) -> Map:
    return value if isinstance(value, Map) else Map()


class Parser:
    def __init__(self, text: str) -> None:
        self.lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        self.pos = 0
        self.notes: List[Tuple[int, str]] = []

    @staticmethod
    def _indent(line: str) -> int:
        return len(line) - len(line.lstrip(" "))

    def _sig(self, pos: int) -> int:
        """Skip blank, comment-only and document-marker lines; reject tab indentation."""
        while pos < len(self.lines):
            line = self.lines[pos]
            lead = line[: len(line) - len(line.lstrip())]
            if "\t" in lead:
                raise ParseError(pos + 1, "tab used for indentation (YAML does not allow it)")
            s = line.strip()
            if s and not s.startswith("#") and s not in ("---", "..."):
                return pos
            pos += 1
        return pos

    def _scan_notes(self) -> None:
        for i, line in enumerate(self.lines):
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if ANCHOR_RE.search(s):
                self.notes.append((i + 1, "anchor or alias found; not resolved, lines may be misread"))
            if s.startswith("<<:"):
                self.notes.append((i + 1, "merge key found; not resolved, lines may be misread"))

    def parse(self) -> object:
        self._scan_notes()
        self.pos = self._sig(0)
        if self.pos >= len(self.lines):
            return Map(1)
        return self._node(self._indent(self.lines[self.pos]))

    def _node(self, indent: int) -> object:
        content = self.lines[self.pos].strip()
        if content == "-" or content.startswith("- "):
            return self._seq(indent)
        return self._map(indent)

    def _map(self, indent: int) -> Map:
        m = Map(self.pos + 1)
        while True:
            pos = self._sig(self.pos)
            self.pos = pos
            if pos >= len(self.lines):
                break
            line = self.lines[pos]
            ind = self._indent(line)
            content = line.strip()
            if ind < indent:
                break
            if ind > indent:
                raise ParseError(pos + 1, "unexpected indentation (multi-line plain scalar or unsupported layout)")
            if content == "-" or content.startswith("- "):
                break
            found = KEY_RE.match(content)
            if not found:
                raise ParseError(pos + 1, 'line is not a "key: value" pair')
            key = unquote(found.group(1).strip())
            rest = strip_comment(found.group(2) or "")
            # "key: &anchor" followed by a block: the anchor is noted by _scan_notes; the block still parses.
            rest = re.sub(r"^&[A-Za-z0-9_-]+\s*$", "", rest)
            m.keylines[key] = pos + 1
            self.pos = pos + 1
            if rest == "":
                nxt = self._sig(self.pos)
                if nxt < len(self.lines):
                    nind = self._indent(self.lines[nxt])
                    nc = self.lines[nxt].strip()
                    if nind > indent or (nind == indent and (nc == "-" or nc.startswith("- "))):
                        self.pos = nxt
                        m[key] = self._node(nind)
                        continue
                m[key] = None
            elif re.fullmatch(r"[|>][0-9+-]*", rest):
                m[key] = self._block(indent, pos)
            else:
                if rest.startswith("{"):
                    self.notes.append((pos + 1, "flow mapping not parsed; keys inside it are not checked"))
                m[key] = unquote(rest)
        return m

    def _block(self, parent_indent: int, header_pos: int) -> Block:
        out: List[str] = []
        j = header_pos + 1
        end = j
        base: Optional[int] = None
        while j < len(self.lines):
            raw = self.lines[j]
            if raw.strip() == "":
                out.append("")
                j += 1
                continue
            ind = self._indent(raw)
            if ind <= parent_indent:
                break
            if base is None:
                base = ind
            out.append(raw[base:] if ind >= base else raw.lstrip())
            j += 1
            end = j
        self.pos = end
        return Block("\n".join(out[: end - (header_pos + 1)]))

    def _seq(self, indent: int) -> Seq:
        s = Seq(self.pos + 1)
        while True:
            pos = self._sig(self.pos)
            self.pos = pos
            if pos >= len(self.lines):
                break
            line = self.lines[pos]
            ind = self._indent(line)
            content = line.strip()
            if ind != indent or not (content == "-" or content.startswith("- ")):
                break
            after = line[ind + 1 :]
            spaces = len(after) - len(after.lstrip(" "))
            item = after.strip()
            item_col = ind + 1 + spaces
            if item == "" or item.startswith("#"):
                nxt = self._sig(pos + 1)
                if nxt < len(self.lines) and self._indent(self.lines[nxt]) > indent:
                    self.pos = nxt
                    s.append(self._node(self._indent(self.lines[nxt])))
                else:
                    s.append(None)
                    self.pos = pos + 1
            elif KEY_RE.match(strip_comment(item)):
                # "- key: value" starts a mapping whose column is the key's column.
                self.lines[pos] = " " * item_col + after.lstrip(" ")
                self.pos = pos
                s.append(self._map(item_col))
            else:
                s.append(unquote(strip_comment(item)))
                self.pos = pos + 1
        return s


class WorkflowChecker:
    def __init__(self, rel: str, visibility: str, out: List[Finding]) -> None:
        self.rel = rel
        self.visibility = visibility
        self.out = out
        self.uses_total = 0
        self.uses_pinned = 0

    def add(self, line: int, severity: str, rule: str, message: str) -> None:
        self.out.append(Finding(self.rel, line, severity, rule, message))

    @staticmethod
    def _privileged(job: Map, root_perms: object) -> bool:
        perms = job["permissions"] if "permissions" in job else root_perms
        if perms == "write-all":
            return True
        if isinstance(perms, Map) and any(perms.get(s) == "write" for s in PRIV_SCOPES):
            return True
        return "environment" in job

    @staticmethod
    def _has_id_token(perms: object) -> bool:
        return isinstance(perms, Map) and perms.get("id-token") == "write"

    def run(self, doc: Map) -> None:
        triggers = set(flow_items(doc.get("on")))
        pr_target = "pull_request_target" in triggers
        workflow_run = "workflow_run" in triggers
        on_line = doc.keylines.get("on", 1)
        jobs = doc.get("jobs")
        if not isinstance(jobs, Map) or not jobs:
            self.add(1, "high", "NOT-SCANNED", "no jobs mapping found; this file is not audited")
            return

        root_perms = doc.get("permissions")
        all_jobs_scoped = all(isinstance(j, Map) and "permissions" in j for j in jobs.values())
        if "permissions" not in doc:
            if all_jobs_scoped:
                self.add(1, "info", "PERM-MISSING-TOP", "no top-level permissions; every job sets its own")
            else:
                self.add(1, "medium", "PERM-MISSING-TOP",
                         "no top-level permissions and not every job sets one; the token default "
                         "comes from repository settings, which this file does not show")
        elif root_perms == "write-all":
            self.add(doc.keylines["permissions"], "high", "PERM-WRITE-ALL",
                     "permissions: write-all grants every token scope to every job")
        elif isinstance(root_perms, Map) and any(root_perms.get(s) == "write" for s in PRIV_SCOPES):
            self.add(doc.keylines["permissions"], "low", "PERM-WRITE-TOP",
                     "a write scope at workflow level applies to every job; move it to the job that needs it")

        if self._has_id_token(root_perms) or any(
            isinstance(j, Map) and self._has_id_token(j.get("permissions")) for j in jobs.values()
        ):
            self.add(on_line, "info", "OIDC-PRESENT",
                     "id-token: write is granted (OIDC). This scan cannot see the cloud trust policy; "
                     "check its sub, aud and repository conditions separately")
        if pr_target:
            self.add(on_line, "medium", "PRT-PRESENT",
                     "pull_request_target runs in the base repository context, where secrets may be in scope; "
                     "review that no step runs PR code there")
        if workflow_run:
            self.add(on_line, "medium", "WORKFLOW-RUN-PRESENT",
                     "workflow_run runs after another workflow in the base repository context; "
                     "review that it does not run or check out code from the triggering run")

        self._check_env(as_map(doc.get("env")), doc.keylines.get("env", 1))
        for job_id, job in jobs.items():
            if not isinstance(job, Map):
                continue
            job_line = jobs.keylines.get(job_id, 1)
            if job.get("permissions") == "write-all":
                self.add(job.keylines["permissions"], "high", "PERM-WRITE-ALL",
                         "permissions: write-all on a job grants every token scope")
            priv = self._privileged(job, root_perms)
            if isinstance(job.get("uses"), str):
                self._check_uses(job["uses"], job.keylines.get("uses", job_line), priv)
            self._check_env(as_map(job.get("env")), job.keylines.get("env", job_line))
            if "self-hosted" in flow_items(job.get("runs-on")):
                if self.visibility == "public":
                    sev = "high"
                    note = "the repository is public (--repo-visibility public)"
                else:
                    sev = "medium"
                    note = "the file cannot show repository visibility; confirm the repository is not public"
                self.add(job.keylines.get("runs-on", job_line), sev, "RUNNER-SELF-HOSTED",
                         f"self-hosted runner; {note}")
            steps = job.get("steps")
            if isinstance(steps, Seq):
                for step in steps:
                    if isinstance(step, Map):
                        self._check_step(step, priv, pr_target, workflow_run)

    def _check_env(self, env: Map, line: int) -> None:
        for key, value in env.items():
            if isinstance(value, str) and "secrets." in value and CLOUD_ENV_RE.match(key):
                self.add(env.keylines.get(key, line), "high", "CLOUD-LONG-LIVED-KEY",
                         "a stored secret is used as a cloud credential env var; "
                         "prefer OIDC (id-token: write) with a scoped trust policy")

    def _check_uses(self, value: str, line: int, priv: bool) -> None:
        v = value.strip()
        if v.startswith("./") or v.startswith("../"):
            return
        self.uses_total += 1
        if v.startswith("docker://"):
            if DOCKER_DIGEST_RE.search(v):
                self.uses_pinned += 1
                return
            target, ref = v, ""
        else:
            target, _, ref = v.rpartition("@") if "@" in v else (v, "", "")
            if SHA_RE.fullmatch(ref):
                self.uses_pinned += 1
                return
        sev = "high" if priv else "medium"
        where = "in a job with write or environment access" if priv else "in a job with read-only access"
        self.add(line, sev, "ACTION-UNPINNED",
                 f"`{target}` is not pinned to a 40-character commit SHA (ref: `{ref or 'none'}`), {where}")

    def _check_step(self, step: Map, priv: bool, pr_target: bool, workflow_run: bool) -> None:
        def line_of(key: str) -> int:
            return step.keylines.get(key, step.lineno)

        uses = step.get("uses")
        with_ = as_map(step.get("with"))
        if isinstance(uses, str):
            self._check_uses(uses, line_of("uses"), priv)
            if uses.strip().startswith("actions/checkout"):
                persist = with_.get("persist-credentials")
                if not (isinstance(persist, str) and persist.strip().lower() == "false"):
                    self.add(line_of("uses"), "low", "CHECKOUT-PERSIST-CREDS",
                             "checkout does not set persist-credentials: false; set it where no later step pushes")
                for k in ("ref", "repository"):
                    v = with_.get(k)
                    if not isinstance(v, str):
                        continue
                    if pr_target and PR_HEAD_RE.search(v):
                        self.add(with_.keylines.get(k, line_of("uses")), "critical", "PRT-HEAD-CHECKOUT",
                                 "pull_request_target workflow checks out the PR head; untrusted PR code could run "
                                 "where secrets may be in scope. Check out the base ref only")
                    if workflow_run and WORKFLOW_RUN_HEAD_RE.search(v):
                        self.add(with_.keylines.get(k, line_of("uses")), "high", "WORKFLOW-RUN-HEAD-CHECKOUT",
                                 "workflow_run checks out the head of the triggering run; that code may be untrusted")
        self._check_env(as_map(step.get("env")), line_of("env"))
        self._check_cloud_inputs(with_, line_of("with"))

        run = step.get("run")
        if isinstance(run, str):
            self._check_code(run, line_of("run"), pr_target)
            self._check_secret_echo(run, line_of("run"))
        script = with_.get("script")
        if isinstance(script, str):
            self._check_code(script, with_.keylines.get("script", line_of("with")), pr_target)

    def _check_cloud_inputs(self, with_: Map, line: int) -> None:
        for k, v in with_.items():
            if isinstance(v, str) and "secrets." in v and CLOUD_INPUT_KEY_RE.search(k):
                self.add(with_.keylines.get(k, line), "high", "CLOUD-LONG-LIVED-KEY",
                         "a stored secret is passed as a possible cloud credential input; "
                         "prefer OIDC (id-token: write) with a scoped trust policy")

    def _check_code(self, text: str, key_line: int, pr_target: bool) -> None:
        base = key_line + 1 if isinstance(text, Block) else key_line
        for m in EXPR_RE.finditer(text):
            expr = m.group(1).strip()
            if "github.event." not in expr and "github.head_ref" not in expr:
                continue
            line = base + text.count("\n", 0, m.start())
            shown = expr if len(expr) <= 80 else expr[:77] + "..."
            if pr_target and PR_HEAD_RE.search(expr):
                self.add(line, "critical", "PRT-HEAD-CHECKOUT",
                         f"pull_request_target workflow puts the PR head (`{shown}`) into a script")
            elif ATTACKER_RE.search(expr):
                self.add(line, "critical", "INJECT-RUN",
                         f"`{shown}` is pasted into a script before the shell runs. Text in a PR title, "
                         "branch name or comment can add commands. Pass it through an env: entry instead")
            else:
                self.add(line, "medium", "INJECT-RUN",
                         f"`{shown}` is pasted into a script. It is not on the attacker-controlled list, "
                         "so confirm it cannot carry user text; env: is still the safer pattern")

    def _check_secret_echo(self, text: str, key_line: int) -> None:
        base = key_line + 1 if isinstance(text, Block) else key_line
        for idx, line in enumerate(text.split("\n")):
            if "secrets." in line and ECHO_RE.search(line):
                self.add(base + idx, "high", "SECRET-ECHO",
                         "run step prints a secret reference (echo, printf, cat, tee or set -x). "
                         "The value reaches the run log; remove the print")


def scan_text(rel: str, text: str, visibility: str) -> Tuple[List[Finding], int, int, int]:
    """Return findings, uses checked, uses pinned, and parser notes count for one file."""
    out: List[Finding] = []
    parser = Parser(text)
    try:
        doc = parser.parse()
    except ParseError as e:
        out.append(Finding(rel, e.lineno, "high", "NOT-SCANNED", f"could not read as a workflow: {e.msg}"))
        return out, 0, 0, 0
    for lineno, msg in parser.notes:
        out.append(Finding(rel, lineno, "info", "PARSER-LIMIT", msg))
    if not isinstance(doc, Map):
        out.append(Finding(rel, 1, "high", "NOT-SCANNED", "top level is not a mapping; this file is not audited"))
        return out, 0, 0, len(parser.notes)
    checker = WorkflowChecker(rel, visibility, out)
    checker.run(doc)
    return out, checker.uses_total, checker.uses_pinned, len(parser.notes)


def discover(target: Path) -> Tuple[List[Path], List[Finding]]:
    """Return workflow files to scan and findings for files that cannot be scanned."""
    if target.is_file():
        return [target], []
    wf_dir = target / ".github" / "workflows"
    if not wf_dir.is_dir():
        return [], []
    files: List[Path] = []
    skipped: List[Finding] = []
    for p in sorted(wf_dir.iterdir()):
        if p.suffix.lower() not in (".yml", ".yaml"):
            continue
        rel = p.name
        if p.is_symlink():
            skipped.append(Finding(rel, 1, "high", "NOT-SCANNED", "symlink; not followed, so not audited"))
        elif not p.is_file():
            continue
        elif p.stat().st_size > MAX_FILE_BYTES:
            skipped.append(Finding(rel, 1, "high", "NOT-SCANNED", "larger than 2 MB; not audited"))
        else:
            files.append(p)
    return files, skipped


def build_report(findings: List[Finding], files: int, uses_total: int, uses_pinned: int) -> Dict[str, object]:
    counts = {level: 0 for level in SEVERITY_ORDER}
    for f in findings:
        counts[f.severity] += 1
    return {
        "files_scanned": files,
        "actions_references_checked": uses_total,
        "actions_pinned_to_sha": uses_pinned,
        "counts": counts,
        "findings": [asdict(f) for f in findings],
        "limits": "line-based parser; no network; no repository settings or cloud policies read",
    }


def render_text(report: Dict[str, object]) -> str:
    lines = []
    for f in report["findings"]:  # type: ignore[index]
        lines.append(f"{f['file']}:{f['line']}: {f['severity'].upper()} {f['rule']}: {f['message']}")
    counts = report["counts"]  # type: ignore[assignment]
    lines.append("")
    lines.append(
        f"{report['files_scanned']} workflow file(s), "
        f"{report['actions_pinned_to_sha']}/{report['actions_references_checked']} action references pinned to SHA. "
        + ", ".join(f"{k} {v}" for k, v in counts.items())  # type: ignore[union-attr]
    )
    lines.append(f"Limits: {report['limits']}")
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("path", nargs="?", default=".",
                        help="repository root (scans .github/workflows) or one workflow file; default: current folder")
    parser.add_argument("--repo-visibility", choices=["public", "private", "unknown"], default="unknown",
                        help="public raises self-hosted runner findings to high; the file cannot tell you this")
    parser.add_argument("--fail-on", choices=list(SEVERITY_ORDER), default="high",
                        help="exit 1 when a finding is at or above this level (default: high)")
    parser.add_argument("--format", choices=["text", "json"], default="text", help="stdout format (default: text)")
    parser.add_argument("--out", type=Path, default=None,
                        help="also write the report to this file; the only file this script writes")
    args = parser.parse_args(argv)

    target = Path(args.path)
    if not target.exists():
        print(f"error: path not found: {args.path}", file=sys.stderr)
        return 2
    if args.out is not None and not args.out.parent.is_dir():
        print(f"error: folder for --out does not exist: {args.out.parent}", file=sys.stderr)
        return 2

    files, findings = discover(target)
    if not files and not findings:
        print(f"error: no workflow files found under {args.path}/.github/workflows", file=sys.stderr)
        return 3

    uses_total = 0
    uses_pinned = 0
    for path in files:
        rel = path.name if target.is_file() else path.relative_to(target).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            findings.append(Finding(rel, 1, "high", "NOT-SCANNED", "could not read as UTF-8 text; not audited"))
            continue
        found, total, pinned, _ = scan_text(rel, text, args.repo_visibility)
        findings.extend(found)
        uses_total += total
        uses_pinned += pinned

    findings.sort(key=lambda f: (-SEVERITY_ORDER[f.severity], f.file, f.line))
    report = build_report(findings, len(files), uses_total, uses_pinned)
    rendered = json.dumps(report, indent=2) + "\n" if args.format == "json" else render_text(report)
    if args.out is not None:
        try:
            args.out.write_text(rendered, encoding="utf-8")
        except OSError as exc:
            print(f"error: could not write --out file {args.out}: {exc}", file=sys.stderr)
            return 2
    sys.stdout.write(rendered)

    threshold = SEVERITY_ORDER[args.fail_on]
    return 1 if any(SEVERITY_ORDER[f.severity] >= threshold for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
