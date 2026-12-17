#!/usr/bin/env python3
# Adapted from Lelekhoa1812/Liam-SKILL.MD (skills/qa-tester/scripts/check_ceilings.py,
# revision 91ccbeb191103efc82cc5c86802b691f188d383b), MIT License.
# Copyright (c) 2026 Lelekhoa1812; Orbyn adaptations by Anh Dang and contributors.
# Full license text: LICENSE-liam-skill-md.txt
"""Check a planned load or fault setting against conservative safety ceilings.

Run this before any script that generates load, and pass the AGGREGATE numbers
for all concurrent testers or pass per-agent numbers with --agents N. The
ceilings below are orbyn-workflow's recommended conservative defaults. They are
not provider rules, not a standard, and not a substitute for the target owner's
written limits.

Usage:
  check_ceilings.py --env staging|production --rps N --vus N --duration S
      [--agents N] [--auth FILE] [--hosts HOST ...] [--allow-host HOST ...]
      [--max-rps N] [--max-vus N] [--max-duration-s N] [--smoke] [--now ISO]

Ceilings (module constants):
  staging                      rps <= 50, vus <= 20, duration <= 900 s.
                               Raise them with --max-rps / --max-vus /
                               --max-duration-s, but only when --auth is given
                               and the record states a value at least as high
                               (up to the staging hard caps 500 rps, 200 vus,
                               3600 s). A record may also lower the ceilings.
  production, no record        refused, unless --smoke is given: read-only
                               synthetic smoke only, rps <= 5, vus <= 1,
                               duration <= 300 s.
  production, with --auth      values must not exceed max_rps, max_vus and
                               max_duration_s parsed from the record (a record
                               without max_rps and max_vus is refused; a
                               missing max_duration_s falls back to 300 s) and
                               never exceed the production hard caps
                               rps <= 100, vus <= 50, duration <= 3600 s.
                               The record must also name a window, and at
                               least one --hosts value that appears in it.
Hosts (every environment, including --smoke): --hosts must name every host the
run will hit, and each one must be listed. When --allow-host is given, each
host must be in it. Without --allow-host, each host must be named in the
--auth record. A run with no --hosts is refused, because an unnamed host cannot
be checked against the list.

Always refused: rps, vus or agents of 0, negative, nan, inf, unbounded,
unlimited or missing; missing or unbounded duration; wildcard hosts; hosts that
are not listed as above; no --hosts at all; production without --auth (except
--smoke).

Record format read from markdown (one per line, bullets and bold are fine):
max_rps: 20, max_vus: 10, max_duration_s: 600,
window: 2026-12-10T02:00Z/2026-12-10T03:00Z (two ISO timestamps separated by
/, " to " or " - " are checked against the current time; other formats only
need to be non-empty and are flagged for manual confirmation).

Exit codes: 0 within ceilings, 1 refused (reasons printed), 2 bad input.
"""
import argparse
import datetime
import math
import re
import sys

STAGING_DEFAULT = {"rps": 50.0, "vus": 20, "duration": 900.0}
STAGING_HARD = {"rps": 500.0, "vus": 200, "duration": 3600.0}
PROD_SMOKE = {"rps": 5.0, "vus": 1, "duration": 300.0}
PROD_HARD = {"rps": 100.0, "vus": 50, "duration": 3600.0}
REMINDER = (
    "REMINDER: ceilings apply to ALL testers together. Sum rps and vus across "
    "every agent or generator running at the same time (or pass --agents N)."
)
_UNBOUNDED = {
    "", "inf", "+inf", "-inf", "infinity", "nan",
    "unbounded", "unlimited", "max", "none", "null", "no-limit",
}


def parse_number(raw, name, integer=False, suffixes=False):
    """Return (value, error)."""
    if raw is None:
        return None, "%s is missing (an explicit bounded value is required)" % name
    s = str(raw).strip().lower()
    if s in _UNBOUNDED:
        return None, "%s %r is unbounded or not a number" % (name, raw)
    mult = 1.0
    if suffixes:
        m = re.match(r"^([0-9.]+)\s*([smh])$", s)
        if m:
            s, mult = m.group(1), {"s": 1.0, "m": 60.0, "h": 3600.0}[m.group(2)]
    try:
        v = float(s) * mult
    except ValueError:
        return None, "%s %r is not a number" % (name, raw)
    if math.isnan(v) or math.isinf(v):
        return None, "%s %r is not finite" % (name, raw)
    if v <= 0:
        return None, "%s must be greater than 0 (got %s); 0 often means unlimited in load tools" % (name, raw)
    if integer:
        if v != int(v):
            return None, "%s must be a whole number (got %s)" % (name, raw)
        v = int(v)
    return v, None


def norm_host(h):
    h = h.strip().lower()
    h = re.sub(r"^[a-z][a-z0-9+.-]*://", "", h)
    h = h.split("/")[0].split("?")[0]
    if "@" in h:
        h = h.rsplit("@", 1)[1]
    if h.startswith("["):  # ipv6 literal
        return h.split("]")[0] + "]"
    return h.split(":")[0]


def is_wildcard(h):
    return any(c in h for c in "*?%") or h.startswith(".") or h in ("", "0.0.0.0") or "/" in h


def parse_auth(text):
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            name, val = (cells[0], cells[1]) if len(cells) >= 2 else ("", "")
        else:
            m = re.match(r"^(?:[-*+]\s*)?(?:\*\*)?([A-Za-z][A-Za-z _-]*?)(?:\*\*)?\s*[:=]\s*(?:\*\*)?(.*?)\s*$", line)
            if not m:
                continue
            name, val = m.group(1), m.group(2)
        k = re.sub(r"[\s-]+", "_", name.strip().strip("*").lower())
        k = {"max_duration": "max_duration_s", "max_duration_seconds": "max_duration_s"}.get(k, k)
        val = val.strip().strip("*").strip()
        if k in ("max_rps", "max_vus", "max_duration_s", "window") and k not in out:
            if val and not re.match(r"^(<.*>|tbd|n/?a|none|-+)$", val, re.I):
                out[k] = val
    for k in ("max_rps", "max_vus", "max_duration_s"):
        if k in out:
            m = re.match(r"^([0-9]+(?:\.[0-9]+)?)", out[k])
            out[k] = m.group(1) if m else None
    return out


def host_named(host, text):
    """True when host appears as a whole host name in text (not as part of a longer name)."""
    return re.search(r"(?<![a-z0-9.-])" + re.escape(host.lower()) + r"(?![a-z0-9.-])", text.lower()) is not None


def parse_window(val):
    parts = re.split(r"\s*(?:/|\bto\b|\buntil\b|\s[-–]\s)\s*", val.strip())
    if len(parts) != 2:
        return None

    def one(p):
        p = p.strip().replace("Z", "+00:00").replace("z", "+00:00")
        try:
            d = datetime.datetime.fromisoformat(p)
        except ValueError:
            return None
        return d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)

    a, b = one(parts[0]), one(parts[1])
    return (a, b) if a and b and b > a else None


def check(
    args_env,
    rps,
    vus,
    duration,
    auth_text=None,
    hosts=(),
    allow_hosts=(),
    overrides=None,
    smoke=False,
    now=None,
    agents="1",
):
    """Return (problems, notes, effective_caps)."""
    problems, notes = [], []
    overrides = overrides or {}
    r, e = parse_number(rps, "rps")
    problems += [e] if e else []
    v, e = parse_number(vus, "vus", integer=True)
    problems += [e] if e else []
    d, e = parse_number(duration, "duration", suffixes=True)
    problems += [e] if e else []
    n_agents, e = parse_number(agents, "agents", integer=True)
    problems += [e] if e else []

    total_r = r * n_agents if (r is not None and n_agents is not None) else r
    total_v = v * n_agents if (v is not None and n_agents is not None) else v
    if n_agents is not None and n_agents > 1 and total_r is not None and total_v is not None:
        notes.append(
            "aggregate across %d agents: %s rps, %s vus"
            % (n_agents, _fmt(total_r), _fmt(total_v))
        )

    # hosts: every host the run hits must be named and listed
    rec = parse_auth(auth_text) if auth_text is not None else {}
    if not hosts:
        problems.append("no --hosts given: name every host the run will hit, because an unnamed host cannot be checked")
    for h in list(hosts) + list(allow_hosts):
        if is_wildcard(norm_host(h)):
            problems.append("host %r is a wildcard or not a single host name; name each host explicitly" % h)
    allowed = {norm_host(h) for h in allow_hosts}
    for h in hosts:
        n = norm_host(h)
        if allowed:
            if n not in allowed:
                problems.append("host %r is not in --allow-host" % h)
        elif not (auth_text is not None and host_named(n, auth_text)):
            problems.append("host %r is not listed: pass --allow-host or name the host in the auth record" % h)
    caps = None

    if args_env == "staging":
        caps = dict(STAGING_DEFAULT)
        for key, flag, kind in (
            ("rps", "max_rps", "max-rps"),
            ("vus", "max_vus", "max-vus"),
            ("duration", "max_duration_s", "max-duration-s"),
        ):
            if overrides.get(flag) is None:
                continue
            ov, e = parse_number(overrides[flag], "--" + kind, integer=(key == "vus"))
            if e:
                problems.append(e)
                continue
            if auth_text is None:
                problems.append("--%s override needs --auth with the same limit recorded" % kind)
                continue
            rv = rec.get(flag)
            if rv is None or float(rv) < ov:
                problems.append(
                    "--%s %s is not backed by the auth record (%s)"
                    % (kind, overrides[flag], "no %s line" % flag if rv is None else "record says %s" % rv)
                )
                continue
            caps[key] = min(ov, STAGING_HARD[key])
            if ov > STAGING_HARD[key]:
                problems.append("--%s %s exceeds the staging hard cap %s" % (kind, overrides[flag], STAGING_HARD[key]))
        for key, flag in (("rps", "max_rps"), ("vus", "max_vus"), ("duration", "max_duration_s")):
            if rec.get(flag):
                caps[key] = min(caps[key], float(rec[flag]))
    elif args_env == "production":
        if auth_text is None:
            if smoke:
                caps = dict(PROD_SMOKE)
                notes.append("production smoke mode: read-only synthetic requests only, no load")
            else:
                problems.append(
                    "production needs --auth (a filled authorization record); without one only --smoke "
                    "(read-only synthetic checks within rps 5, vus 1, 300 s) is allowed"
                )
        else:
            caps = {}
            if not rec.get("window"):
                problems.append("auth record names no window: line")
            else:
                win = parse_window(rec["window"])
                if win is None:
                    notes.append("window %r is not two ISO timestamps; confirm by hand that now is inside it" % rec["window"])
                else:
                    t = now or datetime.datetime.now(datetime.timezone.utc)
                    if not (win[0] <= t <= win[1]):
                        problems.append("current time is outside the authorized window %s" % rec["window"])
                    if d is not None and d > (win[1] - win[0]).total_seconds():
                        problems.append("duration %ss is longer than the authorized window" % int(d))
            for key, flag in (("rps", "max_rps"), ("vus", "max_vus")):
                if rec.get(flag) is None:
                    problems.append("auth record states no %s: production load is refused without it" % flag)
                    caps[key] = 0
                else:
                    caps[key] = min(float(rec[flag]), PROD_HARD[key])
                    if float(rec[flag]) > PROD_HARD[key]:
                        notes.append(
                            "record allows %s %s but the workflow production hard cap %s applies (not a provider rule)"
                            % (flag, rec[flag], PROD_HARD[key])
                        )
            for h in hosts:
                if not host_named(norm_host(h), auth_text):
                    problems.append("host %r is not named in the auth record" % h)
            if rec.get("max_duration_s"):
                caps["duration"] = min(float(rec["max_duration_s"]), PROD_HARD["duration"])
            else:
                caps["duration"] = PROD_SMOKE["duration"]
                notes.append("record states no max_duration_s: using %ss" % int(PROD_SMOKE["duration"]))
    if caps:
        for key, val, unit in (("rps", total_r, "rps"), ("vus", total_v, "vus"), ("duration", d, "s")):
            if val is not None and val > caps[key]:
                prefix = "aggregate " if (n_agents is not None and n_agents > 1 and key in ("rps", "vus")) else ""
                problems.append(
                    "%s%s %s exceeds the ceiling %s for this setting"
                    % (prefix, unit, _fmt(val), _fmt(caps[key]))
                )
    return problems, notes, caps


def _fmt(x):
    return str(int(x)) if float(x) == int(x) else str(x)


def self_test():
    ok = True
    n_checks = 0

    def expect(c, m):
        nonlocal ok, n_checks
        n_checks += 1
        if not c:
            ok = False
            print("SELF-TEST FAIL: " + m)

    now = datetime.datetime(2026, 12, 10, 2, 30, tzinfo=datetime.timezone.utc)
    auth = (
        "# Authorization\n- Targets: staging.example.test, api.example.test\n"
        "- window: 2026-12-10T02:00Z/2026-12-10T03:00Z\n"
        "- max_rps: 20\n- **max_vus**: 10\n- max_duration_s: 600\n"
    )
    STG = ["staging.example.test"]

    def p(env, rps, vus, dur, **kw):
        kw.setdefault("hosts", STG)
        kw.setdefault("allow_hosts", STG)
        return check(env, rps, vus, dur, now=now, **kw)[0]

    # load and duration bounds (staging)
    expect(not p("staging", "10", "5", "300"), "staging in range refused")
    expect(p("staging", "51", "5", "300"), "staging rps over ceiling accepted")
    expect(p("staging", "10", "21", "300"), "staging vus over ceiling accepted")
    expect(p("staging", "10", "5", "901"), "staging duration over ceiling accepted")
    expect(p("staging", "20", "8", "300", agents="3"), "aggregate staging breach accepted")
    expect(not p("staging", "10", "5", "300", agents="4"), "aggregate staging within ceiling refused")
    for bad in ("0", "-1", "inf", "unbounded", "nan", "", "abc"):
        expect(p("staging", bad, "5", "300"), "rps %r accepted" % bad)
    expect(p("staging", "10", "5", None), "missing duration accepted")
    expect(p("staging", "10", "5", "unbounded"), "unbounded duration accepted")
    expect(not p("staging", "10", "5", "5m"), "5m duration refused")
    expect(p("staging", "100", "5", "300", overrides={"max_rps": "100"}), "override without auth accepted")
    expect(not p("staging", "100", "5", "300", overrides={"max_rps": "100"}, auth_text="- max_rps: 100\n"), "backed override refused")
    expect(p("staging", "100", "5", "300", overrides={"max_rps": "100"}, auth_text="- max_rps: 60\n"), "unbacked override accepted")
    expect(p("staging", "30", "5", "300", auth_text="- max_rps: 20\n"), "record lowering staging cap ignored")

    # production and smoke
    expect(p("production", "1", "1", "60"), "production without record accepted")
    expect(not p("production", "5", "1", "300", smoke=True), "smoke within caps refused")
    expect(p("production", "6", "1", "300", smoke=True), "smoke over rps accepted")
    expect(p("production", "5", "2", "300", smoke=True), "smoke over vus accepted")
    expect(not p("production", "20", "10", "600", auth_text=auth, hosts=["api.example.test"], allow_hosts=["api.example.test"]),
           "production within record refused")
    expect(p("production", "21", "10", "600", auth_text=auth, hosts=["api.example.test"], allow_hosts=["api.example.test"]),
           "production over record rps accepted")
    expect(p("production", "20", "10", "601", auth_text=auth, hosts=["api.example.test"], allow_hosts=["api.example.test"]),
           "production over record duration accepted")
    expect(p("production", "20", "10", "600", auth_text=auth, hosts=["other.example.test"], allow_hosts=["other.example.test"]),
           "host outside record accepted")
    expect(p("production", "20", "10", "600", auth_text=auth.replace("- max_vus", "- x").replace("**max_vus**", "x"),
             hosts=["api.example.test"], allow_hosts=["api.example.test"]), "record without max_vus accepted")
    expect(check("production", "20", "10", "600", auth_text=auth, hosts=["api.example.test"], allow_hosts=["api.example.test"],
                 now=now + datetime.timedelta(hours=2))[0], "outside window accepted")
    big = "- window: 2026-12-10T00:00Z/2026-12-11T00:00Z\n- max_rps: 500\n- max_vus: 500\n- max_duration_s: 600\n- targets: a.example.test\n"
    expect(p("production", "101", "10", "60", auth_text=big, hosts=["a.example.test"], allow_hosts=["a.example.test"]),
           "production hard cap rps not enforced")
    expect(p("production", "10", "51", "60", auth_text=big, hosts=["a.example.test"], allow_hosts=["a.example.test"]),
           "production hard cap vus not enforced")

    # hosts: a run must name its hosts, and each host must be listed
    expect(p("staging", "10", "5", "300", hosts=[], allow_hosts=[]), "run with no --hosts accepted")
    expect(p("staging", "10", "5", "300", hosts=[], allow_hosts=STG), "run with --allow-host but no --hosts accepted")
    expect(p("staging", "10", "5", "300", hosts=[], auth_text=auth), "run with auth record but no --hosts accepted")
    expect(p("production", "5", "1", "300", smoke=True, hosts=[], allow_hosts=[]), "smoke with no --hosts accepted")
    expect(p("staging", "10", "5", "300", hosts=["*.example.test"]), "wildcard host accepted")
    expect(p("staging", "10", "5", "300", hosts=["a.example.test"], allow_hosts=["b.example.test"]), "unlisted host accepted")
    expect(not p("staging", "10", "5", "300", hosts=["https://a.example.test:8443/x"], allow_hosts=["a.example.test"]), "listed host refused")
    expect(p("staging", "10", "5", "300", hosts=["a.example.test"], allow_hosts=[]),
           "host not in --allow-host or record accepted when no allowlist is given")
    expect(not p("staging", "10", "5", "300", hosts=["a.example.test"], allow_hosts=[], auth_text="- Targets: a.example.test\n"),
           "host named in the auth record refused when no --allow-host")
    expect(p("staging", "10", "5", "300", hosts=["a.example.test"], allow_hosts=[], auth_text="- Targets: a.example.test.evil.test\n"),
           "host matched as a prefix of a longer name in the record")
    expect(p("staging", "10", "5", "300", hosts=["example.test"], allow_hosts=[], auth_text="- Targets: staging.example.test\n"),
           "host matched as a suffix of a longer name in the record")
    expect(not p("staging", "10", "5", "300", hosts=["a.example.test", "b.example.test"], allow_hosts=["a.example.test", "b.example.test"]),
           "two listed hosts refused")
    expect(p("staging", "10", "5", "300", hosts=["a.example.test", "c.example.test"], allow_hosts=["a.example.test", "b.example.test"]),
           "second unlisted host accepted")

    # parsing and windows
    expect(parse_window("2026-12-10T02:00Z to 2026-12-10T03:00Z") is not None, "window 'to' form")
    print("self-test %s (%d checks)" % ("ok" if ok else "FAILED", n_checks))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", choices=["staging", "production"], help="target environment")
    ap.add_argument("--rps", help="planned requests per second (aggregate, or per agent with --agents)")
    ap.add_argument("--vus", help="planned virtual users or connections (aggregate, or per agent with --agents)")
    ap.add_argument("--duration", help="planned duration in seconds (or 30s, 5m, 1h)")
    ap.add_argument("--agents", default="1", help="number of concurrent load agents/generators (default 1)")
    ap.add_argument("--auth", help="filled authorization record (markdown)")
    ap.add_argument("--hosts", nargs="+", default=[], help="hosts the run will hit")
    ap.add_argument("--allow-host", nargs="+", default=[], dest="allow_host", help="the only hosts permitted")
    ap.add_argument("--max-rps", help="staging override; must be backed by the auth record")
    ap.add_argument("--max-vus", help="staging override; must be backed by the auth record")
    ap.add_argument("--max-duration-s", help="staging override; must be backed by the auth record")
    ap.add_argument("--smoke", action="store_true", help="production without a record: read-only synthetic smoke only")
    ap.add_argument("--now", help="ISO timestamp to use instead of the clock (for tests)")
    ap.add_argument("--self-test", action="store_true", help="run built-in tests and exit")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.env:
        ap.error("--env is required")
    auth_text = None
    if a.auth:
        try:
            with open(a.auth, encoding="utf-8") as fh:
                auth_text = fh.read()
        except OSError as exc:
            print("error: cannot read --auth: %s" % exc, file=sys.stderr)
            return 2
    now = None
    if a.now:
        try:
            now = datetime.datetime.fromisoformat(a.now.replace("Z", "+00:00"))
            if now.tzinfo is None:
                now = now.replace(tzinfo=datetime.timezone.utc)
        except ValueError:
            print("error: --now must be an ISO timestamp", file=sys.stderr)
            return 2
    problems, notes, caps = check(
        a.env,
        a.rps,
        a.vus,
        a.duration,
        auth_text,
        a.hosts,
        a.allow_host,
        {"max_rps": a.max_rps, "max_vus": a.max_vus, "max_duration_s": a.max_duration_s},
        a.smoke,
        now,
        a.agents,
    )
    for n in notes:
        print("note: " + n)
    if problems:
        print("REFUSED (%d problem(s)):" % len(problems))
        for x in problems:
            print("  - " + x)
        print(REMINDER)
        return 1
    n_agents = parse_number(a.agents, "agents", integer=True)[0]
    total_rps = parse_number(a.rps, "rps")[0] * n_agents
    total_vus = parse_number(a.vus, "vus", integer=True)[0] * n_agents
    total_dur = parse_number(a.duration, "d", suffixes=True)[0]
    print(
        "OK: rps %s, vus %s, duration %ss are within the ceilings (rps <= %s, vus <= %s, duration <= %ss)"
        % (_fmt(total_rps), _fmt(total_vus), _fmt(total_dur), _fmt(caps["rps"]), _fmt(caps["vus"]), _fmt(caps["duration"]))
    )
    print("These are recommended workflow ceilings, not provider rules. Use a ramp, a kill switch and abort conditions.")
    print(REMINDER)
    return 0


if __name__ == "__main__":
    sys.exit(main())
