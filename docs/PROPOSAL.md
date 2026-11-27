# Project proposal — Whistle

**Track 03 — Build on Open Source Flagsmith** · Toggle Wars, 26–29 November 2026

> **Whistle is the experiment referee for self-hosted Flagsmith.**
> Flagsmith tells you which variation is ahead. Whistle tells you whether you are
> allowed to believe it — and then ships the winner for you.

Rule 04 as published on 27 November 2026 allows building with Flagsmith before the
hackathon, so this design and the code that follows it are both part of the entry. See
[COMPLIANCE.md](COMPLIANCE.md) for the rule-by-rule status and [BUILD_PLAN.md](BUILD_PLAN.md)
for what remains.

---

## 1. The problem

Experimentation fails in a specific, repeatable way: **the maths is right and the data is
wrong.** Four failure modes account for most of it, and all four are invisible on a
results page that only reports lift and win probability.

| Failure | What it looks like | Why dashboards miss it |
| --- | --- | --- |
| **Broken bucketing** | 62% of traffic lands on treatment instead of 50%. Every interval afterwards is fiction. | The page happily prints "99% chance to be best". |
| **Ignored guardrail** | Checkout completion up 12%, payment errors up 40%. | Guardrail metrics are a separate product, or a spreadsheet nobody opens. |
| **Peeking** | The test is called on Tuesday because it looked good on Tuesday. | Nothing records that the decision was made early. |
| **Never shipped** | 99% confidence, then three weeks of nothing, then a permanently running flag. | Nobody owns the decision. |

The cost is not the wasted traffic. It is that the team stops trusting experiments, and
ships on opinion instead.

## 2. The insight

Flagsmith Experimentation already computes the statistics well: Bayesian win probability,
lift, credible intervals, per-variant results, exposure tracking. What it deliberately does
not do is **make a judgement**: it does not check whether the split is valid, it does not
watch metrics that are not the primary metric, and it does not act.

So the missing primitive is not another chart. It is a **verdict with authority**:

```
collecting · healthy · at risk · SRM · guardrail breach · ready to ship · paused · shipped
```

A verdict is a decision function, not a display. It has to be able to say *"do not trust
this, whatever the lift says"*, and it has to be able to *do something about it* — pause
traffic, or end the experiment and roll the winner out — while leaving an audit trail a
human can defend in a postmortem.

That is the product: **a referee, not a scoreboard.**

## 3. What we are building

Three capabilities, one service, no fork of Flagsmith.

**a. An integrity gate.** A chi-square test of the observed split against the split you
configured. Below the threshold the verdict is `srm`, and the tool refuses to ship — the
ship button is absent, not merely disabled. This is the check that catches the failure
nobody else catches.

**b. Guardrails with teeth.** Error, latency and revenue metrics compared against control
with an explicit budget. On breach, Whistle pauses the experiment through the Flagsmith API
*before* more traffic lands, and pages a human.

**c. An audited rollout.** When the verdict is `ready_to_ship`, one action ends the
experiment and patches the feature state so the winning variation is at 100% and the losers
at 0% — same flag, preserved history, human approval by default, every step recorded.

**d. The integration surface that makes it a developer tool.** A CLI (`status`, `sync`,
`gate`, `ship`, `pause`, `doctor`), a GitHub Action that fails a deploy when an experiment
cannot be trusted, Slack and generic webhooks, and a JSON API behind the dashboard.

## 4. Why Flagsmith is core, not decoration

Remove Flagsmith and there is no product. Whistle reads the system of record and writes
back through documented endpoints only — no private routes, no database access, no fork.

| Direction | Endpoint family | Purpose |
| --- | --- | --- |
| Read | `GET /environments/{env}/experiments/` | which experiments exist, their status |
| Read | `GET .../experiments/{id}/` | configured split, metrics, feature, rollout |
| Read | `GET .../experiments/{id}/results/` | per-variant exposures, conversions, win probability |
| Read | `GET .../experiments/{id}/exposures/` | time series for the trend |
| Write | `POST .../experiments/{id}/pause/` | stop a leaking experiment |
| Write | `POST .../experiments/{id}/complete/` | end the experiment on a decision |
| Write | `PATCH /projects/{p}/features/{f}/featurestates/{id}/` | the rollout: winner 100%, losers 0% |

That asymmetry is the point: Flagsmith owns experiments and flags; Whistle owns *decisions
about* experiments and flags.

## 5. Track 03 fit

| Track requirement | How Whistle answers it |
| --- | --- |
| Self-hosted Flagsmith | `docker compose up` brings Flagsmith, Postgres, the task processor, Whistle and a demo storefront. Nothing depends on Cloud. |
| Integrations and plugins | GitHub Action, Slack webhook, generic webhook, JSON API, guardrail ingest endpoint. |
| Developer tools | CLI, YAML policy file, CI gate with meaningful exit codes, mock Flagsmith for testing integrations offline. |
| Easy for others to reuse | MIT, one command to evaluate, README written for a stranger, tests and CI. |

## 6. How we expect to be judged

| Criterion | Our answer |
| --- | --- |
| Use of Flagsmith | The flags and experiments do real work: the verdict is computed from Flagsmith's own results, and the rollout is a real feature-state patch. |
| Impact | Every team running experiments self-hosted has this gap. This is a tool a platform team installs on day one and puts in a pipeline. |
| Creativity | The category is full of dashboards that display numbers. A referee that can veto a rollout, pause traffic and defend the decision is a different object. |
| Demo video | Three verdicts on one screen — a broken split, a guardrail breach, a genuine winner shipped — so problem, product and Flagsmith integration are visible even on mute. |

## 7. Scope for 78 hours

**Must ship (the demo breaks without it)**
- Management API client and a snapshot of every running experiment
- Chi-square SRM check and beta-binomial win probability
- Ordered verdict engine with reasons
- One action that matters: ship the winner (complete + feature-state patch), audited
- Dashboard showing verdicts and the reason list
- Docker Compose self-hosting and a README that a stranger can follow

**Should ship (this is what wins Track 03)**
- Guardrail reporting with auto-pause
- `whistle gate` + GitHub Action
- Trend of conversion rate over polls, so the numbers look alive
- Slack or generic webhook on verdict change

**Won't ship (deliberately)**
- Sequential / always-valid inference. Statistically the right answer to peeking, but it is a
  research project, not a weekend. Document it as the next step instead of half-doing it.
- Multi-tenant auth, SSO, RBAC. Single-tenant, behind your VPN.
- A warehouse connector. Flagsmith's own warehouse setting is the source; we read results.
- Mobile app, theming, i18n.

## 8. Success criteria

1. A judge can go from `git clone` to a working verdict in under two minutes without keys.
2. The demo shows a real experiment in a real self-hosted Flagsmith, and the rollout visibly
   changes the flag.
3. A second engineer can add a check without reading the whole codebase (one function, one test).
4. Every claim in the README is reproducible from the repo.

## 9. Demo narrative (90 seconds)

| Beat | On screen | Line |
| --- | --- | --- |
| 1 | A "99% winner" card flagged **SRM** | "This says 100% chance to be best. It's wrong — the split is 38/62." |
| 2 | Whole dashboard | "Whistle is a referee for Flagsmith experiments: split, guardrails, rollout." |
| 3 | Traffic-split block | "Chi-square against the split you configured. p is effectively zero. It refuses to ship." |
| 4 | Guardrail breach card | "Winning on the primary metric, 87% slower on latency. Paused through the API." |
| 5 | Ship the winner → flag changes | "Clean split, clean guardrails: winner to 100%, loser to zero, human pressed the button." |
| 6 | Compose stack + CLI | "One command to self-host it next to your own Flagsmith. MIT." |

## 10. Risks, and the decision we have already made

| Risk | Decision |
| --- | --- |
| Flagsmith Experimentation is beta; payloads may drift | Parse defensively, degrade to `collecting` rather than guessing, and keep a raw-JSON debug path. |
| Statistics could eat the whole weekend | Chi-square and beta-binomial only, written from the formulas, unit-tested against known values. |
| Docker unavailable on the demo machine | Cloud is an allowed fallback, but self-hosting is the track's first bullet — the video shows the stack, not just the app. |
| Scope creep into a "platform" | The Won't list above is binding. Depth on four track bullets beats breadth. |
| Judges ask "why not just use Flagsmith's page?" | Answer prepared: it tells you the numbers; it does not validate the split, watch guardrails, estimate time to decision, or act. |

## 11. Open questions to settle on Day 1, against the real instance

1. Exact shape of `results/` and `exposures/` on the current self-hosted release.
2. Whether `results/refresh/` is rate limited in a way that changes the poll cadence.
3. The feature-state payload required to zero out losing variations after `complete/`.
4. Whether `complete/` locks the experiment before the feature-state patch is accepted.

Each has a fallback: read-only verdicts still work if the write path fails, and the
dashboard shows the last good snapshot with a `stale` marker.
