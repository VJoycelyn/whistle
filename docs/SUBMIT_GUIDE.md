# Submitting Whistle — the checklist, in order

Everything below is what the organisers ask for, in the order they ask for it. Items marked **done** are already true; the rest are yours to do in a browser.

## 1. The repository — done

**<https://github.com/VJoycelyn/whistle>** is public, default branch `main`, MIT licence visible, 8 commits, topics set (`flagsmith`, `experimentation`, `ab-testing`, `developer-tools`, `self-hosted`).

Verified at the time of writing: no `.env` tracked, no API keys in the working tree or the history, README served at `raw.githubusercontent.com` with HTTP 200.

If you change anything locally, publish it with:

```bash
cd /home/ubuntu/whistle.repo
git add -A && git commit -m "what changed"
git push github main
```

## 2. The README — done, one thing to add at the end

Rule 08 asks for setup steps **and** how Flagsmith was used. Both are present: `## Try it in one command`, `## Self-hosted, with a real experiment`, and the endpoint-level detail in `## How it's built`.

The one thing worth adding once you have recorded it: the YouTube link at the very top, above the fold, so a judge sees the video before they see anything else.

## 3. The demo video — needs a decision

`docs/video/whistle-demo.mp4` (1:55, narrated, captioned, opening recorded from a live self-hosted instance) is in the repository, but rule 08 asks for a *short demo video*, and a judge is more likely to press play on YouTube than to download an MP4.

1. Open <https://youtube.com/upload> and upload `docs/video/whistle-demo.mp4`.
2. Title: **Whistle — an experiment referee for self-hosted Flagsmith (Toggle Wars, Track 03)**.
3. Description: one paragraph on the problem, one on what Whistle does, one naming Flagsmith and Track 03, then the repo link.
4. Visibility: **Public**, not Unlisted. Unlisted links sometimes fail the organiser's check.
5. Paste the URL into the top of `README.md` and push.

**The gap worth fixing first:** the current cut shows the mock, not a real instance. Track 03's first criterion is self-hosted Flagsmith, and the video is where judges look for it. A 20-second opening shot of `docker compose up` and the Flagsmith dashboard beside Whistle would do more for your score than any remaining feature.

## 4. Registration — check it

Rule 02: register on the hackathon page with a WeMakeDevs account, and every team member must register. If you have not clicked **Register now** on <https://www.wemakedevs.org/hackathons/flagsmith>, do that before anything else — an unregistered team cannot submit.

## 5. Submit — before 20:00 IST on 29 November

On the same hackathon page, the submission form asks for the three artifacts rule 08 names:

| Field | What to paste |
| --- | --- |
| Repository | `https://github.com/VJoycelyn/whistle` |
| README | `https://github.com/VJoycelyn/whistle#readme` |
| Demo video | the YouTube URL from step 3 |
| Track | **Track 03 — Build on Open Source Flagsmith** |

Screenshot the confirmation page. Rule 03 says late submissions are not accepted, so aim for **18:00 IST on 29 November**, two hours early.

## 6. Optional: a second track

Rule 05 now allows entering more than one track, and each is judged separately. Track 02 (AI agents, $1,000) is the only plausible second entry, because Whistle's CLI already exposes the JSON a tool needs — but a half-built agent will not beat a finished referee, and the PS5 only comes from Track 03. Only do this if the video and the real-instance screenshot are both finished.

## What is left, in priority order

1. A public YouTube video, re-recorded against a real self-hosted instance.
2. A screenshot of the Flagsmith experiment page beside Whistle's verdict, pasted into the README.
3. Confirmation that your registration exists.
4. The submission itself, two hours before the deadline.

Nothing else on the list changes the outcome.
