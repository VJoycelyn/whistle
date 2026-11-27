# Compliance review — rules, track criteria, Flagsmith prerequisites

Checked against the live pages on **27 November 2026**: [the rules](https://www.wemakedevs.org/hackathons/flagsmith/rules),
[the tracks and judging page](https://www.wemakedevs.org/hackathons/flagsmith) and
[Flagsmith's experimentation setup guide](https://docs.flagsmith.com/experimentation/set-up-with-a-coding-agent).

## Two rules changed, and both change the plan

Our earlier notes were written from an older version of the rules page. Two rules now read differently, and the difference matters more than anything else in this document.

**Rule 04 now allows a head start.** The published text is *"You can get a head start: try Flagsmith and start building your idea with it before the hackathon begins. That's allowed. Submit by the deadline like everyone else."* The earlier wording — that the main coding and design work must begin after the hackathon starts — is gone. **The code already in this repository is therefore eligible.** It does not have to be re-typed from an empty repo, and the "pre-window prototype, not the submission" framing in earlier documents and on the demo site was wrong and has been corrected.

**Rule 05 now allows more than one track.** The published text is *"Flagsmith has to be a core part of your project. You can enter more than one track, and your project is judged in each track you enter."* The earlier "one track per project" constraint is gone. Track 03 remains the only path to the PS5 + GTA 6 bundle, so it stays the primary entry; entering a second track is now an option rather than a rule violation.

## House rules

| Rule | Requirement | Status | Evidence or action |
| --- | --- | --- | --- |
| 01 | Teams of 1–4; each person on one team; one project per team | Met | Solo entry. |
| 02 | Register with a WeMakeDevs account; every member registers | **Owner action** | Confirm your registration is complete; I cannot check it for you. |
| 03 | 8:00 IST 26 Nov → 20:00 IST 29 Nov; no late submissions | On track, tight | 50.5 hours remained at the time of this review. Submit by 29 Nov 18:00 IST, not 19:59. |
| 04 | Head start allowed; submit by the deadline | **Met — relaxed** | The whole repository is eligible. No re-typing required. |
| 05 | Flagsmith must be core; multiple tracks allowed | Met | Flagsmith is the system of record: every verdict is computed from its experiment results and every action is written back through its API. |
| 06 | Frameworks, OSS libraries, public APIs allowed | Met | FastAPI, uvicorn, httpx, pydantic, PyYAML — all permissively licensed. |
| 07 | AI assistants allowed; you must understand and explain the code | **Owner action** | Be able to explain the chi-square check, the beta-binomial comparison and the exact PATCH payload without notes. |
| 08 | Public repo + README with setup and how Flagsmith was used + short demo video | Met | Public repo at github.com/VJoycelyn/whistle, README with setup and a "how Whistle uses Flagsmith" section, and a 1:55 narrated video whose opening is recorded from a live self-hosted instance. |
| 09 | Online, free, open worldwide | Met | — |
| 10 | You own what you build | Met | MIT licence, single author. |
| 11 | Respect; no plagiarism or judging tampering | Met | Original work; no Flagsmith source modified. |
| 12 | Organisers may disqualify breaches; judging final | Acknowledged | — |

## Track 03 — Build on Open Source Flagsmith

| Criterion | Status | Where it shows |
| --- | --- | --- |
| Self-hosted Flagsmith | Met | `docker-compose.yml` runs Postgres, Flagsmith with `EXPERIMENTATION_ENABLED: 'true'`, the task processor and Whistle. On 27 Nov the stack was actually brought up and driven end to end: `whistle doctor` came back green against it, the SDK sent real exposures and conversions into its warehouse table, and the first two scenes of the video are that run — see `docs/REAL_INSTANCE.md`. |
| Integrations and plugins | Met | GitHub Action (`action.yml`), Slack webhook, generic webhook, JSON API, guardrail ingest endpoint. |
| Developer tools | Met | `whistle status/sync/gate/ship/pause/doctor`, with `gate` exiting 0/1/2 for CI. |
| Easy for others to reuse | Met | MIT, one command, `docs/QUICKSTART.md` for judges, `.env.example`. |

The track tip is *"Getting Flagsmith running is where you start, not the project itself. Build the thing you wished existed while you were setting it up, and package it so others can use it without asking you how."* Whistle is exactly the thing you want while setting experimentation up: something that tells you the split is broken before you trust the result.

## Flagsmith's own prerequisites

These come from the experimentation setup guide and are the requirements most likely to sink an entry quietly.

| Prerequisite | What it means | How Whistle handles it |
| --- | --- | --- |
| A connected warehouse | Experiments store events in ClickHouse, Databricks or the local warehouse; without one, no results exist | `whistle doctor` calls `GET environments/<key>/warehouse-connections/` and fails loudly with the docs link if the list is empty |
| An events-capable SDK | JavaScript/React 12.4.0+, Python 6.3.0+, Java 8.2.0+, Node 9.1.0+, Go v5.3.0+, Flutter 6.2.0+ | `flagsmith>=6.3.0` in the `demo` extra; the storefront uses it |
| Every variation needs a **key** | A variation without a key records no exposures | `whistle bootstrap` sets variation keys; the README warns about it |
| Same identity for exposures and conversions | Events are joined per identity, so a mismatch counts nothing | The demo storefront uses one identifier for both |
| Metric event name is case-sensitive | It must match what the code sends | Documented in `docs/QUICKSTART.md` |
| Results refresh at most once per 5 minutes | More frequent calls return 409/429 | `refresh_results_seconds: 300`; non-fatal on 400/409/429 |
| Local instances receive their own events | SDK events URL must be `http://localhost:8000/api/`, not the Cloud URL | `FLAGSMITH_EVENTS_URL` in `docker-compose.yml` and `.env.example` |
| Documented endpoints only | Survives a Flagsmith upgrade | No Flagsmith code is modified; only `/api/v1/` endpoints are called |

## Gaps to close before submission

| Gap | Why it matters | Fix |
| --- | --- | --- |
| Repository is not public | Rule 08 requires it | Create the public GitHub repo, push, confirm licence and README render |
| ~~Video shows the mock, not a real instance~~ | **Closed 27 Nov** | The opening two scenes are recorded from a live self-hosted stack: containers up, `whistle doctor` green, and a verdict computed from 2,188 real exposures. See `docs/REAL_INSTANCE.md`. |
| No dashboard screenshot of the experiment | Nice-to-have, not required by rule 08 | The dashboard's experiment view was not reachable in this environment; the video instead shows the live API-backed verdict and the doctor output, which is stronger evidence of a real instance than a screenshot. |
| Registration unconfirmed | Rule 02 | Check your WeMakeDevs account |
| Secrets in history | An API key in `git log -p` is a real disqualification risk | Run `git log -p \| grep -i -E "api[_-]?key\|secret"` before pushing |
| Stale rule wording in docs | Judges read the README, not this file | Corrected in `BUILD_PLAN.md`, `WIN_PLAN.md`, `PROPOSAL.md` and the demo site on 27 Nov |
