# Submission pack

Copy-paste material for the Toggle Wars submission form.

## Basics

- **Project name:** Whistle
- **Tagline:** The experiment referee for self-hosted Flagsmith.
- **Track:** 03 — Build on Open Source Flagsmith (PS5 + GTA 6 bundle)
- **Repo:** https://github.com/VJoycelyn/whistle
- **Demo video:** https://youtu.be/17T6SpjF_2A — recorded cut in `docs/video/whistle-demo.mp4` (2:30), script in [DEMO_SCRIPT.md](DEMO_SCRIPT.md)
- **Live demo:** https://whistle-mwlkf4ok.manus.space/play — the referee as something you can operate: drag the delivered split, press Ship, watch it refuse and log why. Offline equivalent, no keys, no Docker: `whistle demo`
- **License:** MIT

## Short description (50 words)

Whistle is a self-hosted referee for Flagsmith experiments. It polls your instance, catches sample ratio mismatches and guardrail breaches, estimates time to a decision, and rolls the winning variation out to 100% on the same flag — with a human gate, an audit trail, and one-command Docker deployment.

## Long description (200 words)

Most A/B tests don't fail on the statistics, they fail on the data. A bucketing bug sends 62% of traffic to the treatment, a payment-error guardrail goes unread, and a 99% "winner" ships on top of numbers that were never valid.

Whistle sits next to a self-hosted Flagsmith instance and does the disciplined parts of experimentation:

- **Integrity:** a chi-square test of the observed split against the configured one. Below p = 0.001 the verdict is `srm` and the tool refuses to ship, however good the lift looks.
- **Confidence:** beta-binomial win probability and credible intervals computed locally, plus the required sample size for your baseline rate and target lift, and an estimate of hours to a decision.
- **Guardrails:** error, latency and revenue metrics compared against control; a breach pauses the experiment through the Flagsmith API and pages a human.
- **Rollout:** when the verdict is `ready_to_ship`, Whistle ends the experiment and patches the flag so the winner has 100% allocation and the losers 0% — same flag, preserved history, every action audited.

It ships as a Docker Compose stack with Flagsmith, Postgres and a demo storefront that runs a genuine experiment, plus a `whistle demo` mode that runs entirely offline with a mock Flagsmith for evaluation. Python, FastAPI, SQLite, 55 tests, MIT.

## Track 03 requirements, checked against the official page

The track description on the hackathon page lists four things. Each one has a concrete artifact in this repo:

| Requirement | Artifact | Where a judge can see it |
| --- | --- | --- |
| **Self-hosted Flagsmith** | `docker-compose.yml` runs Flagsmith, Postgres, the task processor, Whistle and a demo shop; `EXPERIMENTATION_ENABLED: 'true'` | `docker compose up -d --build`, then <http://localhost:8000> |
| **Integrations and plugins** | GitHub Action (`action.yml`), Slack webhook, generic webhook, JSON API, guardrail ingest endpoint | [INTEGRATIONS.md](INTEGRATIONS.md) |
| **Developer tools** | `whistle` CLI (`gate`, `sync`, `ship`, `pause`, `guardrail`, `bootstrap`, `doctor`), YAML policy file, mock Flagsmith for integration tests | `whistle --help` |
| **Easy for others to reuse** | MIT license, one-command offline demo, no proprietary pieces, 55 tests, CI on 3.10 and 3.12, docs written for a stranger | `pip install -e . && whistle demo` |

## Scorecard mapping

| Criterion | How Whistle answers it |
| --- | --- |
| **Use of Flagsmith** | Flagsmith is the system of record, not a decoration. Whistle reads experiments, results and exposures from the Management API, and writes back through documented endpoints: pause, complete, and a feature-state patch that performs the rollout. Remove Flagsmith and there is no product. |
| **Impact** | Every team running experiments self-hosted has this problem: they cannot tell a real winner from a broken split, and the rollout is a manual, undocumented step. Whistle makes the integrity check automatic and the rollout auditable. It is a tool a platform team would put in their stack on day one. |
| **Creativity** | The category is crowded with dashboards that display the numbers you already have. Whistle's contribution is a *referee*: an explicit, opinionated verdict that can say "do not trust this", with the authority to pause traffic and the discipline to stop and ask a human before shipping. |
| **Demo video** | Built around three verdicts on one screen — a broken split, a guardrail breach, and a genuine winner being shipped — so the problem, the product and the Flagsmith integration are all visible without narration. The cut in `docs/video/whistle-demo.mp4` is 2:30, 1080p, captioned for muted playback, and ends on the rollout landing on the flag. |
| **Track 03 specifics** | Self-hosted Flagsmith is the default target (`docker compose up` brings the whole stack including Flagsmith and Postgres). It is a developer tool with a CLI, an HTTP API and webhooks. It is reusable: MIT, no proprietary components, documented policy file, one-command demo, and a mock API for testing integrations without an instance. |

## What to say if a judge asks "is this just a dashboard?"

No — the dashboard is the least interesting part. The product is the decision function: an ordered set of checks that can veto a rollout, an action layer that pauses traffic or ships a winner through the Flagsmith API, and an audit trail that makes both defensible. The dashboard exists because a verdict nobody can see is not a verdict.

## What to say if a judge asks "why not just use Flagsmith's own experiment page?"

Say this plainly, because they will know their own product: **Flagsmith's results page already warns about a sample-ratio mismatch, and that warning is good.** Whistle is not a replacement for it, and the pitch should never claim Flagsmith is blind to a broken split.

What Flagsmith's page does not do is enforce anything. It warns on the page you have open, for the experiment you are looking at, and then it is your judgement whether to ship. Whistle is the layer around that:

- it polls every running experiment in every environment, so the experiment nobody opened this week is still checked;
- it reports the chi-square p-value, the observed against the configured split, credible intervals and hours-to-decision, so the verdict can be argued with;
- it refuses to ship, pauses through the API on a guardrail breach, and fails a deploy through `whistle gate`;
- it records every action and refusal with an actor and a reason.

A banner asks. Whistle blocks. That is the difference, and it is a difference the Flagsmith team can verify in ten minutes.

## Repo checklist before submitting

- [ ] `README.md` screenshots load (relative paths under `docs/screenshots/`)
- [ ] `pytest` green
- [ ] `whistle demo` works from a clean clone
- [ ] `.env.example` has no real keys
- [ ] Demo video is public and under 3 minutes
- [ ] Repo is public and the license is visible
- [ ] Starred <https://github.com/Flagsmith/flagsmith> (also the AirPods draw)
- [ ] Registered on the hackathon page
- [ ] README opens with the problem, the one-command demo and the architecture diagram
- [ ] `action.yml` is committed so the GitHub Action can be referenced from another repo
- [ ] Every Flagsmith call uses a documented endpoint (no private or HTML scraping)
- [ ] Commit history is inside the event window, or the pre-work is disclosed to the organisers
