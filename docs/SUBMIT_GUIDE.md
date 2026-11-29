# Submitting Whistle — the checklist, in order

Verified 28 November 2026, 15:55 UTC. Deadline: **20:00 IST on 29 November (14:30 UTC)**. Rule 03: late submissions are not accepted, so aim to submit by **18:00 IST (12:30 UTC)** — two hours of slack.

## 1. Repository — done

**<https://github.com/VJoycelyn/whistle>** is public, default branch `main`, MIT licence, topics set (`flagsmith`, `experimentation`, `ab-testing`, `developer-tools`, `self-hosted`). 26 commits, 20 of them inside the hacking window. Working tree clean. 69 tests pass.

Release **v1.0.0** exists with the demo video attached, so a judge can watch it without cloning: <https://github.com/VJoycelyn/whistle/releases/tag/v1.0.0>

Rule 04 is satisfied honestly: the repo was started before the window, and the work inside the window is visible in `git log --since="2026-11-26T02:30:00Z"`.

## 2. README — done

Rule 08 asks for setup steps **and** how Flagsmith was used. Both are present: `## Try it in one command`, `## Self-hosted, with a real experiment`, `## What it actually checks`, and the endpoint-level detail in `## How it's built`. `docs/QUICKSTART.md` is a three-minute path for a judge, linked from the README.

One line still to add: the YouTube URL, at the very top, once the video is uploaded.

## 3. Demo video — the only real gap left

`docs/video/whistle-demo.mp4` is 1:55, 1280×720, narrated, captioned, −16 LUFS. The first two scenes are recorded from a genuine self-hosted Flagsmith (podman: Postgres, API, frontend, nginx proxy) showing `podman ps`, `whistle doctor` and `whistle status` against 2,188 real exposures.

It is in the repo and attached to the release, but rule 08 says "a short demo video", and judges press play on YouTube rather than downloading an MP4. Upload it:

1. <https://youtube.com/upload> → select `docs/video/whistle-demo.mp4`.
2. Title: **Whistle — an experiment referee for self-hosted Flagsmith (Toggle Wars, Track 03)**
3. Description:

   > Self-hosted Flagsmith tells you which experiment variation is ahead. It does not tell you whether the split is valid, whether a guardrail metric broke, or how long until the result means anything — and rolling the winner out is a manual step. Whistle is the referee: it checks the split with a chi-square test, computes win probability and required sample size, watches guardrail metrics, and when the verdict is ready_to_ship it patches the flag so the winner gets 100% and the losers 0%, through the Flagsmith API.
   >
   > Built on a real self-hosted Flagsmith instance (Docker Compose: Flagsmith, Postgres, task processor, demo storefront). 69 tests, MIT.
   >
   > Repo: https://github.com/VJoycelyn/whistle
   > Release with the video attached: https://github.com/VJoycelyn/whistle/releases/tag/v1.0.0
   > Toggle Wars — The Flagsmith Experimentation Hackathon, Track 03.

4. Visibility: **Public**. Unlisted links sometimes fail the organiser's check.
5. Paste the URL at the top of `README.md` and push.

## 4. Registration — check it now

Rule 02: register on the hackathon page with a WeMakeDevs account. If you have not clicked **Register now** on <https://www.wemakedevs.org/hackathons/flagsmith>, nothing else matters — an unregistered team cannot submit. A team of one is allowed (rule 01: teams of 1 to 4).

## 5. Submit — before 12:30 UTC on 29 November

The submission form on the hackathon page asks for the artifacts rule 08 names. Paste exactly:

| Field | What to paste |
| --- | --- |
| Repository | `https://github.com/VJoycelyn/whistle` |
| README | `https://github.com/VJoycelyn/whistle#readme` |
| Demo video | the YouTube URL from step 3 |
| Track | **Track 03 — Build on Open Source Flagsmith** |

Screenshot the confirmation page. If the form asks for a description, use the first paragraph of the video description above.

## 6. Second track — optional, and only after step 5

Rule 05 allows entering more than one track and judges you separately in each. Track 02 (AI agents, $1,000 cash) is the only plausible second entry, because Whistle already exposes JSON through its CLI and HTTP API. But a half-built agent will not beat a finished referee, and the PS5 only comes from Track 03. Do not start it before the submission in step 5 is confirmed.

## 7. What the judges are scoring, and where to find it

Scorecard (same for every track): use of Flagsmith, impact, creativity, demo video.

| Criterion | Evidence a judge can reach in under three minutes |
| --- | --- |
| Use of Flagsmith | `whistle doctor` and `whistle status` in the video's first 25 seconds, against a live instance; `whistle/flagsmith_api.py` shows the real endpoints used |
| Impact | `## The problem` in the README — the three failure modes Whistle refuses to ship on |
| Creativity | The verdict function: a tool that can say *do not trust this*, and that stops to ask a human before shipping |
| Demo video | Three verdicts on one screen — broken split, guardrail breach, genuine winner shipped |

Track 03 criteria: self-hosted Flagsmith (Docker Compose + `docs/REAL_INSTANCE.md`), integrations and plugins (`action.yml`, Slack and generic webhooks, JSON API), developer tools (seven CLI commands, YAML policy, mock Flagsmith), easy for others to reuse (MIT, one-command demo, 69 tests, quickstart for judges).

## Priority order for the remaining time

1. **Register** if you have not. Ten minutes, and it gates everything.
2. **Upload the video as Public** and put the URL at the top of the README. Twenty minutes.
3. **Submit the form** with the four fields above, then screenshot the confirmation. Ten minutes.
4. Only then: polish. The repo does not need another feature; it needs to be submitted.

Nothing else on this list changes the outcome.
