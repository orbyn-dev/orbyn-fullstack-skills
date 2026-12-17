#!/usr/bin/env python3
# Adapted from Lelekhoa1812/Liam-SKILL.MD (skills/qa-tester/scripts/redact.py,
# rev 91ccbeb191103efc82cc5c86802b691f188d383b), MIT License.
# Copyright (c) 2026 Lelekhoa1812; Orbyn adaptations by Anh Dang and contributors.
# See LICENSE-liam-skill-md.txt in this directory for the full MIT license text.
"""Redact secrets from audit and capture evidence (text, JSON, HAR) before sharing.

Replaces matches with [REDACTED:<kind>]. Covers Authorization and
Proxy-Authorization values, Cookie and Set-Cookie values, bearer and basic
tokens, JWTs, private-key blocks, AWS access key ids, GitHub, Slack, Google,
Stripe and sk- style tokens, generic api_key / secret / password / token
assignments, sensitive URL query parameters, and (with --emails) email
addresses. Literal strings from --scrub are always removed.

Formats: plain text (pattern based); JSON (every key and string value is
walked, values under sensitive key names are replaced); HAR (request and
response headers, cookies, query strings, postData text and params, response
content text including base64 content, and URLs).

BEST EFFORT ONLY. Redaction is pattern based and will miss secrets that look
like ordinary text, are split across fields, or sit inside binary files.
trace.zip and screenshots are not rewritten (unpack a trace and redact its
text members, and review images by eye). A human must review the output
before it is shared. Always plant a canary secret in a test capture and run
--check to prove the scrub works on your capture style.

--check CANARY [CANARY ...]  fail with exit 1 if any canary survives in the
    output (also tests its URL-encoded and base64 forms). Combine with
    --check-only to test an existing file without writing anything.

Exit codes: 0 ok, 1 a canary survived, 2 bad input (missing file, binary
file, invalid usage).
"""
import argparse
import base64
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import urllib.parse

MARK = "[REDACTED:%s]"
_SENSITIVE_NAME = re.compile(
    r"(authorization|cookie|passw|pwd|secret|token|api[_-]?key|apikey|access[_-]?key|"
    r"private[_-]?key|credential|session|csrf|xsrf|signature)", re.I)
_QUERY_NAME = (r"(?:[A-Za-z0-9_.-]*(?:token|key|secret|passw|passwd|signature|auth|session|credential)"
               r"[A-Za-z0-9_.-]*|code|sig)")
_KEYISH = r"[A-Za-z0-9_.-]*(?:api[_-]?key|apikey|secret|passw(?:or)?d|passwd|pwd|token|access[_-]?key)[A-Za-z0-9_.-]*"

# (kind, compiled regex, replacement builder). Order matters: broad context first.
_PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|\Z)")
_AUTH_HDR = re.compile(r"(?i)(\b(?:proxy-)?authorization\s*:[ \t]*)([^\r\n\"']+)")
_COOKIE_HDR = re.compile(r"(?i)(\b(set-)?cookie\s*:[ \t]*)([^\r\n\"']+)")
_COOKIE_FLAG = re.compile(r"(?i)((?:\s-b|\s--cookie)[ =]+[\"']?)([^\"'\r\n]+)")
_BEARER = re.compile(r"(?i)\b(bearer)([ \t]+)([A-Za-z0-9\-._~+/]{4,}=*)")
_BASIC = re.compile(r"(?i)\b(basic)([ \t]+)([A-Za-z0-9+/]{8,}={0,2})")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*")
_TOKEN_SHAPES = [
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA|ANPA|ANVA|AIPA)[A-Z0-9]{16}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("slack-token", re.compile(r"\b(?:xox[abprs]-[A-Za-z0-9-]{10,}|xapp-[A-Za-z0-9-]{10,})")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("stripe-key", re.compile(r"\b[sr]k_(?:live|test)_[A-Za-z0-9]{16,}\b")),
    ("api-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
]
_ASSIGN_Q = re.compile(r"(?i)(\b" + _KEYISH + r")([\"']?[ \t]*[:=][ \t]*)([\"'])((?:(?!\3).){1,500}?)\3")
_ASSIGN_U = re.compile(r"(?i)(\b" + _KEYISH + r")([\"']?[ \t]*[:=][ \t]*)([^\s\"'&,;}\])]{3,})")
_QUERY = re.compile(r"(?i)([?&]" + _QUERY_NAME + r"=)([^&\s\"'#]+)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


class Redactor:
    def __init__(self, emails=False, scrub=()):
        self.emails = emails
        self.scrub = sorted({s for s in scrub if s}, key=len, reverse=True)
        self.counts = {}

    def _hit(self, kind):
        self.counts[kind] = self.counts.get(kind, 0) + 1
        return MARK % kind

    def text(self, s):
        if not s:
            return s
        for lit in self.scrub:
            if lit in s:
                n = s.count(lit)
                s = s.replace(lit, MARK % "scrub")
                self.counts["scrub"] = self.counts.get("scrub", 0) + n
        s = _PRIVATE_KEY.sub(lambda m: self._hit("private-key"), s)
        s = _AUTH_HDR.sub(lambda m: m.group(1) + self._hit("authorization"), s)
        s = _COOKIE_HDR.sub(lambda m: m.group(1) + self._hit("set-cookie" if m.group(2) else "cookie"), s)
        s = _COOKIE_FLAG.sub(lambda m: m.group(1) + self._hit("cookie"), s)
        s = _BEARER.sub(lambda m: m.group(1) + m.group(2) + self._hit("bearer") if not m.group(3).startswith("[REDACTED") else m.group(0), s)
        s = _BASIC.sub(lambda m: m.group(1) + m.group(2) + self._hit("basic-auth"), s)
        s = _JWT.sub(lambda m: self._hit("jwt"), s)
        for kind, rx in _TOKEN_SHAPES:
            s = rx.sub(lambda m, k=kind: self._hit(k), s)
        s = _ASSIGN_Q.sub(lambda m: m.group(0) if m.group(4).startswith("[REDACTED") else
                          m.group(1) + m.group(2) + m.group(3) + self._hit("secret") + m.group(3), s)
        s = _ASSIGN_U.sub(lambda m: m.group(0) if m.group(3).startswith("[REDACTED") else
                          m.group(1) + m.group(2) + self._hit("secret"), s)
        s = _QUERY.sub(lambda m: m.group(0) if m.group(2).startswith("[REDACTED") or m.group(2).startswith("%5BREDACTED")
                       else m.group(1) + self._hit("query-param"), s)
        if self.emails:
            s = _EMAIL.sub(lambda m: self._hit("email"), s)
        return s

    def _sensitive_value(self, name, value):
        """Redact a value stored under a sensitive name; return new value."""
        if isinstance(value, str) and value and not value.startswith("[REDACTED"):
            low = str(name).lower()
            kind = ("authorization" if "authorization" in low else "set-cookie" if "set-cookie" in low
                    else "cookie" if "cookie" in low else "secret")
            return self._hit(kind)
        return value

    def walk(self, node, key=None, in_cookies=False):
        if isinstance(node, dict):
            out = {}
            is_pair = "name" in node and "value" in node and isinstance(node.get("name"), str)
            for k, v in node.items():
                if is_pair and k == "value" and (in_cookies or _SENSITIVE_NAME.search(node["name"])):
                    out[k] = self._sensitive_value(node["name"] if not in_cookies else "cookie", v)
                elif k == "text" and key == "content" and node.get("encoding") == "base64" and isinstance(v, str):
                    out[k] = self._base64_text(v)
                elif isinstance(v, str) and _SENSITIVE_NAME.search(k) and k.lower() not in ("name",):
                    out[k] = self._sensitive_value(k, v)
                else:
                    out[k] = self.walk(v, k, in_cookies or k in ("cookies",))
            return out
        if isinstance(node, list):
            return [self.walk(x, key, in_cookies) for x in node]
        if isinstance(node, str):
            return self._maybe_json_or_text(node)
        return node

    def _maybe_json_or_text(self, s):
        t = s.strip()
        if t[:1] in "{[" and len(t) > 1:  # JSON embedded in a string (postData.text, response bodies)
            try:
                inner = json.loads(t)
            except ValueError:
                return self.text(s)
            return json.dumps(self.walk(inner), ensure_ascii=False)
        if "=" in t and "&" in t and "\n" not in t and " " not in t:  # urlencoded form body
            parts = []
            for piece in t.split("&"):
                name, sep, val = piece.partition("=")
                if sep and _SENSITIVE_NAME.search(urllib.parse.unquote_plus(name)) and val:
                    parts.append(name + "=" + self._hit("form-field"))
                else:
                    parts.append(self.text(piece))
            return "&".join(parts)
        return self.text(s)

    def _base64_text(self, v):
        try:
            raw = base64.b64decode(v, validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return self.text(v)
        return base64.b64encode(self._maybe_json_or_text(raw).encode("utf-8")).decode("ascii")


def redact_content(raw, redactor, hint=""):
    """Return (output_text, format_name)."""
    t = raw.lstrip()
    if hint.lower().endswith((".json", ".har")) or t[:1] in "{[":
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if data is not None:
            fmt = "har" if isinstance(data, dict) and isinstance(data.get("log"), dict) and "entries" in data["log"] else "json"
            return json.dumps(redactor.walk(data), indent=2, ensure_ascii=False) + "\n", fmt
    return redactor.text(raw), "text"


def check_canaries(output_text, canaries):
    """Return list of canaries (or encoded forms) still present."""
    leaked = []
    for c in canaries:
        forms = {c, urllib.parse.quote(c, safe=""), urllib.parse.quote_plus(c),
                 base64.b64encode(c.encode("utf-8")).decode("ascii"),
                 json.dumps(c)[1:-1]}
        if any(f and f in output_text for f in forms):
            leaked.append(c)
    return leaked


def read_text(path):
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("%s is not UTF-8 text (binary files such as trace.zip or images are not supported; "
                         "unpack archives and redact the text members)" % path)


def self_test():
    ok = True

    def expect(c, m):
        nonlocal ok
        if not c:
            ok = False
            print("SELF-TEST FAIL: " + m)

    canaries = ["CANARY-AUTH-7781", "CANARY-COOKIE-4402", "CANARY-BODY-9915", "CANARY-RESP-3306",
                "CANARY-SK-1180", "CANARY-MAIL-2209"]
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJDQU5BUlkifQ.sig_CANARY"
    har = {"log": {"version": "1.2", "entries": [{
        "request": {
            "method": "POST", "url": "https://t.example/api?token=CANARY-AUTH-7781&q=1",
            "headers": [{"name": "Authorization", "value": "Bearer CANARY-AUTH-7781"},
                        {"name": "Accept", "value": "application/json"}],
            "cookies": [{"name": "sid", "value": "CANARY-COOKIE-4402"}],
            "queryString": [{"name": "token", "value": "CANARY-AUTH-7781"}],
            "postData": {"mimeType": "application/json",
                         "text": json.dumps({"user": "a", "password": "CANARY-BODY-9915", "note": "mail CANARY-MAIL-2209@example.org"})}},
        "response": {"headers": [{"name": "Set-Cookie", "value": "sid=CANARY-COOKIE-4402; HttpOnly"}],
                     "cookies": [{"name": "sid", "value": "CANARY-COOKIE-4402"}],
                     "content": {"mimeType": "application/json", "encoding": "base64",
                                 "text": base64.b64encode(json.dumps({"api_key": "CANARY-RESP-3306", "jwt": jwt}).encode()).decode()}}}]}}
    r = Redactor(emails=True)
    out, fmt = redact_content(json.dumps(har), r, "x.har")
    expect(fmt == "har", "har not detected")
    expect(check_canaries(out, canaries) == [], "canary survived in HAR: %s" % check_canaries(out, canaries))
    expect(check_canaries(json.dumps(har), canaries) != [], "check must fail on raw HAR")
    expect("Accept" in out and "application/json" in out, "benign headers lost")
    json.loads(out)
    expect(redact_content(json.dumps(har), Redactor(), "x.har")[0] == redact_content(json.dumps(har), Redactor(), "x.har")[0], "not deterministic")
    r = Redactor()
    txt = ("curl -H 'Authorization: Bearer CANARY-AUTH-7781' -H 'Cookie: sid=CANARY-COOKIE-4402; a=b' https://t.example\n"
           "aws_key=AKIA" + "ABCDEFGHIJKLMNOP gh=ghp_" + "a" * 36 + " slack=xox" + "b-1234567890-abcdefghij\n"
           "password = \"two words CANARY-BODY-9915\"\nsk=sk" + "-CANARY-SK-1180aaaaaaaaaaaaaaaa jwt=" + jwt + "\n"
           "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIEvQIBADANBgkq\n-----END RSA " + "PRIVATE KEY-----\nmail CANARY-MAIL-2209@example.org\n")
    out, fmt = redact_content(txt, r, "x.txt")
    expect(fmt == "text", "text format")
    leaked = check_canaries(out, canaries[:2] + canaries[2:5])
    expect(leaked == [], "canary survived in text: %s" % leaked)
    for needle in ("AKIA" + "ABCDEFGHIJKLMNOP", "ghp_aaaa", "xox" + "b-1234", "MIIEvQ", "eyJhbGci"):
        expect(needle not in out, "%s survived" % needle)
    expect("CANARY-MAIL-2209" in out, "email must stay without --emails")
    expect("[REDACTED:private-key]" in out and "[REDACTED:jwt]" in out, "markers missing")
    out2, _ = redact_content(txt, Redactor(emails=True), "x.txt")
    expect("CANARY-MAIL-2209" not in out2, "email survived with --emails")
    out3, _ = redact_content("free text with CANARY-BODY-9915 only", Redactor(scrub=["CANARY-BODY-9915"]), "x.txt")
    expect("CANARY-BODY-9915" not in out3, "--scrub literal survived")
    # file level
    with tempfile.TemporaryDirectory() as td, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        src, dst = os.path.join(td, "in.har"), os.path.join(td, "out.har")
        with open(src, "w", encoding="utf-8") as fh:
            json.dump(har, fh)
        expect(main([src, dst, "--check"] + canaries[:5]) == 0, "redact + check should exit 0")
        expect(main([src, "--check-only", "--check", "CANARY-AUTH-7781"]) == 1, "check on raw file should exit 1")
        expect(main([dst, "--check-only", "--check", "CANARY-AUTH-7781"]) == 0, "check on redacted file should exit 0")
        expect(main([src, src]) == 2, "in-place write must be refused")
        bin_p = os.path.join(td, "b.bin")
        with open(bin_p, "wb") as fh:
            fh.write(b"\xff\xfe\x00")
        expect(main([bin_p, os.path.join(td, "o.bin")]) == 2, "binary input should exit 2")
    print("self-test %s" % ("ok" if ok else "FAILED"))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="file to redact (text, JSON or HAR)")
    ap.add_argument("output", nargs="?", help="where to write the redacted copy (never the input path)")
    ap.add_argument("--emails", action="store_true", help="also redact email addresses")
    ap.add_argument("--scrub", action="append", default=[], metavar="STRING",
                    help="literal string to always remove (repeatable); the scrub list for known secrets")
    ap.add_argument("--check", nargs="+", metavar="CANARY", help="fail with exit 1 if any canary string survives")
    ap.add_argument("--check-only", action="store_true", help="do not write; only run --check against input")
    ap.add_argument("--self-test", action="store_true", help="run built-in tests and exit")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.input:
        ap.error("input is required")
    if a.check_only:
        if not a.check:
            ap.error("--check-only needs --check CANARY ...")
    elif not a.output:
        ap.error("output is required (or use --check-only)")
    if not os.path.isfile(a.input):
        print("error: %s is not a file" % a.input, file=sys.stderr)
        return 2
    try:
        raw = read_text(a.input)
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    if a.check_only:
        out_text = raw
    else:
        if os.path.realpath(a.output) == os.path.realpath(a.input):
            print("error: output must differ from input (the original is never overwritten)", file=sys.stderr)
            return 2
        r = Redactor(emails=a.emails, scrub=a.scrub)
        out_text, fmt = redact_content(raw, r, a.input)
        os.makedirs(os.path.dirname(os.path.abspath(a.output)), exist_ok=True)
        with open(a.output, "w", encoding="utf-8") as fh:
            fh.write(out_text)
        total = sum(r.counts.values())
        print("redacted %d value(s) as %s -> %s" % (total, fmt, a.output))
        for k in sorted(r.counts):
            print("  %-16s %d" % (k, r.counts[k]))
        print("best effort only: a human must review the output before it is shared")
    if a.check:
        leaked = check_canaries(out_text, a.check)
        if leaked:
            print("FAIL: %d canary string(s) survive in %s: %s" %
                  (len(leaked), a.input if a.check_only else a.output, ", ".join(leaked)), file=sys.stderr)
            return 1
        print("check ok: none of %d canary string(s) found" % len(a.check))
    return 0


if __name__ == "__main__":
    sys.exit(main())
