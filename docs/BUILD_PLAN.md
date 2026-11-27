# Build plan — 26 to 29 November 2026

The four days of Toggle Wars, hour by hour, for **Track 03 — Build on Open Source Flagsmith**
(PS5 + GTA 6). Times are given in **IST** (the hackathon clock) with **local time (AST, UTC-4)**
in brackets.

## The rules that shape this plan

From <https://www.wemakedevs.org/hackathons/flagsmith/rules>:

| Rule | What it means for us |
| --- | --- |
| 03 — 8:00 AM IST 26 Nov → 8:00 PM IST 29 Nov | 78 hours total. Late submissions are not accepted. |
| **04 — "You can get a head start: try Flagsmith and start building your idea with it before the hackathon begins. That's allowed. Submit by the deadline like everyone else."** (rule text as published 27 Nov 2026) | The code in this repository is **eligible**. Keep building on it; the deadline is the only constraint. |
| 05 — Flagsmith must be core; you may enter more than one track | Track 03 is the PS5 path and the primary entry. A second track is optional and judged separately. Flagsmith is the system of record, not a wrapper. |
| 06 — frameworks and OSS libraries allowed; in-window work is judged | Using FastAPI, uvicorn, httpx is fine. The code written during the window is what counts. |
| 07 — AI assistants allowed, you must understand and explain the code | Be able to explain every check, every API call and the statistics without notes. |
| 08 — public repo + README with setup and Flagsmith usage + short demo video | Three artifacts, all required. |

**How to treat this repo.** It is the working codebase, not just a spec. Rule 04 as published
on 27 Nov allows building with Flagsmith before the hackathon, so the verdict engine, the API
client, the statistics and the UI already here are part of the entry. Spend the remaining hours
on the gaps a judge can see — a real self-hosted instance in the video, a public repository, a
README that explains how Flagsmith is used — rather than on re-typing what exists.

## Before 8:00 AM IST on 26 Nov (allowed pre-work)

- [ ] Register on the hackathon page (WeMakeDevs account).
- [ ] Star <https://github.com/Flagsmith/flagsmith> (also the AirPods draw).
- [ ] Create an empty public GitHub repo, MIT license, no code yet.
- [ ] Have Docker Desktop installed and working, `docker compose version` green.
- [ ] Re-read this plan and the Track 03 rubric until you can say it out loud.
- [ ] Sleep. Day 1 is 14 hours long.

---

## Day 1 — Thu 26 Nov (start 08:00 IST / 22:30 Wed local)

**Goal: a real self-hosted Flagsmith running, and one real experiment visible in it.**
By the end of Day 1 you must have proof, on screen, that you are building on the real thing.

| IST | Local | Work |
| --- | --- | --- |
| 08:00 | 22:30 (Wed) | Create the repo, push the README skeleton: problem, what it will do, how to run. First commit. |
| 08:30 | 23:00 | `docker compose up` the official Flagsmith stack (Postgres + migrate + flagsmith + task processor, `EXPERIMENTATION_ENABLED: 'true'`). Create the project, environment and a server-side API key. |
| 10:00 | 00:30 | Write the Management API client from scratch against the live instance: list experiments, get experiment, get results, get exposures. Print real JSON. Commit. |
| 12:00 | 02:30 | Create one multivariate flag, one metric and one experiment through the API (script `bootstrap`). Commit. |
| 14:00 | 04:00 | Send real exposures and conversions with the Flagsmith Python SDK from a tiny demo page. Confirm they appear in Flagsmith's own experiment page. Commit. |
| 17:00 | 07:00 | Build the snapshot model: for each experiment, store verdict inputs (exposures, conversions, rates, configured split, status). SQLite. Commit. |
| 20:00 | 10:00 | Stop coding. Screenshot the real Flagsmith experiment page next to your raw snapshot. That screenshot is demo-video material. |
| 22:00 | 12:00 | Sleep 6 hours. Do not skip this — Day 2 is the statistical day and it needs a clear head. |

**Definition of done:** `python -m whistle.sync` prints real numbers from your own Flagsmith.

## Day 2 — Fri 27 Nov

**Goal: the referee exists — the thing that makes this a tool, not a dashboard.**

| IST | Local | Work |
| --- | --- | --- |
| 08:00 | 22:30 (Thu) | Chi-square test of the observed split against the configured one. Write it from the formula, test it against known values. Commit. |
| 10:00 | 00:30 | Beta-binomial win probability with a Jeffreys prior. Test that a 50/50 split converges to 50% and that a big lift converges to 100%. Commit. |
| 12:00 | 02:30 | Verdict engine with an ordered short-circuit: `srm` and `guardrail_breach` outrank a "winner". Unit tests for each verdict. Commit. |
| 14:00 | 04:00 | Guardrails: report a sample, compare treatment vs control, breach when the change exceeds the budget. Auto-pause through the API. Commit. |
| 17:00 | 07:00 | The action layer: `ship` (complete the experiment, then PATCH the feature state so the winner is 100% and losers 0%) and `rollback`. Test the exact payload against your instance. Commit. |
| 20:00 | 10:00 | Audit log: every action with actor, reason, timestamp. Commit. |
| 22:00 | 12:00 | Sleep. |

**Definition of done:** you can ship a winner from the command line and see the flag change in Flagsmith.

## Day 3 — Sat 28 Nov

**Goal: the parts a judge can see — dashboard, CLI, and the integration that makes it reusable.**

| IST | Local | Work |
| --- | --- | --- |
| 08:00 | 22:30 (Fri) | Minimal dashboard: one card per experiment, verdict pill, the numbers, one button per allowed action. Hand-written HTML/CSS/JS, no build step. Commit. |
| 11:00 | 01:00 | Detail view: variants table, the reason list, the trend of conversion rate over polls. Commit. |
| 13:00 | 03:00 | CLI: `status`, `sync`, `gate`, `ship`, `pause`, `doctor`. The `gate` command exits non-zero — that is the CI story. Commit. |
| 15:00 | 05:00 | GitHub Action (`action.yml`) that runs `gate`. Test it in a scratch repo against your instance. Commit. |
| 17:00 | 07:00 | Docker: a `Dockerfile` for the service and a compose stack that brings up Flagsmith + Postgres + your tool in one command. **Test from a clean clone.** Commit. |
| 19:00 | 09:00 | Write the README properly: problem, one-command demo, how Flagsmith is used, architecture diagram, limitations. This is judged. Commit. |
| 21:00 | 11:00 | Record a rough screen capture of the whole loop. Watch it once. Fix the two worst UI problems. Sleep. |

**Definition of done:** a stranger can `docker compose up` and understand what they are looking at.

## Day 4 — Sun 29 Nov (submissions close 20:00 IST / 10:30 local)

**Goal: the demo video and the submission. Nothing else.**

| IST | Local | Work |
| --- | --- | --- |
| 08:00 | 22:30 (Sat) | Final bug pass. Freeze features. Only fix what breaks the demo. |
| 09:30 | 23:30 | Record the demo video: problem (20s) → what it is (20s) → the broken split (25s) → the guardrail breach (25s) → shipping the winner (30s) → self-host + MIT (15s). Under 3 minutes. |
| 11:30 | 01:30 | Edit, caption the key numbers, upload to YouTube as **public**, title and description naming Flagsmith and Track 03. |
| 13:00 | 03:00 | README final pass: video link at the top, screenshots, setup steps verified from a clean clone. |
| 14:30 | 04:30 | Push everything. Check the repo is public, license visible, no secrets in history (`git log -p | grep -i key`). |
| 16:00 | 06:00 | Submit: repo URL, README URL, video URL, track = 03. Screenshot the confirmation. |
| 17:00 | 07:00 | Buffer. Do not leave the submission until the last hour — rule 03 says late submissions are not accepted. |

## Commit discipline

Small commits, present tense, one idea each: `add chi-square split check`,
`pause experiment on guardrail breach`. Judges and organisers can see timestamps; a clean,
a clean history is what lets a judge see what was built and when.

## What "good" looks like to a Track 03 judge

1. **Self-hosted, for real** — the compose stack runs Flagsmith itself, and the video shows it.
2. **An integration, not a fork** — only documented endpoints; it survives an upgrade.
3. **A developer tool** — CLI, CI gate, webhooks; something a team puts in a pipeline.
4. **Reusable** — MIT, one command, a README that assumes no context.

## Risks and the answer to each

| Risk | Answer |
| --- | --- |
| Flagsmith beta payloads differ from the docs | Parse defensively; degrade to `collecting` rather than guessing. Print raw JSON when unsure. |
| Docker will not start on the laptop | Flagsmith Cloud is allowed as a fallback, but say so honestly in the video; self-hosting is the track's first bullet. |
| Statistics take too long | Ship the chi-square check and the win probability; drop the sample-size estimate if time runs out. |
| No time for the video | Cut to 60 seconds: broken split → guardrail → ship → "one command, MIT". A short clear video beats a long unfinished one. |
| Running out of time on Day 4 | Freeze at 08:00. A working smaller tool with a good video wins over a broken bigger one. |
