# Quickstart

Two paths: the offline demo (60 seconds, nothing to install but Python), or a real self-hosted Flagsmith with a live experiment (about 10 minutes).

## Path A — offline demo

```bash
git clone https://github.com/<you>/whistle && cd whistle
python3 -m venv .venv
./.venv/bin/pip install -e ".[dev]"
./.venv/bin/whistle demo
```

Open <http://localhost:8000>.

A mock Flagsmith API starts on port 8010 serving five experiments with realistic traffic that keeps moving (one simulated hour per real minute). You should see:

- `checkout_button` — **ready to ship**, 100% chance to be best, +26% lift, guardrails clean
- `pricing_page` — **SRM**, 38/62 split, p ≈ 2e-288, and Whistle refuses to ship it
- `search_ranking` — **guardrail breach**, latency 87% over budget, auto-paused
- `onboarding_email` — **collecting**, 270 of 2,000 exposures, ~1,000h to a decision
- `legacy_banner` — **shipped**, results frozen

Click **Details** on `checkout_button` to see credible intervals, the traffic split test, guardrail status and the audit trail. Click **Ship show-paypal** to watch the rollout path (against the mock, it records the API calls rather than changing a real flag).

> The mock is for evaluation only. It is not a Flagsmith emulator — it implements the handful of endpoints Whistle calls, with the same response envelopes.

## Path B — your own Flagsmith

### 1. Start the stack

```bash
cp .env.example .env
docker compose up -d --build
```

This runs Postgres, Flagsmith (with `EXPERIMENTATION_ENABLED=true`), the task processor, Whistle on :8080 and a demo shop on :3000.

### 2. Create a project, environment and keys

1. Open <http://localhost:8000> and sign up (the first account becomes the admin).
2. Create a project, then an environment (e.g. `Development`).
3. Copy the **environment key** from the environment's settings.
4. Create a **Master API key** under Organisation settings → API keys.

Put both in `.env`:

```
FLAGSMITH_ENVIRONMENT_KEY=your_environment_key
FLAGSMITH_API_KEY=your_master_api_key
```

Then `docker compose up -d whistle shop` to pick them up.

### 3. Connect a warehouse

Experimentation needs somewhere to put events. In Flagsmith: **Environment settings → Warehouse → Flagsmith database → Enable**. For anything beyond a demo, connect your own ClickHouse/Databricks/Postgres warehouse instead.

Verify from the host:

```bash
./.venv/bin/whistle doctor
```

You want green ticks on the API, the key and the warehouse.

### 4. Create the experiment

Either use the UI (Flags → create a multivariate flag `checkout_button` with a variation keyed `show-paypal`; Metrics → create `Checkout Completion` on event `checkout_completed`; Experiments → create and start), or let Whistle do it:

```bash
cat > exp.yaml <<'YAML'
project_id: 1
flag: checkout_button
control_value: control
variants: [show-paypal]
split: { show-paypal: 50 }
rollout: 100
name: PayPal button at checkout
hypothesis: Offering PayPal at checkout will increase checkout completion by at least 10% within 30 days.
metric:
  name: Checkout Completion
  event: checkout_completed
YAML

./.venv/bin/whistle bootstrap --file examples/paypal-button.yaml
```

### 5. Generate real traffic

The shop app is already wired to the flag and sends the conversion event:

```bash
curl "http://localhost:3000/simulate?n=400"
```

Each call enrols 400 fresh identities, records exposures through `get_experiment_flag` and conversions through `track_event`, then flushes. Open <http://localhost:3000> to see the PayPal button appear or not, depending on the variation you were bucketed into.

### 6. Referee it

```bash
./.venv/bin/whistle status
./.venv/bin/whistle watch --interval 30
```

Or open <http://localhost:8080>. When the verdict flips to `ready_to_ship`, either approve it in the dashboard or:

```bash
./.venv/bin/whistle ship <experiment_id>
```

Whistle ends the experiment and patches the flag so the winning variation has 100% allocation. Reload the shop: everyone now gets PayPal.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `collecting` forever | No warehouse connected, or events going to Flagsmith Cloud | Connect a warehouse; set the SDK events URL to `http://localhost:8000/api/` |
| Verdict is `srm` immediately | Flag weights and policy weights disagree | Set `experiments.<flag>.weights` to match the flag's allocation |
| 401 from the API | Using an environment key where a management key is needed | Set `FLAGSMITH_API_KEY` to a Master API key |
| No experiments listed | Wrong environment key | `whistle doctor` prints the key it is using |
| Dashboard shows `stale` | Flagsmith unreachable on the last poll | Check `docker compose logs flagsmith`; Whistle keeps the last good snapshot |
