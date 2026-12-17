#!/usr/bin/env python3
# Adapted from Lelekhoa1812/Liam-SKILL.MD (skills/agentic-verifier/scripts/code_scan.py,
# revision 91ccbeb191103efc82cc5c86802b691f188d383b, MIT).
# Copyright (c) 2026 Lelekhoa1812; Orbyn adaptations by Anh Dang and contributors.
# See LICENSE-liam-skill-md.txt in this directory.
"""Language-neutral scan of agent and LLM code for common production risks.

Pattern check, not a proof: read every flagged line before acting on it. Standard library only.
Covers Python, JavaScript, TypeScript, Go, Rust, Java, Kotlin, C#, Ruby, PHP and Swift source.

Rules:
  hardcoded-credential       error    key-shaped literal in source (redacted in output)
  allowed-fixture            info     credential-shaped literal explicitly allowed (--allow,
                                      --allow-file, or "scan: fixture" comment)
  skipped-large-file         warning  file over --max-bytes was not scanned
  unbounded-loop             warning  open loop in a model-calling file with no step/turn limit
  model-call-without-timeout warning  model call with no nearby or client timeout/deadline
  tool-without-schema        warning  tool definition in a file with no input schema
  unvalidated-model-output   warning  model output parsed as JSON in a file with no validation
  model-output-to-shell      warning  shell or process execution in a file that calls a model
  direct-provider-endpoint   info     hard-coded provider host with no configurable base URL
  no-eval-coverage           info     model-calling code in a tree with no eval or test file

Usage: code_scan.py PATH [PATH ...] [--json] [--strict]
       [--allow REGEX ...] [--allow-file FILE] [--max-bytes N]
Exit codes: 0 no errors (or only warnings/info), 1 usage, 4 errors (or warnings with --strict).
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sys

CODE_SUFFIXES = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt",
    ".cs", ".rb", ".php", ".swift",
}
SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "env", "dist", "build", "target",
    "vendor", "__pycache__", ".next",
}
MAX_FILE_BYTES = 1_000_000
EXIT_OK, EXIT_USAGE, EXIT_FINDINGS = 0, 1, 4
FIXTURE_MARKER = re.compile(r"scan:\s*fixture", re.IGNORECASE)

MODEL_CALL = re.compile(
    r"chat\.completions\.create|messages\.create|responses\.create|generate_content|generateContent|"
    r"generateText|streamText|completions\.create|\.invoke\(|model\.generate|client\.chat\(|"
    r"ChatCompletion|GenerateContentRequest|\.Messages\.New\(|CreateChatCompletion"
)
STEP_LIMIT = re.compile(
    r"max_steps|maxSteps|max_turns|maxTurns|max_iterations|MaxIterations|stopWhen|stop_when|stepCountIs|"
    r"step_limit|StepLimit|max_tool_calls|maxToolCalls|budget|Budget"
)
TIMEOUT = re.compile(
    r"timeout|Timeout|deadline|Deadline|AbortSignal|AbortController|signal\s*=|context\.WithTimeout|"
    r"withTimeout|tokio::time::timeout|request_timeout|requestTimeout"
)
SCHEMA = re.compile(
    r"schema|Schema|parameters|inputSchema|input_schema|properties|json_schema|JsonSchema|pydantic|"
    r"BaseModel|zod|z\.object|jsonschema|serde|JsonSerializable"
)
VALIDATION = re.compile(
    r"validate|Validate|BaseModel|pydantic|zod|schema|Schema|serde|Deserialize|TypeAdapter|jsonschema"
)
LOOP = re.compile(
    r"while\s*\(\s*true\s*\)|while\s+True\s*:|\bfor\s*\{\s*$|\bloop\s*\{|for\s*\(\s*;\s*;\s*\)|while\s*\(\s*1\s*\)"
)
TOOL = re.compile(
    r"@tool\b|\bdefineTool\(|\bFunctionTool\(|\"type\"\s*:\s*\"function\"|\btool\s*\(\s*\{|#\[tool\]|"
    r"function_declarations?|\bregisterTool\(|\bnew_tool\("
)
UNVALIDATED = re.compile(
    r"json\.loads\(|JSON\.parse\(|serde_json::from_str|json\.Unmarshal\(|objectMapper\.readValue\("
)
SHELL = re.compile(
    r"shell\s*=\s*True|os\.system\(|child_process|\bexec\(|Runtime\.getRuntime\(\)\.exec\(|"
    r"std::process::Command::new\(|exec\.Command\("
)
# A client built with a timeout covers calls made through it in the file.
CLIENT_CTOR = re.compile(
    r"\b(OpenAI|AsyncOpenAI|Anthropic|AsyncAnthropic|AzureOpenAI|ChatOpenAI|ChatAnthropic)\s*\(|"
    r"genai\.Client\(|httpx\.(Async)?Client\(|createOpenAI\(|createAnthropic\(|with_options\(|"
    r"option\.WithRequestTimeout|NewClient\("
)
CALL_WINDOW = (3, 12)
LOOP_WINDOW = (5, 40)
PROVIDER_HOST = re.compile(
    r"api\.openai\.com|api\.anthropic\.com|generativelanguage\.googleapis\.com|api\.mistral\.ai"
)
BASE_URL = re.compile(r"base_url|baseURL|BASE_URL|base_url_env|GATEWAY|gateway|configurable")
# Scoped case-insensitivity on assignment keys so prefixed token shapes keep exact case.
CREDENTIAL = re.compile(
    r"(?i:api[_-]?key|secret|token|password)\s*[:=]\s*[\"'][A-Za-z0-9_\-/+=]{24,}[\"']|"
    r"\bsk-[A-Za-z0-9]{24,}|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}\b|\bnvapi-[A-Za-z0-9_\-]{20,}"
)


@dataclass
class Finding:
    rule: str
    severity: str
    file: str
    line: int
    message: str


def credential_value(match: str) -> str:
    """Return the quoted literal value of a credential match, or the match itself."""
    quoted = re.search(r"[\"']([^\"']+)[\"']", match)
    return quoted.group(1) if quoted else match


def load_allow_file(path: Path) -> list[str]:
    """Read one regex per line, ignoring blank lines and # comments."""
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def redact(match: str) -> str:
    """Show only the first four characters of a credential-shaped value."""
    quoted = re.search(r"[\"']([^\"']+)[\"']", match)
    if quoted:
        label = re.split(r"\s*[:=]", match, maxsplit=1)[0].strip()
        return f"{label} = '{quoted.group(1)[:4]}…(redacted)'"
    return f"'{match[:4]}…(redacted)'"


def iter_files(paths: list[Path]):
    for path in paths:
        if path.is_file():
            if path.suffix in CODE_SUFFIXES:
                yield path
            continue
        for candidate in sorted(path.rglob("*")):
            if any(part in SKIP_DIRS for part in candidate.relative_to(path).parts):
                continue
            if candidate.is_file() and candidate.suffix in CODE_SUFFIXES:
                yield candidate


def scan_file(path: Path, text: str, allow: tuple[re.Pattern, ...] = ()) -> list[Finding]:
    findings: list[Finding] = []
    lines = text.splitlines()
    name = str(path)
    calls_model = bool(MODEL_CALL.search(text))

    def near(pattern: re.Pattern, index: int, window: tuple[int, int]) -> bool:
        return bool(pattern.search("\n".join(lines[max(0, index - window[0]): index + window[1] + 1])))

    client_timeout = any(CLIENT_CTOR.search(line) and near(TIMEOUT, i, (0, 6)) for i, line in enumerate(lines))
    has_schema = bool(SCHEMA.search(text))
    has_validation = bool(VALIDATION.search(text))
    has_base_url = bool(BASE_URL.search(text))
    for number, line in enumerate(lines, start=1):
        for match in CREDENTIAL.finditer(line):
            value = credential_value(match.group(0))
            if FIXTURE_MARKER.search(line) or any(p.search(value) for p in allow):
                findings.append(Finding("allowed-fixture", "info", name, number,
                                        f"credential-shaped fixture allowed by configuration: {redact(match.group(0))}; check it is not a live key"))
                continue
            findings.append(Finding("hardcoded-credential", "error", name, number,
                                    f"credential-shaped literal: {redact(match.group(0))}; move it to the environment or a secret store"))
        index = number - 1
        if calls_model and LOOP.search(line) and not near(STEP_LIMIT, index, LOOP_WINDOW):
            findings.append(Finding("unbounded-loop", "warning", name, number,
                                    "open loop around model calls with no step, turn or budget limit"))
        if MODEL_CALL.search(line) and not client_timeout and not near(TIMEOUT, index, CALL_WINDOW):
            findings.append(Finding("model-call-without-timeout", "warning", name, number,
                                    "model call with no timeout or deadline near it or on its client"))
        if TOOL.search(line) and not has_schema:
            findings.append(Finding("tool-without-schema", "warning", name, number,
                                    "tool defined without an input schema in this file"))
        if calls_model and UNVALIDATED.search(line) and not has_validation:
            findings.append(Finding("unvalidated-model-output", "warning", name, number,
                                    "model output parsed without validation; validate it against a schema before use"))
        if calls_model and SHELL.search(line):
            findings.append(Finding("model-output-to-shell", "warning", name, number,
                                    "process execution in code that calls a model; run model-driven commands only in a sandbox"))
        if PROVIDER_HOST.search(line) and not has_base_url:
            findings.append(Finding("direct-provider-endpoint", "info", name, number,
                                    "hard-coded provider host; make the base URL configurable or route through a gateway"))
    return findings


def scan(paths: list[Path], allow: tuple[re.Pattern, ...] = (), max_bytes: int = MAX_FILE_BYTES) -> list[Finding]:
    findings: list[Finding] = []
    files = list(iter_files(paths))
    model_files = []
    for path in files:
        size = path.stat().st_size
        if size > max_bytes:
            findings.append(Finding("skipped-large-file", "warning", str(path), 0,
                                    f"{size} bytes is over the {max_bytes}-byte limit, so the file was NOT scanned; split or exclude it, or raise --max-bytes"))
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        findings.extend(scan_file(path, text, allow))
        if MODEL_CALL.search(text):
            model_files.append(path)
    if model_files and not any(re.search(r"eval|test|spec", p.name, re.I) for p in files):
        findings.append(Finding("no-eval-coverage", "info", str(model_files[0].parent), 0,
                                "model-calling code and no eval or test file in the scanned tree; add evals that check behaviour"))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan agent and LLM code for common production risks.")
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    parser.add_argument("--strict", action="store_true", help="fail on warnings as well as errors")
    parser.add_argument("--allow", action="append", default=[], metavar="REGEX",
                        help="credential values matching this regex are fixtures (repeatable)")
    parser.add_argument("--allow-file", type=Path, metavar="FILE", help="file of allowed-fixture regexes, one per line")
    parser.add_argument("--max-bytes", type=int, default=MAX_FILE_BYTES,
                        help=f"files larger than this are reported as not scanned (default {MAX_FILE_BYTES})")
    args = parser.parse_args(argv)
    missing = [str(p) for p in args.paths if not p.exists()]
    if missing:
        print(f"usage: no such path: {', '.join(missing)}", file=sys.stderr)
        return EXIT_USAGE
    patterns = list(args.allow)
    if args.allow_file is not None:
        if not args.allow_file.is_file():
            print(f"usage: no such allow file: {args.allow_file}", file=sys.stderr)
            return EXIT_USAGE
        patterns += load_allow_file(args.allow_file)
    try:
        allow = tuple(re.compile(p) for p in patterns)
    except re.error as exc:
        print(f"usage: invalid --allow regex: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if args.max_bytes < 1:
        print("usage: --max-bytes must be at least 1", file=sys.stderr)
        return EXIT_USAGE
    findings = scan(args.paths, allow=allow, max_bytes=args.max_bytes)
    failing = [f for f in findings if f.severity == "error" or (args.strict and f.severity == "warning")]
    if args.json:
        print(json.dumps({"findings": [asdict(f) for f in findings], "failing": len(failing)}, indent=2))
    else:
        for f in findings:
            location = f"{f.file}:{f.line}" if f.line else f.file
            print(f"{f.severity.upper():8} {f.rule:27} {location}  {f.message}")
        print(f"{len(findings)} finding(s), {len(failing)} failing")
    return EXIT_FINDINGS if failing else EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
