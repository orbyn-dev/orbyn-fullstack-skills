#!/usr/bin/env python3
# Copyright (c) 2026 Lelekhoa1812 (MIT License — see LICENSE-liam-skill-md.txt).
# Adapted for Orbyn Engineering by Anh Dang and contributors.
"""Compare two OpenAPI 3.x JSON documents and report likely breaking changes.

Standard library only (Python 3.11+). Reads two files, makes no network calls,
and writes only to the file named by --out (if given). It prints locations and
field names, never example values.

This is an offline first-pass checker for when a dedicated diff tool is not
installed. It does not replace a maintained tool such as oasdiff (check with
`--help` before use; see references/api-contract-audit.md). Known limits:
  * only local $ref targets are followed; external refs are skipped
  * allOf is flattened; oneOf and anyOf are not compared (reported as info)
  * headers, cookies, callbacks, links and webhooks are not compared
  * security is compared only as "public" versus "requires auth"

Categories:
  breaking   clients built against the old contract can fail
  dangerous  may fail depending on the client (for example a closed client enum)
  info       context for a changelog; not a failure

Rules:
  removed-path, removed-operation           breaking
  removed-success-response                  breaking
  removed-error-response                    dangerous
  new-required-param, param-now-required    breaking
  removed-param                             dangerous
  auth-now-required                         breaking
  auth-removed                              dangerous
  request-body-now-required                 breaking
  request-media-type-removed,
  response-media-type-removed               breaking
  response-field-removed                    breaking
  request-field-removed                     dangerous
  required-field-added                      breaking (request)
  type-changed                              breaking
  enum-narrowed                             breaking (request, or enum constraint added)
  enum-value-removed                        breaking (response)
  enum-value-added                          dangerous (response)
  path-added, composition-not-compared      info

Exit codes: 0 no breaking changes, 1 breaking changes found (or dangerous, with
--fail-on dangerous), 2 usage or input error.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
CATEGORY_ORDER = {"breaking": 0, "dangerous": 1, "info": 2}
MAX_DEPTH = 12
COMPARISON_BUDGET = 50000

EXIT_OK, EXIT_BREAKING, EXIT_USAGE = 0, 1, 2


@dataclass(frozen=True)
class Finding:
    rule: str
    category: str
    location: str
    message: str


class SpecError(Exception):
    """An input cannot be compared (unreadable, not JSON, not OpenAPI 3.x)."""


def load_spec(path: Path) -> dict[str, Any]:
    if path.suffix.lower() in (".yaml", ".yml"):
        raise SpecError(f"{path.name}: YAML is not supported; convert to JSON first (check the converter with --help)")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SpecError(f"{path.name}: cannot read input: {exc.strerror}") from exc
    except UnicodeDecodeError as exc:
        raise SpecError(f"{path.name}: input is not UTF-8 text") from exc
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SpecError(f"{path.name}: not valid JSON (line {exc.lineno}, column {exc.colno})") from exc
    if not isinstance(doc, dict):
        raise SpecError(f"{path.name}: top level is not a JSON object")
    version = doc.get("openapi")
    if not isinstance(version, str) or not version.startswith("3."):
        raise SpecError(f"{path.name}: not an OpenAPI 3.x document")
    if not isinstance(doc.get("paths"), dict):
        raise SpecError(f"{path.name}: 'paths' is missing or is not an object")
    return doc


def resolve(doc: dict[str, Any], node: Any) -> Any:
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


def _flatten(doc: dict[str, Any], node: Any, depth: int = 0) -> dict[str, Any] | None:
    """Resolve a schema and merge allOf members into one object (properties, required, type, enum)."""
    node = resolve(doc, node)
    if not isinstance(node, dict) or depth > MAX_DEPTH:
        return None
    if "allOf" not in node or not isinstance(node["allOf"], list):
        return node
    merged = {k: v for k, v in node.items() if k != "allOf"}
    props: dict[str, Any] = dict(merged.get("properties") or {}) if isinstance(merged.get("properties"), dict) else {}
    required: list[str] = list(merged.get("required") or []) if isinstance(merged.get("required"), list) else []
    for member in node["allOf"]:
        flat = _flatten(doc, member, depth + 1)
        if not isinstance(flat, dict):
            continue
        if isinstance(flat.get("properties"), dict):
            props.update(flat["properties"])
        if isinstance(flat.get("required"), list):
            required.extend(flat["required"])
        for key in ("type", "enum"):
            if key not in merged and key in flat:
                merged[key] = flat[key]
    merged["properties"] = props
    merged["required"] = required
    return merged


def _params(doc: dict[str, Any], item: dict[str, Any], op: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for source in (item.get("parameters"), op.get("parameters")):
        if not isinstance(source, list):
            continue
        for raw in source:
            param = resolve(doc, raw)
            if isinstance(param, dict) and isinstance(param.get("name"), str):
                merged[(param["name"], str(param.get("in", "")))] = param
    return merged


def _security_public(doc: dict[str, Any], op: dict[str, Any]) -> bool:
    security = op["security"] if "security" in op else doc.get("security")
    if not security:
        return True
    return isinstance(security, list) and any(item == {} for item in security)


def _is_2xx(code: str) -> bool:
    return len(code) == 3 and code[0] == "2" and (code[1:].isdigit() or code[1:].upper() == "XX")


class Differ:
    def __init__(self, old: dict[str, Any], new: dict[str, Any]) -> None:
        self.old = old
        self.new = new
        self.findings: list[Finding] = []
        self.budget = COMPARISON_BUDGET
        self.budget_reported = False

    def add(self, rule: str, category: str, location: str, message: str) -> None:
        self.findings.append(Finding(rule, category, location, message))

    def run(self) -> list[Finding]:
        old_paths = self.old["paths"]
        new_paths = self.new["paths"]
        for path in sorted(old_paths):
            loc = f'paths["{path}"]'
            if path not in new_paths:
                self.add("removed-path", "breaking", loc, "path removed")
                continue
            old_item, new_item = old_paths[path], new_paths[path]
            if not isinstance(old_item, dict) or not isinstance(new_item, dict):
                continue
            for method in HTTP_METHODS:
                old_op = old_item.get(method)
                if not isinstance(old_op, dict):
                    continue
                op_loc = f"{loc}.{method}"
                new_op = new_item.get(method)
                if not isinstance(new_op, dict):
                    self.add("removed-operation", "breaking", op_loc, f"{method.upper()} operation removed")
                    continue
                self._operation(old_item, new_item, old_op, new_op, op_loc)
        for path in sorted(new_paths):
            if path not in old_paths:
                self.add("path-added", "info", f'paths["{path}"]', "path added")
        return self.findings

    def _operation(self, old_item: dict[str, Any], new_item: dict[str, Any],
                   old_op: dict[str, Any], new_op: dict[str, Any], loc: str) -> None:
        old_codes = {str(c).upper(): c for c in (old_op.get("responses") or {})} if isinstance(old_op.get("responses"), dict) else {}
        new_codes = {str(c).upper() for c in (new_op.get("responses") or {})} if isinstance(new_op.get("responses"), dict) else set()
        for code in sorted(old_codes):
            if code not in new_codes:
                if _is_2xx(code):
                    self.add("removed-success-response", "breaking", loc, f"documented {code} response removed")
                else:
                    self.add("removed-error-response", "dangerous", loc, f"documented {code} response removed")

        old_params = _params(self.old, old_item, old_op)
        new_params = _params(self.new, new_item, new_op)
        for key, param in sorted(new_params.items()):
            if key in old_params:
                continue
            if param.get("required") is True:
                self.add("new-required-param", "breaking", f"{loc}.parameters[{key[0]}]",
                         f"new required {key[1]} parameter")
        for key, old_param in sorted(old_params.items()):
            ploc = f"{loc}.parameters[{key[0]}]"
            if key not in new_params:
                self.add("removed-param", "dangerous", ploc, f"{key[1]} parameter removed")
                continue
            new_param = new_params[key]
            if old_param.get("required") is not True and new_param.get("required") is True:
                self.add("param-now-required", "breaking", ploc, f"{key[1]} parameter became required")
            self._compare(self.old, old_param.get("schema"), self.new, new_param.get("schema"), "request", ploc)

        old_public = _security_public(self.old, old_op)
        new_public = _security_public(self.new, new_op)
        if old_public and not new_public:
            self.add("auth-now-required", "breaking", loc, "operation now requires authentication")
        elif not old_public and new_public:
            self.add("auth-removed", "dangerous", loc, "operation no longer requires authentication")

        self._request_body(old_op, new_op, loc)
        self._responses(old_op, new_op, loc, old_codes, new_codes)

    def _request_body(self, old_op: dict[str, Any], new_op: dict[str, Any], loc: str) -> None:
        old_body = resolve(self.old, old_op.get("requestBody"))
        new_body = resolve(self.new, new_op.get("requestBody"))
        new_required = isinstance(new_body, dict) and new_body.get("required") is True
        old_required = isinstance(old_body, dict) and old_body.get("required") is True
        if new_required and not old_required:
            self.add("request-body-now-required", "breaking", f"{loc}.requestBody", "request body is now required")
        if isinstance(old_body, dict) and isinstance(new_body, dict):
            old_content = old_body.get("content") if isinstance(old_body.get("content"), dict) else {}
            new_content = new_body.get("content") if isinstance(new_body.get("content"), dict) else {}
            for media in sorted(old_content):
                if media not in new_content:
                    self.add("request-media-type-removed", "breaking", f"{loc}.requestBody", f"request media type {media!r} removed")
                    continue
                self._compare(self.old, _media_schema(old_content[media]), self.new,
                              _media_schema(new_content[media]), "request", f"{loc}.requestBody")

    def _responses(self, old_op: dict[str, Any], new_op: dict[str, Any], loc: str,
                   old_codes: dict[str, Any], new_codes: set[str]) -> None:
        old_responses = old_op.get("responses") if isinstance(old_op.get("responses"), dict) else {}
        new_responses = new_op.get("responses") if isinstance(new_op.get("responses"), dict) else {}
        for code in sorted(old_codes):
            if code not in new_codes:
                continue
            old_resp = resolve(self.old, old_responses.get(old_codes[code]))
            new_resp = resolve(self.new, new_responses.get(_original_key(new_responses, code)))
            if not isinstance(old_resp, dict) or not isinstance(new_resp, dict):
                continue
            old_content = old_resp.get("content") if isinstance(old_resp.get("content"), dict) else {}
            new_content = new_resp.get("content") if isinstance(new_resp.get("content"), dict) else {}
            for media in sorted(old_content):
                rloc = f"{loc}.responses[{code}]"
                if media not in new_content:
                    self.add("response-media-type-removed", "breaking", rloc, f"response media type {media!r} removed")
                    continue
                self._compare(self.old, _media_schema(old_content[media]), self.new,
                              _media_schema(new_content[media]), "response", rloc)

    def _compare(self, old_doc: dict[str, Any], old_node: Any, new_doc: dict[str, Any], new_node: Any,
                 direction: str, loc: str, depth: int = 0) -> None:
        if old_node is None or new_node is None:
            return
        self.budget -= 1
        if self.budget < 0:
            if not self.budget_reported:
                self.budget_reported = True
                self.add("composition-not-compared", "info", loc, "comparison budget reached; deeper schemas not compared")
            return
        if depth > MAX_DEPTH:
            return
        old = _flatten(old_doc, old_node)
        new = _flatten(new_doc, new_node)
        if old is None or new is None:
            return
        if any(k in s for s in (old, new) for k in ("oneOf", "anyOf")):
            self.add("composition-not-compared", "info", loc, "oneOf or anyOf present; not compared")

        old_type, new_type = old.get("type"), new.get("type")
        if old_type is not None and new_type is not None and old_type != new_type:
            self.add("type-changed", "breaking", loc, f"type {old_type} changed to {new_type}")

        old_enum, new_enum = old.get("enum"), new.get("enum")
        if isinstance(old_enum, list) and isinstance(new_enum, list):
            removed = [v for v in old_enum if v not in new_enum]
            added = [v for v in new_enum if v not in old_enum]
            if removed:
                if direction == "request":
                    self.add("enum-narrowed", "breaking", loc, f"{len(removed)} enum value(s) removed from request schema")
                else:
                    self.add("enum-value-removed", "breaking", loc, f"{len(removed)} enum value(s) removed from response schema")
            if added and direction == "response":
                self.add("enum-value-added", "dangerous", loc, f"{len(added)} enum value(s) added to response schema")
        elif isinstance(new_enum, list) and not isinstance(old_enum, list):
            if direction == "request":
                self.add("enum-narrowed", "breaking", loc, "enum constraint added to request schema")
            else:
                self.add("enum-value-added", "dangerous", loc, "enum constraint added to response schema")

        old_props = old.get("properties") if isinstance(old.get("properties"), dict) else {}
        new_props = new.get("properties") if isinstance(new.get("properties"), dict) else {}
        old_req = set(old.get("required") or []) if isinstance(old.get("required"), list) else set()
        new_req = set(new.get("required") or []) if isinstance(new.get("required"), list) else set()
        for name in sorted(old_props):
            ploc = f"{loc}.{name}"
            if name not in new_props:
                if direction == "response":
                    self.add("response-field-removed", "breaking", ploc, "response field removed")
                else:
                    self.add("request-field-removed", "dangerous", ploc, "request field no longer declared")
                continue
            self._compare(old_doc, old_props[name], new_doc, new_props[name], direction, ploc, depth + 1)
        if direction == "request":
            for name in sorted(new_props):
                if name in new_req and name not in old_req:
                    self.add("required-field-added", "breaking", f"{loc}.{name}",
                             "field is now required" if name in old_props else "new required field")

        if "items" in old and "items" in new:
            self._compare(old_doc, old["items"], new_doc, new["items"], direction, f"{loc}[]", depth + 1)


def _media_schema(media: Any) -> Any:
    return media.get("schema") if isinstance(media, dict) else None


def _original_key(responses: dict[str, Any], upper_code: str) -> str:
    for key in responses:
        if str(key).upper() == upper_code:
            return key
    return upper_code


def diff_documents(old: dict[str, Any], new: dict[str, Any]) -> list[Finding]:
    findings = Differ(old, new).run()
    return sorted(findings, key=lambda f: (CATEGORY_ORDER[f.category], f.location, f.rule))


def render_text(old_name: str, new_name: str, findings: list[Finding]) -> str:
    lines = [f"spec_diff: {old_name} -> {new_name}"]
    for f in findings:
        lines.append(f"[{f.category}] {f.rule} {f.location}: {f.message}")
    counts = {c: sum(1 for f in findings if f.category == c) for c in CATEGORY_ORDER}
    lines.append(f"Summary: {counts['breaking']} breaking, {counts['dangerous']} dangerous, {counts['info']} info")
    return "\n".join(lines)


def build_report(old_name: str, new_name: str, findings: list[Finding]) -> dict[str, Any]:
    return {"old": old_name, "new": new_name, "findings": [asdict(f) for f in findings]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare two OpenAPI 3.x JSON documents for likely breaking changes. Read-only except --out.",
        epilog="Exit codes: 0 no breaking changes, 1 breaking changes found, 2 usage or input error.",
    )
    parser.add_argument("old", type=Path, help="baseline spec (the version consumers depend on)")
    parser.add_argument("new", type=Path, help="candidate spec")
    parser.add_argument("--format", choices=["text", "json"], default="text", help="stdout format (default: text)")
    parser.add_argument("--fail-on", choices=["breaking", "dangerous"], default="breaking",
                        help="exit 1 on breaking changes only (default), or also on dangerous ones")
    parser.add_argument("--out", type=Path, help="also write the JSON report to this file; never an input file")
    args = parser.parse_args(argv)

    try:
        old = load_spec(args.old)
        new = load_spec(args.new)
    except SpecError as exc:
        print(f"spec_diff: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.out is not None:
        if args.out.resolve() in (args.old.resolve(), args.new.resolve()):
            print("spec_diff: --out must not be one of the input files", file=sys.stderr)
            return EXIT_USAGE
        if not args.out.parent.is_dir():
            print("spec_diff: parent directory of --out does not exist", file=sys.stderr)
            return EXIT_USAGE

    findings = diff_documents(old, new)
    if args.format == "json":
        print(json.dumps(build_report(args.old.name, args.new.name, findings), indent=2))
    else:
        print(render_text(args.old.name, args.new.name, findings))
    if args.out is not None:
        try:
            args.out.write_text(json.dumps(build_report(args.old.name, args.new.name, findings), indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"spec_diff: cannot write --out: {exc.strerror or exc}", file=sys.stderr)
            return EXIT_USAGE

    blocking = {"breaking"} if args.fail_on == "breaking" else {"breaking", "dangerous"}
    return EXIT_BREAKING if any(f.category in blocking for f in findings) else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
