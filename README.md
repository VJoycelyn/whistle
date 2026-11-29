# Whistle

**The experiment referee for self-hosted Flagsmith.**

Flagsmith tells you which variation is ahead. Whistle tells you whether you're allowed to believe it — and then ships the winner for you.

[![Watch the 2:30 demo — a 100% winner on a 38/62 split](docs/video/thumbs/whistle-thumbnail.jpg)](https://youtu.be/17T6SpjF_2A)

*The demo runs 2:30 at 1080p, narrated and captioned.* It opens on a real self-hosted instance: three containers up, a warehouse connected, and six green doctor checks, then shows a 100% winner being refused because the split was 38/62.
*Same file in the repo: [docs/video/whistle-demo.mp4](docs/video/whistle-demo.mp4).*

*Release [v1.0.0](https://github.com/VJoycelyn/whistle/releases/tag/v1.0.0) has the video attached, if you would rather watch it than clone.*
**Try it in the browser:** [whistle-mwlkf4ok.manus.space/play](https://whistle-mwlkf4ok.manus.space/play) — drag the delivered split away from the configured one and press Ship. It refuses, and writes down why.

---

## Start here

Two commands, no Flagsmith install, no keys:

```bash
python3 -m venv .venv && ./.venv/bin/pip install -e ".[dev]"
./.venv/bin/whistle demo          # dashboard on http://localhost:8000
```

Against your own self-hosted Flagsmith instead:

```bash
cp .env.example .env              # environment key + management API key
docker compose up -d --build      # Flagsmith, Postgres, task processor, Whistle, demo shop
./.venv/bin/whistle doctor        # verifies the API and the warehouse connection
```

**How Whistle uses Flagsmith.** Flagsmith is the system of record, not a data source bolted on the side:

- It **reads** experiments, results and exposures from the Management API (`/experiments/`, `/experiments/{id}/results/`, `/experiments/{id}/exposures/`) and re-computes the statistics locally rather than trusting a single number.
- It **writes** back through documented endpoints: pause and complete an experiment, then patch the feature state so the winner gets 100% allocation and the losers 0% — the rollout happens on the same flag, so history is preserved.
- It **refuses** to act when Flagsmith's own data is not trustworthy — a sample-ratio mismatch or a guardrail breach blocks the rollout, and the audit log records who tried.

Remove Flagsmith and there is no product: the flag is the unit of work, the experiment is the question, and the rollout is the answer.

## The problem

A/B testing has a quiet failure mode: the maths is right, the data is wrong.

You launch a variant, watch the win probability climb, and roll it out. Then the metric doesn't move. Somewhere in the run, one of these happened:

- **The split broke.** A bucketing bug sent 62% of traffic to the treatment instead of 50%. Every confidence interval after that is fiction, even though the win probability still reads 99%. Flagsmith's results page does raise a sample-ratio warning here — the gap is that a warning on a page nobody has open is not enforcement.
- **A guardrail was ignored.** Checkout completion went up 12% — and so did payment errors. The primary metric was never the whole story.
- **Someone peeked.** The experiment was called early because it looked good on Tuesday, which is exactly when false positives look best.
- **Nobody shipped it.** The experiment reached 99% confidence, sat there for three weeks, and quietly decayed into a permanently-running flag.

Whistle is a self-hosted service that sits next to your Flagsmith instance and does the boring, disciplined parts: it checks that the traffic split is real, watches guardrail metrics, estimates how long a decision will take, and rolls the winner out to 100% on the same flag — with a human gate and an audit trail.

### What this adds to the Flagsmith results page

Flagsmith's own results page already warns about a sample-ratio mismatch, and that warning is the right first line of defence. Whistle is not a replacement for it. It is the enforcement layer around it:

- **Continuous** — it polls every running experiment in every environment on a schedule, so an experiment nobody opened this week still gets checked.
- **Quantitative** — it reports the chi-square p-value, the observed against the configured split, credible intervals and hours-to-decision, so a verdict can be argued with rather than taken on trust.
- **Enforcing** — it refuses to ship, pauses an experiment through the API when a guardrail breaches, and fails a deploy through `whistle gate` (exit 1). A banner asks; Whistle blocks.
- **Auditable** — every action and every refusal is recorded with the actor and the reason.
- **Guardrails** — Flagsmith's results are primary-metric oriented; Whistle compares secondary metrics against their budgets and pauses before more traffic lands.

```
Flagsmith  →  your app  →  exposures + conversions
     ↑                              │
     │                              ▼
  Whistle  ←──  Flagsmith Management API (results, exposures, flags)
     │
     └──  verdict: collecting · healthy · at risk · SRM · guardrail breach · ready to ship
```

![Architecture](docs/screenshots/architecture.png)

## Try it in one command

No Flagsmith install, no keys, no Docker:

```bash
git clone https://github.com/VJoycelyn/whistle && cd whistle
python3 -m venv .venv && ./.venv/bin/pip install -e ".[dev]"
./.venv/bin/whistle demo
```

Open <http://localhost:8000>. You get a mock Flagsmith instance serving five experiments in different states, with simulated traffic that keeps moving:

| Experiment | What it demonstrates |
| --- | --- |
| `checkout_button` | A conclusive winner, ready to ship, waiting on a human |
| `pricing_page` | A bucketing bug — 38/62 split, p ≈ 2e-288. **Do not trust these results** |
| `search_ranking` | A guardrail breach on latency: auto-paused, human paged |
| `onboarding_email` | Still collecting; Whistle estimates hours to a decision |
| `legacy_banner` | Already shipped; results frozen |

The mock exists so you can evaluate the referee without deploying anything. Everything it serves is shaped like the real Flagsmith API, and the same code paths run against a real instance.

## Self-hosted, with a real experiment

```bash
cp .env.example .env          # paste your environment key + master API key
docker compose up -d --build
```

That brings up **Flagsmith** (with Experimentation enabled), Postgres, **Whistle**, and a small **demo storefront** that runs a genuine experiment on a PayPal button:

| Service | URL | What it is |
| --- | --- | --- |
| Flagsmith | <http://localhost:8000> | Create a project + environment, then the `checkout_button` multivariate flag |
| Whistle | <http://localhost:8080> | The referee |
| Shop | <http://localhost:3000> | Records real exposures and conversions; `/simulate?n=400` generates traffic |

Then create the experiment — either with `whistle bootstrap`, which reproduces Flagsmith's own worked example exactly, or by hand in the dashboard:

```bash
whistle bootstrap --file examples/paypal-button.yaml   # flag, variation, metric, 10% rollout
```

`examples/paypal-button.yaml` mirrors [Flagsmith's PayPal walkthrough](https://docs.flagsmith.com/experimentation/example-paypal-button) — same flag name, variation key, metric event and hypothesis — so what you see here matches what the docs describe. Everything else in the flow:

```bash
whistle doctor                 # is the API reachable? is a warehouse connected?
whistle status                 # current verdict for every experiment
whistle watch --interval 30    # follow verdict changes live
whistle ship 7                 # end the experiment, roll the winner out to 100%
```

## What it actually checks

Every poll, per experiment:

**1. Sample ratio mismatch.** A chi-square goodness-of-fit test against the configured variation split. Below the threshold (`0.001` by default), the verdict is `srm` and Whistle refuses to ship, because the results are not trustworthy regardless of how good they look. This is the check that catches bucketing bugs, bot traffic and broken rollouts.

**2. The winner, with an interval.** A beta-binomial comparison against control with a Jeffreys prior: credible intervals per variation, a win probability per variation, and relative lift. Whistle computes these itself rather than trusting a single number from the API, so the dashboard can always explain *why* a variation is ahead.

**3. Enough data to decide.** Required sample size from your baseline rate and the smallest lift worth detecting, plus an estimate of hours remaining at the current enrolment rate. An experiment with 300 users is not "99% likely to win"; it is `collecting`.

**4. Guardrails.** Secondary metrics — errors, latency, refunds — compared against control. A breach pauses the experiment through the Flagsmith API and alerts a human. Guardrail samples can be pushed from CI or your APM:

```bash
whistle guardrail 104 --metric search_slow --variant model-v2 --successes 1540 --trials 10000
curl -X POST localhost:8000/api/guardrails -d '{"experiment_id":104,"metric":"search_slow","variant":"control","successes":820,"trials":10000}'
```

**5. The rollout.** When the verdict is `ready_to_ship`, Whistle ends the experiment and patches the flag so the winning variation gets 100% allocation and the losers get 0% — the same flag, so history is preserved. With `require_manual_approval: true` (the default) this waits for a click; with `auto_ship: true` on a policy it happens automatically and is recorded as `actor: auto`.

![Experiment detail](docs/screenshots/experiment-detail.png)

## Verdicts

| Verdict | Meaning | What Whistle does |
| --- | --- | --- |
| `collecting` | Not enough exposures or conversions to judge | Reports time to a decision |
| `healthy` | Running, balanced, no winner yet | Nothing |
| `at_risk` | Control is winning, or a guardrail is close to its budget | Flags it for review |
| `srm` | Traffic did not split as configured | Alerts; optional auto-pause; refuses to ship |
| `guardrail_breach` | A guardrail metric went past its budget | Alerts and pauses (configurable) |
| `ready_to_ship` | Conclusive winner, guardrails clean, sample reached | Requests approval or ships |
| `inconclusive` | Ran past its maximum runtime with no winner | Recommends stopping |
| `paused` / `shipped` / `stopped` | Reflecting Flagsmith's own state | — |

## Configuration

Copy [`whistle.yaml.example`](whistle.yaml.example) to `whistle.yaml`. Everything is optional; the defaults are deliberately conservative.

```yaml
flagsmith:
  api_url: ${FLAGSMITH_API_URL:-http://localhost:8000/api/v1/}
  environment_key: ${FLAGSMITH_ENVIRONMENT_KEY}
  api_key: ${FLAGSMITH_API_KEY}

referee:
  min_exposures_per_variant: 200
  srm_p_threshold: 0.001
  ship_chance_to_win: 0.95
  require_manual_approval: true
  auto_pause_on_guardrail_breach: true

experiments:
  checkout_button:
    control: control
    weights: { control: 50, show-paypal: 50 }
    guardrails:
      - metric: checkout_error
        max_relative_increase: 0.10
```

Environment variables override the file, so containers need no config mount: `FLAGSMITH_API_URL`, `FLAGSMITH_ENVIRONMENT_KEY`, `FLAGSMITH_API_KEY`, `WHISTLE_DB`, `WHISTLE_POLL_SECONDS`, `WHISTLE_REQUIRE_APPROVAL`, `WHISTLE_SLACK_WEBHOOK`, `WHISTLE_TOKEN` (require a token on mutating endpoints).

## HTTP API

Whistle is a service, not just a dashboard:

```http
GET  /api/experiments                  # latest verdict per experiment
GET  /api/experiments/{id}             # detail + history + decisions
POST /api/experiments/{id}/refresh     # recompute results in Flagsmith, re-judge
POST /api/experiments/{id}/actions/ship
POST /api/experiments/{id}/actions/pause
POST /api/experiments/{id}/actions/rollback
GET  /api/approvals                    # pending human gates
POST /api/approvals/{id}/approve
POST /api/guardrails                   # push a guardrail sample
GET  /api/audit                        # every action, who and why
```

Guard with `WHISTLE_TOKEN` and put it behind your VPN or SSO proxy. Whistle only needs a Flagsmith **Management API** key, and only uses documented endpoints.

## CLI

```
whistle demo                      # offline demo (mock Flagsmith + dashboard)
whistle serve                     # dashboard + API against a real instance
whistle status [--json]           # latest verdicts
whistle sync [--refresh]          # poll once, store snapshots
whistle gate [--fail-on ...]      # CI gate: exit 1 when a verdict blocks a deploy
whistle watch --interval 30       # follow verdict changes
whistle ship <id> [--force]       # end + roll out the winner
whistle pause <id>
whistle guardrail <id> --metric ... --variant ... --successes ... --trials ...
whistle bootstrap --file exp.yaml # create flag, metric and experiment from a spec
whistle doctor                    # check API, keys and warehouse connection
whistle prune --days 30           # trim local snapshot history
```

`whistle ship` refuses unless the referee called it ready. `--force` exists, is loud, and is recorded in the audit log.

## Drop it into your pipeline

Whistle is not only a dashboard. The same verdict engine is available as a CLI and as a
reusable GitHub Action, so a deploy can fail because the experiment behind it is not
trustworthy:

```yaml
- uses: your-org/whistle@main
  with:
    api-url: ${{ secrets.FLAGSMITH_API_URL }}
    api-key: ${{ secrets.FLAGSMITH_API_KEY }}
    environment-key: ${{ secrets.FLAGSMITH_ENVIRONMENT_KEY }}
    fail-on: at_risk,srm,guardrail_breach
```

Verdict changes also go out through Slack or any webhook, and guardrail samples can be
pushed from the job that measures them. See [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md)
for the action, the webhooks and the JSON API.

## How it's built

- **Python 3.10+**, FastAPI, SQLite, no build step for the frontend (hand-written HTML/CSS/JS).
- **Statistics in the standard library** — chi-square survival function, inverse normal, beta-binomial sampling — so the tool has no scientific Python dependency and the maths is testable in isolation.
- **69 tests**, including the exact payload shapes Flagsmith documents (`tests/test_client.py` pins them with `httpx.MockTransport`).
- **Fail-soft**: a Flagsmith outage, a rate-limited refresh or a missing guardrail never takes the service down; the last good snapshot stays visible with a `stale` marker.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the data flow and the reasoning behind each check.

## Honest limitations

- Experimentation is in beta at Flagsmith; result and exposure payload shapes may drift. Parsing is deliberately defensive, and unknown shapes degrade to `collecting` rather than guessing.
- Whistle polls. It is not a real-time stream processor, and it should not be your only alerting path for revenue-critical metrics.
- The SQLite store is single-node by design. Run one Whistle per environment; that is the intended deployment.
- Guardrail metrics are pushed, not pulled, because Flagsmith's metric API is primary-metric oriented.
- A 10% rollout means 90% of identities never enter the experiment. Whistle tests the split between *enrolled* variants, not the split across all traffic; it cannot see your total traffic, so an under-enrolling experiment looks healthy rather than thin.

## Hackathon

**Submission:** <https://github.com/VJoycelyn/whistle> · [submission checklist](docs/SUBMIT_GUIDE.md) · demo video: [`docs/video/whistle-demo.mp4`](docs/video/whistle-demo.mp4) (2:30, 1080p, narrated)

Built for [Toggle Wars: The Flagsmith Experimentation Hackathon](https://www.wemakedevs.org/hackathons/flagsmith) (26–29 November 2026), **Track 03 — Build on Open Source Flagsmith**. Whistle is designed to be reused: MIT licensed, `docker compose up` on your own Flagsmith, no proprietary pieces.

It is built against Flagsmith's experimentation requirements rather than around them: a connected warehouse (checked by `whistle doctor`), an events-capable SDK (`flagsmith>=6.3.0`), keyed variations, one identity for exposures and conversions, and a results refresh no more often than every five minutes. [COMPLIANCE.md](docs/COMPLIANCE.md) maps every published rule, every Track 03 criterion and every Flagsmith prerequisite to where it is satisfied.

- [Compliance review: rules, Track 03 criteria, Flagsmith prerequisites](docs/COMPLIANCE.md)
- [Provenance and originality: authorship, third-party code, prior art](docs/ORIGINALITY.md)
- [What Whistle took from each hackathon resource](docs/RESOURCES.md)
- [Project proposal](docs/PROPOSAL.md)
- [Architecture blueprint](docs/DESIGN.md)
- [Build plan for 26–29 Nov](docs/BUILD_PLAN.md)
- [Submission pack](docs/SUBMISSION.md)
- [Demo video script](docs/DEMO_SCRIPT.md)
- [Quickstart for judges](docs/QUICKSTART.md)

## License

MIT © Venetta Smithen
