"""A tiny storefront that runs a real Flagsmith experiment.

Two jobs:
1. Show the flag doing visible work — the PayPal button only appears for
   identities the experiment buckets into ``show-paypal``.
2. Generate honest traffic — ``/simulate?n=400`` walks synthetic shoppers
   through the same code path, records exposures with ``get_experiment_flag``
   and conversions with ``track_event``, then flushes before exiting.

That is the whole loop the docs describe, so Whistle has something real to
referee.
"""

from __future__ import annotations

import os
import random
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from flagsmith import Flagsmith
from flagsmith.analytics import EventProcessorConfig

FLAG_NAME = os.environ.get("SHOP_FLAG", "checkout_button")
CONVERSION_EVENT = os.environ.get("SHOP_EVENT", "checkout_completed")
PRICE = 49.0

# Base conversion rates used by the simulator only. Real shoppers decide for
# themselves; this is what makes the demo produce a measurable lift.
SIM_RATES = {
    "control": float(os.environ.get("SHOP_CONTROL_RATE", "0.049")),
    "show-paypal": float(os.environ.get("SHOP_VARIANT_RATE", "0.061")),
}

_client: Flagsmith | None = None


def client() -> Flagsmith:
    """One SDK instance, events enabled, pointed at the self-hosted instance."""
    global _client
    if _client is None:
        _client = Flagsmith(
            environment_key=os.environ["FLAGSMITH_ENVIRONMENT_KEY"],
            api_url=os.environ.get("FLAGSMITH_API_URL", "http://localhost:8000/api/v1/"),
            enable_events=True,
            event_processor_config=EventProcessorConfig(
                events_api_url=os.environ.get("FLAGSMITH_EVENTS_URL", "http://localhost:8000/api/"),
                max_buffer_items=100,
                flush_interval_seconds=5.0,
            ),
        )
    return _client


def resolve(identity: str) -> dict[str, Any]:
    """Evaluate the experiment flag for an identity (this records the exposure)."""
    flag = client().get_experiment_flag(FLAG_NAME, identity)
    variant = getattr(flag, "variant", None) or (flag.value if flag else "control")
    return {
        "identity": identity,
        "variant": variant,
        "enabled": bool(flag.enabled) if flag else False,
        "value": flag.value if flag else "control",
        "in_experiment": bool(getattr(flag, "experiment", None) and flag.experiment.in_experiment),
    }


app = FastAPI(title="Toggle Wars demo shop")


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fern & Co — checkout</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin:0; font-family: ui-sans-serif, system-ui, sans-serif; background:#0b1220; color:#e8eef8;
         display:grid; place-items:center; min-height:100vh; }}
  .card {{ width:min(440px, 92vw); background:#101a2b; border:1px solid #1e2d43; border-radius:18px; padding:26px; }}
  h1 {{ font-size:19px; margin:0 0 4px; }}
  p.sub {{ color:#8ba0bd; font-size:13px; margin:0 0 22px; }}
  .row {{ display:flex; justify-content:space-between; font-size:14px; padding:9px 0; border-bottom:1px solid #182438; }}
  .total {{ font-weight:600; border-bottom:none; padding-top:14px; font-size:16px; }}
  button {{ width:100%; margin-top:10px; padding:12px; border-radius:10px; border:1px solid #2b3d56;
            background:#14202f; color:#e8eef8; font-size:14px; font-weight:600; cursor:pointer; }}
  button.paypal {{ background:#ffc439; color:#111; border-color:#ffc439; }}
  .tag {{ font-family:ui-monospace,monospace; font-size:11px; color:#8ba0bd; margin-top:18px; }}
  a {{ color:#f5a524; }}
</style></head>
<body><div class="card">
  <h1>Fern &amp; Co</h1>
  <p class="sub">Order #4821 · one item in your bag</p>
  <div class="row"><span>Linen throw</span><span>$49.00</span></div>
  <div class="row"><span>Shipping</span><span>Free</span></div>
  <div class="row total"><span>Total</span><span>$49.00</span></div>
  <button class="paypal" onclick="pay()">Pay with PayPal</button>
  <button onclick="pay()">Pay with card</button>
  <p class="tag">variation: <strong>{variant}</strong> · identity: {identity}</p>
  <p class="tag"><a href="/simulate?n=400">simulate 400 shoppers</a> · <a href="/stats">stats</a></p>
</div>
<script>
  async function pay() {{
    const r = await fetch('/checkout?identity={identity}&variant={variant}');
    const j = await r.json();
    alert(j.completed ? 'Order confirmed — conversion sent to Flagsmith.' : 'Payment abandoned (simulated).');
  }}
</script>
</body></html>"""


@app.get("/", response_class=HTMLResponse)
def index(identity: str | None = None) -> HTMLResponse:
    who = identity or f"anon_{uuid.uuid4().hex[:10]}"
    resolved = resolve(who)
    return HTMLResponse(PAGE.format(variant=resolved["variant"], identity=who))


@app.get("/checkout")
def checkout(identity: str, variant: str = "control") -> JSONResponse:
    """Record a conversion for this identity, the same event the metric counts."""
    completed = random.random() < SIM_RATES.get(variant, 0.05)
    if completed:
        client().track_event(CONVERSION_EVENT, identifier=identity, value=PRICE)
        client().flush_events()
    return JSONResponse({"completed": completed, "identity": identity, "variant": variant})


@app.get("/simulate")
def simulate(n: int = 400, seed: int | None = None) -> JSONResponse:
    """Walk ``n`` synthetic shoppers through the experiment, then flush events."""
    rng = random.Random(seed)
    counts: dict[str, int] = {}
    conversions: dict[str, int] = {}
    for _ in range(n):
        identity = f"sim_{uuid.uuid4().hex[:12]}"
        resolved = resolve(identity)
        variant = resolved["variant"]
        counts[variant] = counts.get(variant, 0) + 1
        if rng.random() < SIM_RATES.get(variant, 0.05):
            client().track_event(CONVERSION_EVENT, identifier=identity, value=PRICE)
            conversions[variant] = conversions.get(variant, 0) + 1
    client().flush_events()  # never leave buffered events behind
    return JSONResponse({"simulated": n, "exposures": counts, "conversions": conversions})


@app.get("/stats")
def stats() -> JSONResponse:
    return JSONResponse({"flag": FLAG_NAME, "event": CONVERSION_EVENT, "sim_rates": SIM_RATES})


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}
