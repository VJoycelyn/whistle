# Demo video script (2:45)

The judges score the video on three things: does it show the problem, what you built, and how Flagsmith fits in. Keep it under three minutes, record at 1440p, and never show a dead screen while you talk.

## Before you record

```bash
# terminal 1
cd whistle && ./.venv/bin/whistle demo --host 0.0.0.0 --port 8000

# build up some history so the trend lines are real
for i in 1 2 3 4 5; do curl -s -X POST localhost:8000/api/sync -d '{}' > /dev/null; sleep 12; done
```

Open <http://localhost:8000> in a clean browser window (no bookmarks bar, 100% zoom). Have the Flagsmith experiment page open in a second tab if you are also showing a real instance. Close Slack. Turn on Do Not Disturb.

## Shot list

**0:00–0:20 — The problem, with a real number.**

> "This experiment says the new pricing page is 19% better, with a 100% chance to be the winner. It's wrong. The split was 38/62 instead of 50/50, so every number on this page is fiction. This is the most common way A/B tests fail, and almost nothing catches it."

Show the `pricing_page` card with the SRM verdict.

**0:20–0:45 — What Whistle is.**

> "Whistle is a self-hosted referee for Flagsmith experiments. It polls your Flagsmith instance, checks that the traffic split is real, watches guardrail metrics, and when the maths actually holds up, it rolls the winner out to 100% — with a human approving the rollout."

Show the whole dashboard, slowly, top to bottom. The four KPI cards are the story: 5 watched, 1 ready, 2 untrustworthy, 0 awaiting approval.

**0:45–1:15 — The check that matters.**

Click **Details** on `pricing_page`. Point at the traffic split line.

> "Whistle runs a chi-square test against the split you configured. p equals 3 times 10 to the minus 265. That's not a rounding error, that's a bucketing bug — and Whistle refuses to ship it. The Ship button is gone, not just disabled."

**1:15–1:40 — Guardrails.**

Close, click **Details** on `search_ranking`.

> "This one is winning on the primary metric but the new ranking model is 87% slower than control. The guardrail budget was 10%. Whistle paused the experiment through the Flagsmith API before more traffic landed, and paged a human."

**1:40–2:05 — The happy path, and the rollout.**

Click **Details** on `checkout_button`.

> "Here the split is clean, we have 46,000 exposures, PayPal converts at 6.2% against 4.9% for control, and the chance to be best is 100%. Guardrails are clean, so the referee calls it ready — and stops, because a human should press the button."

Click **Ship show-paypal to 100%**, confirm. Then show the Flagsmith tab: the flag now has `show-paypal` at 100% and control at 0%, same flag, same history.

> "The experiment is ended, the winning variation is live for everyone, and the losing variation is at zero. Every step is in the audit log with a name and a reason."

**2:05–2:25 — It's a real tool, not a demo.**

Cut to terminal.

```bash
whistle status
whistle doctor
docker compose up -d
```

> "One command to self-host it next to your own Flagsmith: Postgres, Flagsmith with experimentation enabled, Whistle, and a demo shop that runs a genuine experiment. Or whistle demo if you just want to look at it, with no install at all. Fifty-one tests, MIT licensed, and it only uses documented Flagsmith endpoints."

**2:25–2:45 — Close.**

> "Flagsmith tells you which variation is ahead. Whistle tells you whether you're allowed to believe it. Every experiment needs a referee."

End on the dashboard.

## Recording notes

- **Speak at one speed.** The most common hackathon-video mistake is rushing the middle. Pause for a beat after each number.
- **Cursor discipline.** Move the pointer once per shot, then stop. Do not circle.
- **No live typing** of long commands; paste them, and cut the waiting.
- **Captions** for the key numbers (p-value, 87%, 6.2% vs 4.9%) so the video works on mute — most judges watch with sound off first.
- **Thumbnail:** the dashboard with the four KPI cards and the words "Every experiment needs a referee".

## If you only have 60 seconds

Problem (10s) → SRM card (15s) → guardrail card (15s) → ship the winner (15s) → "one command to self-host, MIT" (5s).
