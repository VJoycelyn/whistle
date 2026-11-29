# Upload kit — Whistle demo video

Everything below is ready to paste. The master is `docs/video/whistle-demo.mp4`
(2:30, 1920×1080, H.264 High, AAC 192 kbps, −15.8 LUFS, faststart), the thumbnail is
`docs/video/thumbs/whistle-thumbnail.jpg` (1280×720).

## 1. Upload settings

| Field | Value |
| --- | --- |
| File | `whistle-demo.mp4` |
| Thumbnail | `whistle-thumbnail.jpg` |
| Title | `Whistle: a referee for self-hosted Flagsmith experiments (Toggle Wars Track 03)` |
| Visibility | **Public** — unlisted does not count as a submission |
| Audience | Not made for kids |
| Category | Science & Technology |
| Language | English |
| Altered content | No (synthetic voice narration only) |
| Licence | Standard YouTube licence |

## 2. Title (alternatives)

1. `Whistle: a referee for self-hosted Flagsmith experiments (Toggle Wars Track 03)`
2. `Your A/B test says 100% winner. The split says 38/62. — Whistle (Flagsmith hackathon)`
3. `Whistle — catch broken Flagsmith experiments before they ship (Toggle Wars)`

## 3. Description (paste as is)

```
Flagsmith tells you which variation is ahead. Whistle tells you whether you are allowed to believe it.

A Flagsmith experiment can report a 100% chance to be the winner and still be worthless, because the
traffic never split the way it was configured. Every number on the page is then fiction, and nothing
in the dashboard catches it. Whistle is a self-hosted referee that does.

What it does, in a fixed order, for every running experiment:
1. Reads the experiment through the Flagsmith Management API.
2. Runs a chi-square test of the observed split against the split you configured. If it fails, do not trust the result.
3. Checks guardrail metrics against their budgets. A breach pauses the experiment through the API.
4. Only if both pass does it call the winner, and it still waits for a human to press Ship.
5. Shipping sets the winning variation to 100% and the losers to 0 on the same flag, and writes an
   audit entry naming the actor and the reason.

How it uses Flagsmith: reads experiments, results and exposures over the Management API and recomputes the statistics locally instead of trusting a single number; writes back through documented endpoints, pausing or completing an experiment and patching the feature state so the winner gets 100% and the losers 0 on the same flag; acts on kill switches and rollout percentages with a recorded reason; and refuses to ship a split that fails the chi-square test.

Recorded against a real self-hosted instance: three containers up, Postgres warehouse connected,
six green doctor checks, 2,188 exposures, and a verdict computed from that instance. The demo shop
traffic used for the later scenes is simulated, which the hackathon FAQ allows.

Repo: https://github.com/VJoycelyn/whistle
Live demo: https://whistle-mwlkf4ok.manus.space
Release: https://github.com/VJoycelyn/whistle/releases/tag/v1.0.0
Published: https://youtu.be/IOFax_V2uJw
Self-host: docker compose up -d --build && whistle doctor

MIT licensed. Track 03, Toggle Wars (WeMakeDevs x Flagsmith), 26-29 November 2026.

Chapters
0:00 Whistle
0:04 A real self-hosted instance
0:16 A live verdict from 2,188 exposures
0:27 The problem: a 100% winner on a 38/62 split
0:46 What Whistle is
1:03 Check one: the traffic split
1:26 Check two: guardrails
1:42 Shipping the winner
1:57 Why it matters
2:14 How it uses Flagsmith
```

## 4. Tags

```
flagsmith, feature flags, a/b testing, experimentation, sample ratio mismatch, chi-square test,
self-hosted, open source, toggle wars, wemakedevs, hackathon, fastapi, python, guardrail metrics,
feature flag management, statistical significance, docker
```

## 5. Upload steps (phone or desktop, about four minutes)

1. YouTube app → **+** → **Upload a video** (or studio.youtube.com → Create → Upload videos).
2. Pick `whistle-demo.mp4`. Wait for the upload bar to finish; do not close the app.
3. Title: paste from section 2. Description: paste from section 3.
4. Thumbnail: choose **Upload thumbnail** and pick `whistle-thumbnail.jpg`.
5. Audience: **No, it's not made for kids**. Next.
6. Visibility: **Public**. Next → **Publish**.
7. Copy the watch URL (`https://youtu.be/XXXXXXXXXXX`). Send it back here.

The URL is the last missing field in the submission form.

## 6. Submission form values

| Field | Value |
| --- | --- |
| Track | 03 — open source / self-hosted |
| Project name | Whistle |
| Repo | https://github.com/VJoycelyn/whistle |
| README | https://github.com/VJoycelyn/whistle#start-here |
| Video | the `youtu.be` link from step 7 |
| Live demo | https://whistle-mwlkf4ok.manus.space |
| One-liner | A self-hosted referee that refuses to ship a Flagsmith experiment whose traffic split has already broken. |

Deadline: 29 November 2026, 20:00 IST (14:30 UTC).
