# Integrations

Whistle is built to sit inside the tools a team already uses. Everything below talks to
your own Flagsmith instance over the documented Management API — no forks, no patches,
no private endpoints.

| Integration | What it does | Where |
| --- | --- | --- |
| Self-hosted Docker stack | Flagsmith + Postgres + task processor + Whistle + demo shop | [`docker-compose.yml`](../docker-compose.yml) |
| CLI | `status`, `sync`, `gate`, `ship`, `pause`, `guardrail`, `doctor`, `bootstrap` | [`whistle/cli.py`](../whistle/cli.py) |
| CI gate | Fails a pipeline when an experiment cannot be trusted | `whistle gate`, [`action.yml`](../action.yml) |
| Slack | Posts a message when a verdict changes | `notifications.slack_webhook` |
| Generic webhook | POSTs a JSON payload to any endpoint (Linear, Discord, n8n, your own service) | `notifications.generic_webhook` |
| HTTP API + dashboard | Read verdicts, approve a rollout, inspect the audit log | `/api/*`, `/` |
| Python SDK demo app | A storefront that runs a real experiment through the Flagsmith SDK | [`demo/shop/app.py`](../demo/shop/app.py) |

## 1. GitHub Actions: gate a deploy on experiment health

Shipping a feature and shipping a *broken experiment* are two different risks. The
action runs `whistle gate`, which polls Flagsmith, evaluates every running experiment
and exits non-zero when one is in a blocking verdict.

```yaml
# .github/workflows/deploy.yml
name: deploy
on:
  push:
    branches: [main]

jobs:
  experiment-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: your-org/whistle@main
        with:
          api-url: ${{ secrets.FLAGSMITH_API_URL }}
          api-key: ${{ secrets.FLAGSMITH_API_KEY }}
          environment-key: ${{ secrets.FLAGSMITH_ENVIRONMENT_KEY }}
          fail-on: at_risk,srm,guardrail_breach

  deploy:
    needs: experiment-gate
    runs-on: ubuntu-latest
    steps:
      - run: ./deploy.sh
```

The action also exports the full JSON report as the `verdicts` output, so a later step
can comment it onto a pull request.

Run the same check locally — no Docker, no CI:

```bash
export FLAGSMITH_API_URL=http://localhost:8000/api/v1/
export FLAGSMITH_API_KEY=ser.xxxxxxxx
export FLAGSMITH_ENVIRONMENT_KEY=your-env-key

whistle gate
whistle gate --fail-on srm --json | jq '.blocking'
whistle gate --no-sync          # reuse the last stored snapshots
```

Exit codes: `0` every experiment is safe, `1` at least one experiment blocked the gate,
`2` configuration or connection error.

## 2. Slack

Create an incoming webhook in Slack, then:

```bash
export WHISTLE_SLACK_WEBHOOK=https://hooks.slack.com/services/...
whistle watch
```

Alerts are de-duplicated: the same verdict for the same experiment is sent at most once
per 60 minutes, so a permanently-broken experiment does not spam the channel.

## 3. Any other endpoint

`notifications.generic_webhook` receives a JSON body with the verdict, the reason, the
metrics and the full snapshot:

```yaml
referee:
  notifications:
    generic_webhook: https://example.com/hooks/whistle
```

```json
{
  "title": "Whistle: guardrail breach",
  "message": "search_ranking: latency +87.8% vs control, above the 10% budget",
  "fields": [
    {"name": "Experiment", "value": "Search ranking model v2"},
    {"name": "Flag", "value": "search_ranking"},
    {"name": "Verdict", "value": "guardrail_breach"},
    {"name": "Exposures", "value": "99,510"}
  ],
  "payload": {"experiment_id": 104, "verdict": "guardrail_breach"}
}
```

## 4. The HTTP API

Every screen in the dashboard is a JSON endpoint, so you can build your own view:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/experiments` | Latest verdict per experiment |
| `GET` | `/api/experiments/{id}` | Snapshot, history, guardrails, decisions |
| `POST` | `/api/sync` | Poll Flagsmith now |
| `POST` | `/api/experiments/{id}/actions/ship` | End the experiment, roll the winner out |
| `POST` | `/api/experiments/{id}/actions/pause` | Pause the experiment |
| `POST` | `/api/experiments/{id}/actions/rollback` | Put control back at 100% |
| `GET` | `/api/audit` | Every decision, with actor and reason |
| `POST` | `/api/guardrails` | Report a guardrail sample from your own job |

```bash
curl -s localhost:8080/api/experiments | jq '.[] | {flag: .feature_name, verdict}'
curl -s -X POST localhost:8080/api/experiments/101/actions/ship \
  -H 'Content-Type: application/json' -d '{"actor": "release-bot"}'
```

## 5. Bring your own metrics

Whistle reads the metrics Flagsmith already tracks for the experiment. For guardrails
that Flagsmith does not know about — p95 latency, refund rate, error budget burn — push
a sample from the job that measures it:

```bash
whistle guardrail 104 --metric search_slow \
  --variant model-v2 --successes 812 --trials 9400
```

The referee compares the treatment against control and pauses the experiment through
the Flagsmith API when the change crosses the configured budget.
