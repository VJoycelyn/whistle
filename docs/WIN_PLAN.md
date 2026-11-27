# Winning plan

Toggle Wars runs **26–29 November 2026**. Hacking starts 08:00 IST on the 26th; submissions close 20:00 IST on the 29th. The PS5 + GTA 6 bundle goes to the best project in **Track 03 — Build on Open Source Flagsmith**.

This document is the execution plan around the code that already exists in this repo.

## The rules, as published (checked 22 Nov 2026)

Straight from <https://www.wemakedevs.org/hackathons/flagsmith>:

- **When:** hacking starts 08:00 IST, 26 Nov 2026; submissions close 20:00 IST, 29 Nov 2026. Online, free, solo or team.
- **What to submit:** "Send in your repo, README and demo video before this." Three artifacts, no form field for a live URL.
- **Track 03 prize:** PS5 + GTA 6 bundle. Track description: *"Run Flagsmith yourself and build around it: an integration, a dashboard, a plugin or a starter template."*
- **Track 03 looks for:** self-hosted Flagsmith; integrations and plugins; developer tools; easy for others to reuse.
- **Every track is judged on:** use of Flagsmith (is it core, do flags/experiments do real work); impact (would a team use it); creativity; demo video (problem, what you built, how Flagsmith fits).
- **Hard requirement:** "Flagsmith has to be a core part of your project." AI tools are allowed, but "you still need to understand and explain what you built."
- **Rule 04 (revised):** *"You can get a head start: try Flagsmith and start building your idea with it before the hackathon begins. That's allowed. Submit by the deadline like everyone else."* The code in this repo is therefore **eligible**. The earlier wording — main work must begin after the start — is no longer published.
- **Rule 05 (revised):** *"Flagsmith has to be a core part of your project. You can enter more than one track, and your project is judged in each track you enter."* Track 03 stays the primary entry because it is the only PS5 path; a second track is now an option. See [COMPLIANCE.md](COMPLIANCE.md).
- **AirPods draw:** star <https://github.com/Flagsmith/flagsmith> — separate from the track prizes, so it costs nothing to enter.

Every one of those is checked against this repo in [SUBMISSION.md](SUBMISSION.md).

## Read this first: eligibility

Hackathons normally require the project to be built **during** the event window. Whistle as it stands is a complete, working reference implementation built before the window. Before you submit it, do one of these:

1. **Ask the organisers** in the Flagsmith Discord (link on the hackathon page): "I have a pre-existing open-source tool I'd like to extend and submit — is that eligible, and how should I disclose it?" Get the answer in writing.
2. **Do the real build in-window.** Treat this repo as the blueprint: re-implement or substantially extend it between the 26th and the 29th, with commit history that shows the work. The roadmap below is deliberately sized for that.

Do not quietly submit pre-built work and hope nobody notices. The judges are the Flagsmith team; they will ask.

## Why Track 03, and why this idea

Track 03 rewards: self-hosted Flagsmith, integrations and plugins, developer tools, and *easy for others to reuse*. The PS5 is the prize for that track specifically.

Whistle is built for exactly that rubric:

- **Self-hosted first.** `docker compose up` brings Flagsmith itself, Postgres, the referee and a demo shop. Nothing depends on Flagsmith Cloud.
- **A plugin, not a fork.** It only calls documented Management API endpoints, so it survives Flagsmith upgrades and works against any instance.
- **A developer tool.** CLI, HTTP API, webhooks, policy-as-YAML, and a mock Flagsmith so people can build integrations without an instance.
- **Reusable.** MIT, one-command demo, a documented config file, and a demo storefront others can copy for their own experiments.

The other two tracks are worth entering if you have time, but they are different products: Track 01 needs a real app with a real experiment and a story about what you learned; Track 02 needs an agent that operates Flagsmith. Whistle can *support* a Track 01 entry (it referees the experiment) but cannot be one.

## The four days

The hour-by-hour, rule-compliant version lives in [BUILD_PLAN.md](BUILD_PLAN.md). The summary below is the reasoning behind it.

### Day 1 — Thursday 26 Nov: make it real against real Flagsmith

The single highest-value activity: run the whole loop against an actual self-hosted instance, on camera, and fix what breaks.

- [ ] `docker compose up -d --build`; create project, environment, master API key
- [ ] Enable the Flagsmith-database warehouse; confirm `whistle doctor` is all green
- [ ] `whistle bootstrap --file exp.yaml` to create the flag, metric and experiment
- [ ] `curl "localhost:3000/simulate?n=400"` a few times; watch exposures arrive in Flagsmith
- [ ] Screenshot the real Flagsmith experiment page next to Whistle's verdict on the same experiment
- [ ] Fix every payload mismatch you find (this is where the beta API will surprise you)
- [ ] Commit: "run against self-hosted Flagsmith 2.x, normalise results payload"

**Deliverable by end of day:** proof it works against the real thing, not the mock.

### Day 2 — Friday 27 Nov: the feature that makes it a tool

Pick **one** and do it properly rather than three badly. In order of judge appeal:

1. **GitHub Action** — on PR, comment the verdict for any experiment whose flag changed in the diff. This is the most reusable artifact you can add and it demos in ten seconds.
2. **Sequential testing** — always-valid inference so "peeking" is safe. Shows statistical depth; pairs with a short explanation in the README.
3. **OpenFeature / SDK guardrail hook** — a tiny middleware that reports latency and error rates per variation automatically, so guardrails need no manual push.

- [ ] Implement, test, document
- [ ] Add the demo path to the README and the video script
- [ ] Commit with a clear message

**Deliverable:** one genuinely new capability, with tests.

### Day 3 — Saturday 28 Nov: proof and polish

- [ ] Run the full loop end-to-end three times, from clean `docker compose down -v` each time
- [ ] Record the demo video (script: [DEMO_SCRIPT.md](DEMO_SCRIPT.md)); do three takes, keep the calmest
- [ ] Capture final screenshots from the real instance, not the mock
- [ ] Write the submission text ([SUBMISSION.md](SUBMISSION.md))
- [ ] Add a `CONTRIBUTING.md` and a `good first issue` or two — signals it is meant to be reused
- [ ] Tag `v0.1.0`

**Deliverable:** video, screenshots, submission draft.

### Day 4 — Sunday 29 Nov: submit early

- [ ] Final `pytest`, final README read-through on a phone (judges skim on mobile)
- [ ] Submit by **14:00 IST**, six hours before the deadline — the form will be busy at 19:00
- [ ] Post in the Flagsmith Discord `#hackathon` channel: one screenshot, one sentence, one link
- [ ] Post on X/LinkedIn tagging @GetFlagsmith and @WeMakeDevs
- [ ] Star <https://github.com/Flagsmith/flagsmith> if you haven't (separate AirPods draw)

## Judging psychology, honestly

Four criteria, and they are weighted evenly enough that you should not over-invest in any one.

**Use of Flagsmith.** The failure mode is a project where Flagsmith is a checkbox: a flag toggled once in a corner. Make the integration structural and *visible* — show the API call that changes the flag, show the experiment page in Flagsmith matching the verdict in Whistle.

**Impact.** Judges ask "would I use this on Monday?" Answer it in the first 20 seconds: a real bug class, a real cost. Avoid "imagine if" framing.

**Creativity.** The winning move is a clear, slightly opinionated idea, not a feature list. "A referee that can say no" is a position. "A dashboard with more charts" is not.

**Demo video.** The most under-invested criterion, and the cheapest to win. Clear audio, one idea per shot, captions for the numbers, under three minutes, no dead air.

## Risks

| Risk | Mitigation |
| --- | --- |
| Experimentation is beta; payloads shift | Parsing is defensive; test against a real instance on day 1, not day 4 |
| Flagsmith needs a warehouse for events | Use the Flagsmith-database option for the demo; document the ClickHouse path |
| Docker image pull is slow on demo day | Pull everything the night before; `docker compose up` should take seconds |
| Video runs long | Hard cap 3:00; the 60-second cut in the script is the fallback |
| Pre-built code objection | Ask the organisers first; be ready to rebuild in-window |

## The one-sentence pitch

> Flagsmith tells you which variation is ahead; Whistle tells you whether you're allowed to believe it — and ships the winner when you are.
