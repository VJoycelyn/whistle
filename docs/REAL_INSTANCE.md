# The real-instance run (27 Nov 2026)

Everything Whistle claims is checked against a **live, self-hosted Flagsmith**,
not only the mock. This file records that run, because it is the evidence behind
the first two scenes of the demo video and behind the "self-hosted" criterion of
Track 03.

## What was actually running

| Process | Image | Role |
| --- | --- | --- |
| `fspg` | `postgres:15.5-alpine` | Flagsmith database, and the experimentation warehouse (schema `flagsmith_exp`) |
| `fsapi` | `docker.flagsmith.com/flagsmith/flagsmith:latest` | Flagsmith API with `EXPERIMENTATION_ENABLED=true` |
| `fsui` | `docker.flagsmith.com/flagsmith/flagsmith-frontend:latest` | Flagsmith dashboard |
| demo shop | `demo/shop/app.py` (this repo) | Real Flagsmith Python SDK, events enabled |

The sandbox this was recorded in had no Docker daemon, so the same images were
run with `podman` on a host network. Nothing about the Flagsmith side changes:
same images, same API, same warehouse.

## The sequence

1. **Migrations and admin** — `migrate`, then a superuser, then the initial
   organisation and project through the API.
2. **Environment and keys** — one environment (`Development`), one master API
   key for Whistle's management calls.
3. **Warehouse** — the documented PostgreSQL setup SQL creates
   `flagsmith_exp.events` and a `flagsmith_exp` role; the connection is created
   with `{"source": "flagsmith_database"}`, which is the self-hosted "Flagsmith
   database" option and the only mode that needs no Kafka or ingestion service.
4. **Flag, metric, experiment** — `whistle bootstrap --file
   examples/paypal-button.yaml` created `paypal_button` (control vs
   `show-paypal`), the `checkout_completed` metric, and started the experiment.
5. **Traffic** — the demo shop walked 2,000 synthetic shoppers through the real
   SDK. Exposures came from `get_experiment_flag`, conversions from
   `track_event`, all posted to `http://localhost:8000/api/v1/events`.
6. **Results** — `POST .../results/refresh/` and `POST .../exposures/refresh/`,
   then `whistle sync`.
7. **Verdict** — `whistle status`:

```
    ID  FLAG                     VERDICT            EXPOSURES WINNER            CHANCE
--------------------------------------------------------------------------------------
     1  paypal_button            ready_to_ship          2,188 show-paypal         100%
        · show-paypal is ahead with a 100.0% chance to be best (+113.9% vs control)
        · guardrails clean and minimum sample reached
```

Flagsmith's own payload agreed: control 1,103 exposures / 96 conversions,
`show-paypal` 1,085 / 202, lift 1.139, chance to win 0.99999.

## What running for real caught

Three things the mock had been getting wrong. All are fixed, with tests.

1. **Variation value type.** The API rejects `{"type": "string"}` on
   `mv-options` and feature states; the documented constant is `unicode`
   (`features/value_types.py`). The experiment-rollout payload still wants
   `"string"`, so the two payloads deliberately differ.
2. **Results shape.** Real results are
   `{"results": {"payload": {"metrics": [{"variants": {"control": {"n", "sum"}},
   "inference": {...}}]}}}` — Whistle now reads `metrics[0].variants` and
   `metrics[0].inference`, and keeps its own Bayesian numbers as a cross-check.
3. **Exposures shape.** Real exposures are
   `{"exposures": {"payload": {"timeseries": {"points": [{"bucket",
   "new_identities": {...}}]}}}}`. Without this Whistle reported "collecting"
   forever on a healthy experiment — exactly the kind of silent failure it
   exists to prevent.

That is the argument for the project in miniature: a referee is only worth
having if it is pointed at the real thing.

## Reproducing it

```bash
cp .env.example .env          # environment key + API key
docker compose up -d --build  # Flagsmith, Postgres, Whistle, demo shop
whistle doctor                # six green checks or it tells you which one is red
```

The recording scripts are `scripts/record_real_instance.py` (the opening two
scenes) and `scripts/build_video_v2.py` (the whole cut).
