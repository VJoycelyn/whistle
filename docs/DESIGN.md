# Architecture blueprint

Design-level architecture for Whistle, written before the build so the 78 hours go into
implementation rather than decisions. For the runtime behaviour of the shipped code, see
[ARCHITECTURE.md](ARCHITECTURE.md).

---

## 1. System context

Whistle is a single service that sits beside a self-hosted Flagsmith instance. It never
touches the database, never proxies SDK traffic, and never sees end-user requests. It reads
the Management API, reasons about it, and writes back two kinds of change: pause an
experiment, or ship a winner.

```mermaid
flowchart LR
    subgraph Team["Your team"]
        Dev["Developer<br/>CLI + dashboard"]
        CI["CI pipeline<br/>GitHub Action"]
        Slack["Slack channel"]
    end

    subgraph Host["Your infrastructure"]
        FS["Flagsmith<br/>API + UI + task processor"]
        PG[("Postgres")]
        WH["Whistle<br/>referee service"]
        WDB[("SQLite<br/>snapshots + audit")]
        Shop["Demo storefront<br/>Flagsmith SDK"]
    end

    Dev -->|"verdicts, ship, pause"| WH
    CI -->|"whistle gate"| WH
    WH -->|"read experiments, results, exposures"| FS
    WH -->|"pause, complete, feature-state patch"| FS
    WH -->|"webhook on verdict change"| Slack
    FS --- PG
    WH --- WDB
    Shop -->|"get_experiment_flag, track_event"| FS
    Dev -->|"create flags and experiments"| FS
```

**Boundaries.** Whistle is not in the request path: if it stops, flags keep serving and
experiments keep collecting. Its only authority is over *decisions*, which is why it can be
safely deployed as a sidecar.

## 2. Containers

```mermaid
flowchart TB
    subgraph WH["Whistle container"]
        API["HTTP API + dashboard<br/>FastAPI, static HTML/CSS/JS"]
        SCH["Poller<br/>background thread"]
        REF["Referee<br/>policy + actions"]
        MON["Monitor<br/>parse + verdict engine"]
        STAT["Stats<br/>pure functions"]
        STORE["Store<br/>SQLite"]
        FSC["Flagsmith client<br/>httpx, typed"]
        NOT["Notifier<br/>Slack + generic webhook"]
    end
    CLI["whistle CLI<br/>same code, no server"]

    API --> REF
    API --> STORE
    SCH --> REF
    CLI --> REF
    REF --> MON
    REF --> FSC
    REF --> STORE
    REF --> NOT
    MON --> STAT
    MON --> FSC
```

One rule keeps this testable: **`stats.py` has no imports outside the standard library, and
`monitor.py` never performs I/O.** Everything that touches the network lives in
`flagsmith_api.py`, everything that mutates lives in `referee.py`. That is what makes the
verdict engine unit-testable without a Flagsmith instance.

## 3. The verdict engine

The verdict is a single value with an ordered evaluation. Order matters more than any
individual check: a "winner" computed on a broken split is not a weaker signal, it is an
invalid one.

```mermaid
stateDiagram-v2
    [*] --> Collecting
    Collecting --> Healthy: enough traffic, no winner yet
    Healthy --> ReadyToShip: winner at threshold AND split valid AND guardrails clean
    Healthy --> AtRisk: winner but underpowered or thin margin
    Collecting --> SRM: chi-square p below threshold
    Healthy --> SRM: chi-square p below threshold
    ReadyToShip --> GuardrailBreach: guardrail over budget
    Healthy --> GuardrailBreach: guardrail over budget
    SRM --> Paused: policy auto-pause
    GuardrailBreach --> Paused: auto-pause via API
    ReadyToShip --> Shipped: human approves rollout
    Paused --> Healthy: human resumes
    Shipped --> [*]
    AtRisk --> ReadyToShip: more data
    AtRisk --> Inconclusive: max runtime reached
```

Evaluation order, short-circuiting:

1. **Status** — `completed`/`ended` → `shipped`. Nothing overrides this; results are final.
2. **SRM** — chi-square against the configured split. Outranks any winner.
3. **Guardrail breach** — any guardrail over budget. Outranks any winner.
4. **Paused** — recorded, but a breach is still reported if one exists.
5. **Sample adequacy** — below minimum exposures or conversions → `collecting`.
6. **Winner** — chance-to-be-best above threshold and lift above the minimum detectable
   effect → `ready_to_ship`, otherwise `at_risk` or `inconclusive`.

Every verdict carries **reasons**: short, human sentences with the numbers in them. The
reasons are the product; the pill is just the label.

## 4. Data model

SQLite, single node, append-only where it matters.

```mermaid
erDiagram
    SNAPSHOT {
        int id PK
        int experiment_id
        string feature_name
        string verdict
        json payload
        datetime captured_at
    }
    DECISION {
        int id PK
        int experiment_id
        string action
        string actor
        string reason
        json detail
        datetime created_at
    }
    GUARDRAIL_SAMPLE {
        int id PK
        int experiment_id
        string metric
        string variant
        int successes
        int trials
        datetime created_at
    }
    ALERT {
        int id PK
        int experiment_id
        string kind
        string message
        bool delivered
        datetime created_at
    }
    APPROVAL {
        int id PK
        int experiment_id
        string action
        string status
        json snapshot
        datetime created_at
    }
    SNAPSHOT ||--o{ DECISION : "explains"
    SNAPSHOT ||--o{ ALERT : "raises"
    GUARDRAIL_SAMPLE ||--o{ SNAPSHOT : "feeds"
    SNAPSHOT ||--o{ APPROVAL : "requests"
```

Snapshots are the history that powers the trend chart and the "hours to decision" estimate.
Decisions are the audit trail and are never updated, only appended. A snapshot is a full
JSON document so the schema can survive Flagsmith's beta payload changes without migrations.

## 5. Sequences

### 5.1 Poll and judge

```mermaid
sequenceDiagram
    participant P as Poller
    participant F as Flagsmith API
    participant M as Monitor
    participant S as Stats
    participant D as Store
    participant N as Notifier
    P->>F: list experiments
    loop each experiment
        P->>F: experiment detail
        P->>F: results
        P->>F: exposures
        P->>M: raw payloads + policy + guardrail samples
        M->>S: chi-square, beta-binomial
        S-->>M: p-value, win probability, intervals
        M-->>P: snapshot with verdict + reasons
        P->>D: save snapshot
        alt verdict changed to a blocking state
            P->>N: alert (de-duplicated 60 min)
        end
    end
```

Refresh of results is rate limited by Flagsmith (once per five minutes), so the poller
treats `409`/`429`/`400` from `results/refresh/` as non-fatal and falls back to the cached
results endpoint.

### 5.2 Ship a winner

```mermaid
sequenceDiagram
    participant U as Human
    participant R as Referee
    participant F as Flagsmith API
    participant D as Store
    U->>R: ship experiment 101
    R->>R: re-check verdict is ready_to_ship
    alt not ready and not forced
        R-->>U: refuse with the reason
    else ready, approval required
        R->>D: create approval
        R-->>U: waiting for a human
    end
    R->>F: complete experiment
    R->>F: list mv-options for the feature
    R->>F: PATCH feature state, winner 100%, losers 0%
    R->>D: decision + alert
    R->>F: re-read experiment
    R->>D: fresh snapshot, verdict shipped
    R-->>U: done, with the applied payload
```

The re-read at the end matters: the dashboard must show the new state immediately, not on
the next poll. A judge clicking "ship" and seeing "running" for a minute reads as a bug.

### 5.3 Guardrail breach

```mermaid
sequenceDiagram
    participant J as Metrics job
    participant R as Referee
    participant F as Flagsmith API
    participant S as Slack
    J->>R: POST guardrail sample, metric=search_slow, variant=model-v2
    R->>R: compare treatment vs control against budget
    alt over budget
        R->>F: pause experiment
        R->>S: page a human with the number
        R->>R: verdict guardrail_breach
    end
```

## 6. Contracts

**Verdict document** (the unit the API, CLI, Action and webhook all speak):

```json
{
  "experiment_id": 101,
  "feature_name": "checkout_button",
  "name": "PayPal button at checkout",
  "status": "running",
  "verdict": "ready_to_ship",
  "reasons": ["show-paypal is ahead with a 100.0% chance to be best (+22.1% vs control)"],
  "control": "control",
  "winner": "show-paypal",
  "chance_to_win": {"control": 0.0, "show-paypal": 1.0},
  "variants": [{"variant": "control", "exposures": 24122, "conversions": 1205, "rate": 0.05}],
  "srm": {"mismatched": false, "p_value": 0.62},
  "guardrails": [{"metric": "checkout_error", "change": 0.065, "limit": 0.10, "breached": false}],
  "total_exposures": 48244,
  "hours_to_decision": 0.0
}
```

**CLI exit codes** (the CI contract): `0` safe, `1` a verdict blocked the gate, `2`
configuration or connection error. A pipeline only needs those three.

**Policy file** (`whistle.yaml`): every threshold is data, not code — `srm_p_threshold`,
`ship_chance_to_win`, `min_exposures_per_variant`, `require_manual_approval`,
`auto_pause_on_guardrail_breach`, guardrail budgets per metric, and per-experiment overrides.
A referee with hard-coded rules is not reusable.

## 7. Non-functional decisions

| Concern | Decision | Why |
| --- | --- | --- |
| Failure isolation | A Flagsmith outage never stops the service; the last snapshot is served with a `stale` marker | A monitoring tool that dies with the thing it monitors is useless |
| Rate limits | Refresh at most once per 5 minutes, cached results otherwise | Respect the API, keep the poll cheap |
| Idempotency | Shipping an already-shipped experiment is a no-op with a clear message | Humans double-click |
| Security | Management API key only, read from env, never logged; bind to localhost by default | It holds a key that can change flags |
| Portability | Standard-library statistics, no numpy/scipy | One `pip install`, works on any judge's laptop |
| Observability | `/api/summary` plus structured logs; every action carries actor and reason | Debugging a decision needs the inputs |
| Data retention | `whistle prune --days N` | Snapshots are cheap but unbounded |

## 8. Extension points

The design is meant to be extended by someone else in an afternoon:

- **New check** — add a function in `monitor.py` that returns a reason and a verdict, then
  place it in the ordered list. One test file.
- **New metric source** — POST to `/api/guardrails`; nothing else changes.
- **New notification channel** — implement `send()` in `notify.py`.
- **New action** — add a branch in `referee.act()`; it inherits the audit log and the policy gate.

## 9. How this maps to the four days

| Day | Architecture slice |
| --- | --- |
| 1 | Flagsmith client, snapshot model, store |
| 2 | Stats, verdict engine, guardrails, ship/rollback actions |
| 3 | HTTP API, dashboard, CLI, GitHub Action, Docker |
| 4 | Freeze, video, README, submission |

## 10. What we are deliberately not building

Sequential testing, multi-tenancy, a warehouse connector, an SDK, or a replacement for
Flagsmith's UI. Each is a real product; none fits in 78 hours, and half-building any of them
would weaken the four bullets that Track 03 actually scores.
