#!/usr/bin/env python3
# Copyright (c) 2026 Lelekhoa1812 (MIT License — see LICENSE-liam-skill-md.txt).
# Adapted for Orbyn Engineering by Anh Dang and contributors.
"""Check an OpenAPI 3.x JSON document against API contract lint rules.

Standard library only (Python 3.11+). Reads one file, makes no network calls,
and writes only to the file named by --out (if given). It prints rule names,
JSON pointer-style locations and messages; it never prints example values.

JSON only. YAML is refused rather than parsed by a hand-written subset parser,
because a partial YAML parser can silently misread a spec. Convert first with a
local converter whose options you have checked (`--help` before use).

Rules (severity in brackets; see references/api-contract-audit.md):
  OAL001 [error]   operation has no operationId, or operationId is duplicated
  OAL002 [warning] operation has no effective security (or allows anonymous access)
  OAL003 [error]   security requirement names a scheme not in components.securitySchemes
  OAL004 [info]    securityScheme is defined but never referenced
  OAL005 [warning] operation documents no explicit 4xx response (default does not count)
  OAL006 [info]    operation documents no 5xx response (a default response counts)
  OAL007 [warning] GET returns a list but declares no pagination query parameter
  OAL008 [info]    POST declares no Idempotency-Key header parameter
  OAL009 [warning] 2xx response schema looks like an error envelope (heuristic)
  OAL010 [error]   requestBody media type has no schema (info if the schema is empty {})
  OAL011 [info]    POST, PUT or PATCH declares no requestBody
  OAL012 [warning] static path segment is not lowercase, or kebab and snake styles are mixed
  OAL013 [error]   local $ref does not resolve
  OAL014 [warning] external $ref is not followed, so checks behind it are skipped

Exit codes: 0 PASS (no errors or warnings; info may be present),
1 CONCERNS (warnings only), 2 usage or input error, 3 FAIL (errors present).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterator

HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
BODY_METHODS = ("put", "post", "patch")
PAGINATION_PARAMS = {
    "limit", "page", "pagesize", "perpage", "offset", "cursor", "after", "before",
    "first", "last", "pagetoken", "size", "maxresults", "pagenumber",
}
LIST_WRAPPER_KEYS = {"data", "items", "results", "records"}
ERROR_PROPERTY_NAMES = {"error", "errors"}
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SNAKE = re.compile(r"^[a-z0-9]+(_[a-z0-9]+)*$")
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}

EXIT_PASS, EXIT_CONCERNS, EXIT_USAGE, EXIT_FAIL = 0, 1, 2, 3


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    location: str
    message: str


class SpecError(Exception):
    """The input cannot be checked (unreadable, not JSON, not OpenAPI 3.x)."""


def load_spec(path: Path) -> dict[str, Any]:
    if path.suffix.lower() in (".yaml", ".yml"):
        raise SpecError("YAML is not supported; convert the spec to JSON first (check the converter with --help).")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SpecError(f"cannot read input: {exc.strerror}") from exc
    except UnicodeDecodeError as exc:
        raise SpecError("input is not UTF-8 text") from exc
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SpecError(f"input is not valid JSON (line {exc.lineno}, column {exc.colno})") from exc
    return validate_root(doc)


def validate_root(doc: Any) -> dict[str, Any]:
    if not isinstance(doc, dict):
        raise SpecError("top level of the input is not a JSON object")
    version = doc.get("openapi")
    if not isinstance(version, str) or not version.startswith("3."):
        raise SpecError("not an OpenAPI 3.x document (missing or non-3.x 'openapi' field)")
    if not isinstance(doc.get("paths"), dict):
        raise SpecError("'paths' is missing or is not an object")
    return doc


def resolve(doc: dict[str, Any], node: Any) -> Any:
    """Follow local $ref chains. Returns None when a ref cannot be followed."""
    hops = 0
    while isinstance(node, dict) and "$ref" in node:
        ref = node["$ref"]
        if not isinstance(ref, str) or not ref.startswith("#/"):
            return None
        target: Any = doc
        for part in ref[2:].split("/"):
            part = part.replace("~1", "/").replace("~0", "~")
            if isinstance(target, dict) and part in target:
                target = target[part]
            else:
                return None
        node = target
        hops += 1
        if hops > 50:
            return None
    return node


def iter_nodes(node: Any, pointer: str = "") -> Iterator[tuple[str, Any]]:
    if isinstance(node, dict):
        yield pointer, node
        for key, value in node.items():
            yield from iter_nodes(value, f"{pointer}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from iter_nodes(value, f"{pointer}/{index}")


def operations(doc: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any], dict[str, Any]]]:
    for path, item in doc["paths"].items():
        if not isinstance(item, dict):
            continue
        for method in HTTP_METHODS:
            op = item.get(method)
            if isinstance(op, dict):
                yield path, method, item, op


def op_location(path: str, method: str) -> str:
    return f'paths["{path}"].{method}'


def effective_params(doc: dict[str, Any], item: dict[str, Any], op: dict[str, Any]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for source in (item.get("parameters"), op.get("parameters")):
        if not isinstance(source, list):
            continue
        for raw in source:
            param = resolve(doc, raw)
            if isinstance(param, dict) and isinstance(param.get("name"), str):
                merged[(param["name"], str(param.get("in", "")))] = param
    return list(merged.values())


def effective_security(doc: dict[str, Any], op: dict[str, Any]) -> Any:
    if "security" in op:
        return op["security"]
    return doc.get("security")


def is_anonymous(security: Any) -> bool:
    """True when no requirement applies, or an empty requirement {} allows anonymous calls."""
    if not security:
        return True
    return isinstance(security, list) and any(item == {} for item in security)


def is_2xx(code: str) -> bool:
    return bool(re.fullmatch(r"2(\d\d|XX)", code))


def response_codes(op: dict[str, Any]) -> list[str]:
    responses = op.get("responses")
    if not isinstance(responses, dict):
        return []
    return [str(code).upper() for code in responses]


def first_success_schema(doc: dict[str, Any], op: dict[str, Any]) -> Any:
    responses = op.get("responses")
    if not isinstance(responses, dict):
        return None
    for code in sorted(responses, key=str):
        if not is_2xx(str(code).upper()):
            continue
        response = resolve(doc, responses[code])
        content = response.get("content") if isinstance(response, dict) else None
        if isinstance(content, dict):
            for media in content.values():
                if isinstance(media, dict) and "schema" in media:
                    return resolve(doc, media["schema"])
    return None


def is_list_schema(doc: dict[str, Any], schema: Any) -> bool:
    if not isinstance(schema, dict):
        return False
    if schema.get("type") == "array":
        return True
    props = schema.get("properties")
    if schema.get("type") == "object" and isinstance(props, dict):
        for name, prop in props.items():
            if name.lower() in LIST_WRAPPER_KEYS:
                resolved = resolve(doc, prop)
                if isinstance(resolved, dict) and resolved.get("type") == "array":
                    return True
    return False


def normalise_param(name: str) -> str:
    return re.sub(r"[_\-]", "", name.lower())


def lint_document(doc: dict[str, Any]) -> list[Finding]:
    findings: list[Finding] = []

    def add(rule: str, severity: str, location: str, message: str) -> None:
        findings.append(Finding(rule, severity, location, message))

    components = doc.get("components") if isinstance(doc.get("components"), dict) else {}
    schemes = components.get("securitySchemes") if isinstance(components.get("securitySchemes"), dict) else {}
    used_schemes: set[str] = set()

    # OAL013 and OAL014: references
    for pointer, node in iter_nodes(doc):
        ref = node.get("$ref") if isinstance(node, dict) else None
        if not isinstance(ref, str):
            continue
        if ref.startswith("#/"):
            if resolve(doc, node) is None:
                add("OAL013", "error", pointer or "/", f"local $ref {ref!r} does not resolve")
        else:
            add("OAL014", "warning", pointer or "/", "external $ref is not followed; checks behind it are skipped")

    # Root-level security references
    root_security = doc.get("security")
    for requirement in root_security if isinstance(root_security, list) else []:
        if isinstance(requirement, dict):
            for name in requirement:
                used_schemes.add(name)
                if name not in schemes:
                    add("OAL003", "error", "security", f"scheme {name!r} is not defined in components.securitySchemes")

    seen_ids: dict[str, str] = {}
    for path, method, item, op in operations(doc):
        loc = op_location(path, method)

        # OAL001
        op_id = op.get("operationId")
        if not isinstance(op_id, str) or not op_id.strip():
            add("OAL001", "error", loc, "operation has no operationId")
        elif op_id in seen_ids:
            add("OAL001", "error", loc, f"operationId {op_id!r} is also used by {seen_ids[op_id]}")
        else:
            seen_ids[op_id] = loc

        # OAL002 and OAL003 (operation-level security)
        security = effective_security(doc, op)
        if "security" in op and isinstance(op["security"], list):
            for requirement in op["security"]:
                if isinstance(requirement, dict):
                    for name in requirement:
                        used_schemes.add(name)
                        if name not in schemes:
                            add("OAL003", "error", loc, f"scheme {name!r} is not defined in components.securitySchemes")
        if is_anonymous(security):
            add("OAL002", "warning", loc, "no authentication applies to this operation; confirm it is intentionally public")

        # OAL005 and OAL006: responses
        codes = response_codes(op)
        if not any(re.fullmatch(r"4(\d\d|XX)", code) for code in codes):
            add("OAL005", "warning", loc, "no explicit 4xx response documented (a default response does not count)")
        if not any(re.fullmatch(r"5(\d\d|XX)", code) for code in codes) and "DEFAULT" not in codes:
            add("OAL006", "info", loc, "no 5xx or default response documented")

        # OAL009: error envelope under a 2xx response (heuristic)
        success = first_success_schema(doc, op)
        if isinstance(success, dict) and isinstance(success.get("properties"), dict):
            props = success["properties"]
            names = {name.lower() for name in props}
            success_prop = resolve(doc, props.get("success")) if "success" in props else None
            if names & ERROR_PROPERTY_NAMES or (
                isinstance(success_prop, dict) and success_prop.get("type") == "boolean"
            ):
                add("OAL009", "warning", loc, "2xx response schema has an error or success field; errors may be returned as 200")

        # OAL007: list without pagination
        if method == "get" and is_list_schema(doc, success):
            query_names = {
                normalise_param(str(p.get("name", "")))
                for p in effective_params(doc, item, op)
                if p.get("in") == "query"
            }
            if not query_names & PAGINATION_PARAMS:
                add("OAL007", "warning", loc, "GET returns a list but declares no pagination query parameter")

        # OAL008: idempotency hint on POST
        if method == "post":
            has_key = any(
                str(p.get("name", "")).lower() == "idempotency-key" and p.get("in") == "header"
                for p in effective_params(doc, item, op)
            )
            if not has_key:
                add("OAL008", "info", loc, "POST declares no Idempotency-Key header (an IETF draft; confirm the server supports it or record an exception)")

        # OAL010 and OAL011: request bodies
        body = resolve(doc, op.get("requestBody")) if "requestBody" in op else None
        if method in BODY_METHODS and "requestBody" not in op:
            add("OAL011", "info", loc, f"{method.upper()} declares no requestBody; confirm no body is intended")
        if "requestBody" in op:
            content = body.get("content") if isinstance(body, dict) else None
            if not isinstance(content, dict) or not content:
                add("OAL010", "error", loc, "requestBody has no content map")
            else:
                for media, entry in content.items():
                    if not isinstance(entry, dict) or "schema" not in entry:
                        add("OAL010", "error", loc, f"requestBody media type {media!r} has no schema")
                    elif entry["schema"] == {}:
                        add("OAL010", "info", loc, f"requestBody media type {media!r} has an empty schema")

    # OAL004: unused security schemes
    for name in sorted(schemes):
        if name not in used_schemes:
            add("OAL004", "info", f'components.securitySchemes["{name}"]', "security scheme is defined but never referenced")

    # OAL012: path casing
    findings.extend(_path_casing(doc))

    return findings


def _style(segment: str) -> str | None:
    """Return 'upper' for any uppercase letter, 'kebab' or 'snake' for lowercase styles, None if both fit."""
    if any(ch.isupper() for ch in segment):
        return "upper"
    if KEBAB.match(segment) and SNAKE.match(segment):
        return None  # plain lowercase fits both, so it does not vote
    if KEBAB.match(segment):
        return "kebab"
    if SNAKE.match(segment):
        return "snake"
    return "upper"  # other characters (for example spaces or dots) are flagged the same way


def _path_casing(doc: dict[str, Any]) -> list[Finding]:
    """Flag uppercase segments always; flag the minority of kebab versus snake when both appear.

    A tie between kebab and snake is broken alphabetically, so the reviewer must
    confirm the chosen convention. Path parameters ({id}) are ignored.
    """
    segments: list[tuple[str, str, str]] = []  # (path, segment, style)
    for path in doc["paths"]:
        for segment in path.split("/"):
            if not segment or "{" in segment or "}" in segment:
                continue
            style = _style(segment)
            if style is not None:
                segments.append((path, segment, style))
    out: list[Finding] = []
    for path, segment, style in segments:
        if style == "upper":
            out.append(Finding("OAL012", "warning", f'paths["{path}"]',
                               f"segment {segment!r} is not lowercase or uses characters outside kebab or snake style"))
    votes: dict[str, int] = {}
    for _, _, style in segments:
        if style in ("kebab", "snake"):
            votes[style] = votes.get(style, 0) + 1
    if len(votes) == 2:
        dominant = sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        for path, segment, style in segments:
            if style in ("kebab", "snake") and style != dominant:
                out.append(Finding("OAL012", "warning", f'paths["{path}"]',
                                   f"segment {segment!r} uses {style} style; most segments use {dominant}"))
    return out


def verdict(findings: list[Finding]) -> tuple[str, int]:
    if any(f.severity == "error" for f in findings):
        return "FAIL", EXIT_FAIL
    if any(f.severity == "warning" for f in findings):
        return "CONCERNS", EXIT_CONCERNS
    return "PASS", EXIT_PASS


def render_text(path: Path, findings: list[Finding], result: str) -> str:
    lines = [f"openapi_lint: {path.name}"]
    for f in sorted(findings, key=lambda x: (SEVERITY_ORDER[x.severity], x.location, x.rule)):
        lines.append(f"[{f.severity}] {f.rule} {f.location}: {f.message}")
    counts = {sev: sum(1 for f in findings if f.severity == sev) for sev in SEVERITY_ORDER}
    lines.append(f"Summary: {counts['error']} error, {counts['warning']} warning, {counts['info']} info")
    lines.append(f"Verdict: {result}")
    return "\n".join(lines)


def build_report(path: Path, findings: list[Finding], result: str) -> dict[str, Any]:
    return {
        "file": path.name,
        "verdict": result,
        "findings": [asdict(f) for f in sorted(findings, key=lambda x: (SEVERITY_ORDER[x.severity], x.location, x.rule))],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check an OpenAPI 3.x JSON document against API contract lint rules. Read-only except --out.",
        epilog="Exit codes: 0 PASS, 1 CONCERNS, 2 usage or input error, 3 FAIL.",
    )
    parser.add_argument("spec", type=Path, help="path to an OpenAPI 3.x document in JSON")
    parser.add_argument("--format", choices=["text", "json"], default="text", help="stdout format (default: text)")
    parser.add_argument("--out", type=Path, help="also write the JSON report to this new or existing file; never the spec itself")
    args = parser.parse_args(argv)

    try:
        doc = load_spec(args.spec)
    except SpecError as exc:
        print(f"openapi_lint: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.out is not None:
        if args.out.resolve() == args.spec.resolve():
            print("openapi_lint: --out must not be the spec file", file=sys.stderr)
            return EXIT_USAGE
        if not args.out.parent.is_dir():
            print("openapi_lint: parent directory of --out does not exist", file=sys.stderr)
            return EXIT_USAGE

    findings = lint_document(doc)
    result, code = verdict(findings)
    if args.format == "json":
        print(json.dumps(build_report(args.spec, findings, result), indent=2))
    else:
        print(render_text(args.spec, findings, result))
    if args.out is not None:
        try:
            args.out.write_text(json.dumps(build_report(args.spec, findings, result), indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"openapi_lint: cannot write --out: {exc.strerror or exc}", file=sys.stderr)
            return EXIT_USAGE
    return code


if __name__ == "__main__":
    sys.exit(main())
