# Architecture

![Architecture](screenshots/architecture.png)

## Shape of the thing

Whistle is a single Python service with four parts:

| Module | Responsibility |
| --- | --- |
| `flagsmith_api.py` | Typed client for the Flagsmith Management API. Every call maps to a documented endpoint; responses are normalised because list/detail/results/exposures use different envelopes. |
| `monitor.py` | Pure functions that turn a results payload plus an exposures payload into an `ExperimentSnapshot` with a verdict. No I/O, so it is fully unit-testable. |
| `referee.py` | Orchestration: poll, store, apply policy, alert, act. This is the only place that mutates Flagsmith. |
| `server.py` / `web/` | FastAPI endpoints and a hand-written dashboard. No build step. |

Supporting modules: `stats.py` (all the maths, standard library only), `store.py` (SQLite), `notify.py` (Slack-compatible + generic webhooks), `cli.py`, `bootstrap.py`, `mock_flagsmith.py`.

## The poll loop

```
every poll_seconds (default 60):
  experiments = GET /environments/{key}/experiments/
  for each experiment:
      results   = GET  .../experiments/{id}/results/     (+ POST refresh at most every 5 min)
      exposures = GET  .../experiments/{id}/exposures/
      snapshot  = build_snapshot(experiment, results, exposures, policy, guardrail samples)
      store.save_snapshot(snapshot)
      apply_policy(snapshot)      # alerts, optional auto-pause, optional auto-ship
```

Everything is read-only until policy says otherwise. Flagsmith's results refresh is rate limited to once every five minutes, so the client treats 429/409 on refresh as normal and reads the cached result instead of failing.

## Why these checks, in this order

The verdict is a short-circuit chain, ordered by how badly a wrong answer hurts:

1. **Ended or paused** — reflect reality first.
2. **Sample ratio mismatch** — if the split is wrong, every number below is meaningless. Nothing else can outrank this, including a 99.9% winner.
3. **Guardrail breach** — a real regression is worth more attention than a real improvement.
4. **Enough data** — required sample size from the baseline rate and target MDE, plus a floor on conversions. Under-sampled results are `collecting`, never `ready`.
5. **Winner vs control** — win probability against the ship threshold, with control leading reported as `at_risk` rather than silence.
6. **Runtime** — an experiment that has run past its budget without a winner is `inconclusive`, which is a decision too.

## Statistics

All implemented in `whistle/stats.py`, no SciPy:

- **Chi-square survival function** via the regularised incomplete gamma (series for `x < a+1`, Lentz continued fraction otherwise). Validated against table values in `tests/test_stats.py`.
- **Sample ratio mismatch**: chi-square goodness of fit of observed exposures against configured weights, `p < 0.001` by default. Weights come from the policy if present, else from the experiment rollout, and are only used when they actually map onto the variation names we observed — comparing an option id against a variation key would otherwise flag healthy traffic.
- **Beta-binomial comparison**: Jeffreys prior (`α = successes + 0.5`, `β = failures + 0.5`), 20,000 posterior draws with a fixed seed. Win probability is the share of draws in which each variation is the maximum; the 95% credible interval is the 2.5th/97.5th percentile of the draws. Deterministic, so the dashboard does not flicker between polls.
- **Required sample size**: two-proportion normal approximation with an inverse normal CDF (Acklam). Reported per variation, not total.
- **Time to decision**: remaining exposures divided by the observed enrolment rate per variation.

Whistle prefers Flagsmith's own `statistics` block when present and fills in the rest itself, so the dashboard can always show an interval and a reason even if a field is missing.

## Guardrails

Flagsmith's metric API is oriented around the primary metric, so guardrail signals are **pushed** rather than pulled:

```bash
whistle guardrail 104 --metric search_slow --variant control --successes 820 --trials 10000
curl -X POST localhost:8000/api/guardrails -H 'Content-Type: application/json' \
  -d '{"experiment_id":104,"metric":"search_slow","variant":"model-v2","successes":1540,"trials":10000}'
```

Samples are cumulative counters, stored per metric and variation, and compared as rates against control. That keeps Whistle agnostic about where the number comes from — a CI job, a Prometheus query, an APM export, or a nightly SQL job. A missing sample is "no data", never a breach.

## Acting on Flagsmith

| Action | Endpoint |
| --- | --- |
| Pause | `POST .../experiments/{id}/pause/` |
| End | `POST .../experiments/{id}/complete/` |
| Roll out winner | `PATCH .../featurestates/{id}/` with the winning option at 100% and the rest at 0% |
| Roll back | same PATCH, all allocations at 0, value back to control |

Shipping is deliberately two steps: end the experiment (which unlocks the flag), then patch the feature state. The order is asserted in `tests/test_referee.py::test_ship_completes_then_promotes_winner`.

Whistle never deletes variations. Removing the losing options is a human decision with its own review; the tool leaves them at 0% so the history stays intact and a rollback is one click.

## Storage

SQLite, four tables: `snapshots` (every poll, for history and trend lines), `decisions` (who did what, when, why — the audit log), `approvals` (the human gate), `guardrail_samples`, `alerts` (with de-duplication so a persistent breach pages once an hour, not every poll).

The store is deliberately single-node. One Whistle per environment; scale by running more instances against different environments, not by clustering this one.

## Failure behaviour

- A Flagsmith error never crashes the loop; the exception is logged, the last snapshot stays visible.
- A results refresh that is rate limited is treated as success.
- A malformed or unfamiliar payload degrades to `collecting` rather than inventing numbers.
- Webhook delivery failures are logged and do not block a decision.
- `whistle ship` refuses unless the verdict is `ready_to_ship`; `--force` is available, is explicit, and is recorded with the actor.

## Extending it

The obvious next steps, in order of value:

1. **A GitHub Action** that comments the verdict on the PR that introduces a flag.
2. **Sequential testing** (always-valid p-values) so "peeking" is safe rather than forbidden.
3. **CUPED / variance reduction** using pre-period covariates, which is the biggest practical win for small samples.
4. **Multiple comparisons correction** when several experiments share a metric.
5. **A ClickHouse-backed store** for teams running many concurrent experiments.
