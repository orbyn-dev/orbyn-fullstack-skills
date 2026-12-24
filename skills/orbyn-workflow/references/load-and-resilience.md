# Load, resilience, and benchmark comparison

Read this before generating synthetic traffic, injecting network or container faults, or judging noisy benchmark runs. Pair every numeric claim with [explain the number](principles/explain-the-number.md) and the [performance playbook](../playbooks/perf-issue.md).

## Safety tiers

Classify every active test before running it. When a step sits on the border between two tiers, treat it as the stricter tier and ask.

| Tier | What it touches | Typical checks | Required gate |
| --- | --- | --- | --- |
| `passive` | Source, logs, traces, or read-only metadata; sends no test traffic | Static inspection, log queries, offline profile reads | Repository or artifact access only |
| `active-benign` | Named owned endpoint with low, bounded traffic | Staging smoke or average-load runs, localhost/CI Toxiproxy fault tests, read-only production `--smoke` | Explicitly named target host confirmed by the owner; no wildcards |
| `disruptive` | Can slow, exhaust, or alter a live target or shared cluster | Stress, spike, soak, and breakpoint runs; cluster/container/kernel fault injection; any production load above smoke | Signed written authorization record, numeric ceilings, non-production default, and a tested kill switch |

## Production pre-flight and hard refusals

Run load and fault work in staging or an isolated environment by default. Against production without a written authorization record, allow only read-only synthetic smoke checks (`<= 5 rps`, `1 VU`, `<= 300 s`, test tenant).

Before running controlled production load, verify every item below. Stop if any check is missing:

- **Signed record:** Names exact hostnames (no wildcards), an active UTC/offset time window, `max_rps`, `max_vus`, `max_duration_s`, on-call owner, and stop rules. Re-check HTTP redirects so traffic never leaves the allowlisted hosts.
- **Working telemetry & kill switch:** Error rate, tail latency, and saturation dashboards are live, on-call knows the window, no deploy or incident freeze is active, and the abort switch has been verified.
- **Isolation:** Synthetic or tagged accounts only, external webhooks/payments/email/SMS stubbed, and a cleanup step ready for tagged records.
- **Hosting policy:** Verify current cloud/hosting terms on the live provider page before running; apply whichever limit is stricter.

Refuse outright—even if requested—unowned or third-party hosts, unbounded rates (`0`, `inf`, missing limits), real personal data, disabling monitoring or alerts, and flooding/DoS traffic.

## Load shapes (k6)

Choose the smallest shape that answers the question. Always start with smoke, ramp up over minutes rather than jumping straight to peak, cap concurrency (`maxVUs`), and wire abort thresholds on error rate and tail latency.

| Shape | Purpose | Tier | Allowed environment |
| --- | --- | --- | --- |
| `smoke` | Verify script, routing, and basic health at minimal traffic (1–2 VUs) | `active-benign` | Staging; production only as read-only smoke |
| `average` | Sustain normal observed traffic for steady behavior | `active-benign` | Staging (production only with signed record) |
| `stress` | Push beyond normal traffic to observe degradation and backpressure | `disruptive` | Non-production |
| `spike` | Short sudden burst followed by return to baseline to test recovery | `disruptive` | Non-production |
| `soak` | Hold steady load over hours to expose leaks, pool drift, or disk growth | `disruptive` | Non-production |
| `breakpoint` | Climb steadily until failure to map hard capacity | `disruptive` | Non-production only |

For staging CI gates, define `k6` `thresholds` on tail latency and failure rate
(for example, `http_req_duration: ['p(95)<...']` and `http_req_failed: ['rate<...']`)
so a threshold breach exits non-zero and fails the CI job automatically. Before
reporting pass, run baseline (`OLD`) and candidate (`NEW`) on identical staging
hardware, fixture state, and traffic shape and compare their results directly.

## Workload models and measurement traps

- **Open vs. closed models (coordinated omission):** A closed-loop executor (`constant-vus`) waits for each response before starting the next request. When the target stalls, the sender pauses too, hiding the stalled window from the histogram (coordinated omission). Use an open-model arrival-rate executor (`constant-arrival-rate`, `ramping-arrival-rate`, or `wrk2 -R`) whenever you report throughput or latency percentiles. Reserve closed loops for fixed-concurrency user flows and label those results as closed.
- **Percentiles over averages:** Report `p50`, `p95`, and `p99` alongside sample count and IQR; an average masks tail spikes that users feel.
- **Keep comparisons fair:** Measure release builds (not debug), hold cold vs. warm cache state fixed, interleave baseline and candidate runs to spread thermal/background drift, ensure the compiler cannot optimize away benchmark work, and judge effects against a pre-declared minimum threshold rather than raw statistical significance alone.

## Generator saturation and aggregate limits

A saturated driver fakes a server bottleneck without raising errors. Watch the load generator's CPU, memory, NIC, open file descriptors, and ephemeral ports during every run. Distrust the numbers if driver CPU climbs past roughly 70–80% or the tool reports dropped iterations. Never put automatic retries inside a load script—retries multiply traffic across layers and distort latency.

Ceilings govern **total traffic across every concurrent worker or host**, not each worker alone. Sum planned RPS and VUs across all active agents (or pass `--agents N` to `check_ceilings.py`) before launching. Abort immediately—do not wait for the ramp to finish—if error rates cross the agreed threshold (default 1–5%), `p95`/`p99` breaches the SLO, 5xx/429/timeouts climb, or on-call alerts fire.

## Chaos and fault injection stop rules

Treat fault injection as a timed experiment: write down the steady-state baseline, inject one realistic fault scoped to a dedicated test node/namespace or local proxy, include hangs (open sockets that never reply) and hard TCP resets—not only latency—and confirm recovery back to baseline after stopping. Pair faults with client resilience checks: explicit timeouts on every outbound call, retries at one layer only with capped jittered backoff and budgets, and idempotency keys on mutating calls.

Verify each tool's rollback path before starting:

- **Toxiproxy** (`active-benign` on localhost/CI): remove the toxic (`toxiproxy-cli toxic remove ...`) or disable/delete the proxy. Protect its control port with `TOXIPROXY_AUTH_TOKEN` and avoid exposing it on all interfaces.
- **Pumba** (`disruptive`; container socket implies host root): preview first with `--dry-run` and `--max-targets`, always set `--duration` and `--max-duration`, and know `pumba revert --run-id <id>` and `status --check`.
- **Chaos Mesh** (`disruptive`, Kubernetes): scope selectors tightly by namespace/labels and keep network connectivity between the controller and chaos daemon intact so `NetworkChaos` rules can be cleaned up cleanly.
- **`tc netem`** (`disruptive`, root): filter traffic so SSH and control-plane connections are never impaired, schedule a timed rollback (`tc qdisc del dev <iface> root`), and never touch a shared host's primary interface without explicit owner approval.

## Helper scripts

Both helpers live in `skills/orbyn-workflow/scripts/`, use only the Python standard library, and touch no network.

### 1. Pre-flight ceiling check ([check_ceilings.py](../scripts/check_ceilings.py))

Run before any load or fault command. Built-in conservative defaults (never a substitute for owner or provider limits):

- **Staging:** `<= 50 rps`, `<= 20 VUs`, `<= 900 s`. Raise up to the hard cap (`500 rps`, `200 VUs`, `3600 s`) only with `--auth` and a matching `--max-rps` / `--max-vus` / `--max-duration-s` flag.
- **Production (`--smoke` without `--auth`):** read-only synthetic smoke only, `<= 5 rps`, `1 VU`, `<= 300 s`.
- **Production (with `--auth`):** bounded by the signed record and capped at `100 rps`, `50 VUs`, `3600 s`; refuses missing limits, expired windows, and unlisted or wildcard hosts.

Minimal markdown authorization record fields parsed by `--auth`:

```markdown
- Targets: api.example.test
- window: 2026-12-17T02:00Z/2026-12-17T03:00Z
- max_rps: 20
- max_vus: 10
- max_duration_s: 600
```

Exits `0` when within ceilings, `1` when refused, and `2` on invalid files or timestamps.

```bash
# Staging check (explicit hosts + allowlist; --agents multiplies per-agent rps/vus)
python3 skills/orbyn-workflow/scripts/check_ceilings.py \
  --env staging --rps 10 --vus 5 --agents 4 --duration 5m \
  --hosts staging.example.test --allow-host staging.example.test

# Production read-only smoke without an auth record (caps: <=5 rps, 1 VU, <=300s)
python3 skills/orbyn-workflow/scripts/check_ceilings.py \
  --env production --smoke --rps 2 --vus 1 --duration 60s \
  --hosts api.example.test --allow-host api.example.test

# Controlled production load with a signed markdown authorization record
python3 skills/orbyn-workflow/scripts/check_ceilings.py \
  --env production --rps 20 --vus 10 --duration 10m \
  --auth run/auth.md --hosts api.example.test
```

### 2. Noise-aware benchmark comparison ([bench_compare.py](../scripts/bench_compare.py))

Compares two sample files (one number per line or a JSON array; minimum 5 finite samples per side) using Hyndman–Fan type 7 percentiles and a seeded 10,000-iteration bootstrap 95% CI on `(candidate median - baseline median)`. Exits `0` for `faster` or `no detectable difference`, `1` for `slower` beyond `--min-effect`, and `2` on usage or input errors.

```bash
# Latency or memory (default: --lower-is-better, --min-effect 0.05, --seed 0)
python3 skills/orbyn-workflow/scripts/bench_compare.py \
  baseline.txt candidate.txt --min-effect 0.05 --seed 42

# Throughput (--higher-is-better) with machine-readable JSON output
python3 skills/orbyn-workflow/scripts/bench_compare.py \
  base_rps.json cand_rps.json --higher-is-better --min-effect 0.03 --json
```
