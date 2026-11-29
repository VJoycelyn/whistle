# Compliance review — rules, track criteria, scorecard

Re-checked against the live pages on **28 November 2026, 20:30 UTC**:
[the rules](https://www.wemakedevs.org/hackathons/flagsmith/rules),
[the tracks, judging and FAQ page](https://www.wemakedevs.org/hackathons/flagsmith) and
[Flagsmith's experimentation setup guide](https://docs.flagsmith.com/experimentation/set-up-with-a-coding-agent).

## One correction to the previous review

The earlier version of this file said rule 05 allowed more than one track. The live text today
reads: *"Flagsmith has to be a core part of your project. Enter one track, and your project is
judged in that track."* **One track only, and it is Track 03.** Do not enter a second track, and do
not describe the project as a multi-track entry anywhere in the submission. Nothing else in the
rules changed.

## House rules

| Rule | Live wording (abridged) | Status | Evidence |
| --- | --- | --- | --- |
| 01 | Teams of 1–4, one team per person, one project per team | Met | Solo entry. |
| 02 | Register on the page with a WeMakeDevs account | **Met** | Two confirmations in the account inbox: "You're registered for Toggle Wars! Checkout prizes and schedule" (WeMakeDevs, 22 Nov 23:23 UTC) and "Registration confirmed for [Online] Win a PS5 with GTA 6 at Toggle Wars" (Luma, 20 Nov 18:52 UTC). Day 1 and Day 2 broadcast emails are addressed to the participant. |
| 03 | 8:00 IST 26 Nov → 20:00 IST 29 Nov, no late submissions | On track | 8 commits inside the window. Submit by 18:00 IST 29 Nov, two hours of slack. |
| 04 | Head start allowed; submit by the deadline | Met | Whole repository is eligible. |
| 05 | Flagsmith core; **one** track | Met | Flagsmith is the system of record: verdicts are computed from its experiment results and every action is written back through its API. Track 03 only. |
| 06 | Frameworks, OSS libraries, public APIs allowed | Met | FastAPI, uvicorn, httpx, pydantic, PyYAML — permissively licensed. |
| 07 | AI assistants allowed; you must understand and explain the code | **Owner action** | Be able to explain the chi-square check, the beta-binomial comparison and the PATCH payload without notes. The narration and README both describe them in plain language, so rehearse from those. |
| 08 | Public repo + README with setup steps and how Flagsmith was used + short demo video of the working project | **Met** | Public repo, README opening with `## Start here` (two-command setup, then "How Whistle uses Flagsmith"), and a 2:30 1080p narrated video, public at https://youtu.be/17T6SpjF_2A. A clean clone was installed and run on 28 Nov: install OK, dashboard HTTP 200, 69 tests pass. |
| 09 | Online, free, open worldwide | Met | — |
| 10 | You own what you build | Met | MIT, single author. |
| 11 | Respect; no plagiarism or judging tampering | Met | Original work; no Flagsmith source modified. |
| 12 | Organisers may disqualify breaches; judging final | Acknowledged | — |

## Track 03 — Build on Open Source Flagsmith (the PS5 + GTA 6 bundle)

| What the page says judges look for | Status | Where it shows |
| --- | --- | --- |
| Self-hosted Flagsmith | Met | `docker-compose.yml` runs Postgres, Flagsmith with `EXPERIMENTATION_ENABLED: 'true'`, the task processor and Whistle. The stack was brought up and driven end to end: `whistle doctor` green, real exposures and conversions in its warehouse, a verdict computed from 2,188 exposures. The first two scenes of the video are that run — `docs/REAL_INSTANCE.md`. |
| Integrations and plugins | Met | GitHub Action (`action.yml`), Slack webhook, generic webhook, JSON API, guardrail ingest endpoint. |
| Developer tools | Met | `whistle status/sync/gate/ship/pause/guardrail/bootstrap/doctor/prune`, with `gate` exiting 0/1/2 for CI. |
| Easy for others to reuse | Met | MIT, one command, `.env.example`, `docs/QUICKSTART.md`, and a README that a judge can follow without asking anyone — verified by clean clone on 28 Nov. |

Track tip: *"Getting Flagsmith running is where you start, not the project itself. Build the thing
you wished existed while you were setting it up, and package it so others can use it without asking
you how."* Whistle is that thing: it tells you the split is broken before you trust the result.

## The scorecard

The page lists four criteria for every project, whatever the track.

| Criterion | How this entry answers it |
| --- | --- |
| **Use of Flagsmith** | Reads experiments, results and exposures over the Management API; writes back through documented endpoints (pause, complete, feature-state patch so the winner gets 100% and the losers 0 on the same flag); acts on kill switches and rollout percentages with a recorded reason; refuses to ship a split that fails chi-square. Remove Flagsmith and there is no product. The video states these four verbs on a card at 1:41. |
| **Impact** | Sample-ratio mismatch is the failure that quietly invalidates A/B results. Flagsmith's results page already raises a warning for it, and that is the right first line of defence — Whistle is the enforcement layer around that warning: it polls every experiment continuously rather than only the page someone has open, reports the p-value and hours-to-decision instead of a banner, blocks the rollout and fails a deploy (`whistle gate`), pauses on guardrail breach through the API, and records who did what. It ships as a CLI and a GitHub Action, so it fits where teams already work. |
| **Creativity** | Everyone builds experiments. This is a referee *for* experiments — a statistical auditor that can veto a rollout, which is the inverse of the usual demo. |
| **Demo video** | 2:30, 1080p, narrated and captioned. Opens on a real self-hosted instance (containers, warehouse, doctor), then the problem with the number visible on screen, the two checks, the rollout, and the Flagsmith usage card. |

## Flagsmith's own prerequisites

The requirements most likely to sink an entry quietly.

| Prerequisite | What it means | How Whistle handles it |
| --- | --- | --- |
| A connected warehouse | Experiments store events in ClickHouse, Databricks or the local warehouse; without one there are no results | `whistle doctor` calls `GET environments/<key>/warehouse-connections/` and fails loudly with the docs link if empty |
| An events-capable SDK | JavaScript/React 12.4.0+, Python 6.3.0+, Java 8.2.0+, Node 9.1.0+, Go v5.3.0+, Flutter 6.2.0+ | `flagsmith>=6.3.0` in the `demo` extra; the storefront uses it |
| Every variation needs a **key** | A variation without a key records no exposures | `whistle bootstrap` sets variation keys; the README warns about it |
| Same identity for exposures and conversions | Events are joined per identity, so a mismatch counts nothing | The demo storefront uses one identifier for both |
| Metric event name is case-sensitive | It must match what the code sends | Documented in `docs/QUICKSTART.md` |
| Results refresh at most once per 5 minutes | More frequent calls return 409/429 | `refresh_results_seconds: 300`; non-fatal on 400/409/429 |
| Local instances receive their own events | SDK events URL must be `http://localhost:8000/api/`, not the Cloud URL | `FLAGSMITH_EVENTS_URL` in `docker-compose.yml` and `.env.example` |
| Documented endpoints only | Survives a Flagsmith upgrade | No Flagsmith code modified; only `/api/v1/` endpoints called |

## What is left

| Item | Owner | Note |
| --- | --- | --- |
| Upload the video to YouTube as **Public** | You | Unlisted does not count. Kit in `docs/video/YOUTUBE.md`. |
| Paste the `youtu.be` link back here | You | It goes at the top of the README, then I push. |
| File the submission form before 18:00 IST 29 Nov | You | Field values in `docs/video/YOUTUBE.md` §6. |
| Be ready to explain the code (rule 07) | You | Rehearse from the README's two "how it works" sections. |
| Rotate the Flagsmith password and delete the `manus-setup` API key | You | Housekeeping after the deadline, not part of the entry. |

Checked and clean: no credentials in git history (`git log -p` scanned for key/token/secret
assignments; the only hit is the `dev-only-change-me` placeholder in `docker-compose.yml`), no
Flagsmith source vendored, MIT licence present, CI green on every commit since the `--help` fix.
