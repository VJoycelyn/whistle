# Contributing

Whistle is a small tool with an opinionated core: a verdict a human can trust, and a rollout a human approved. Contributions that sharpen that are welcome; contributions that turn it into a chart gallery are not.

## Getting set up

```bash
python3 -m venv .venv
./.venv/bin/pip install -e ".[dev,demo]"
./.venv/bin/python -m pytest
./.venv/bin/whistle demo     # http://localhost:8000
```

## Where things live

| Path | What it does |
| --- | --- |
| `whistle/stats.py` | All the maths. Pure functions, no I/O. Start here if you want to change a statistical decision. |
| `whistle/monitor.py` | Parsing Flagsmith payloads and producing a verdict. Also pure. |
| `whistle/referee.py` | The only module that mutates Flagsmith. |
| `whistle/flagsmith_api.py` | API client. Add endpoints here, with a test that pins the payload shape. |
| `whistle/web/` | Dashboard. Hand-written HTML/CSS/JS, no build step, no framework. |

## Ground rules

1. **A new check needs a test that shows the wrong answer being rejected.** The point of this tool is that it says no; prove it does.
2. **Never guess a payload.** If a Flagsmith response shape is uncertain, degrade to `collecting` and log it, rather than inferring a winner.
3. **Mutations go through `referee.py`.** Nothing else calls `pause`, `complete` or `patch_feature_state`.
4. **No new runtime dependencies** without a reason that survives review. The standard library covers the statistics deliberately.
5. **The dashboard stays a single page with no build step.** It is a feature that a judge, or a new user, can read the source in one sitting.

## Good first issues

- Add `Retry-After` handling to the results refresh.
- Show the experiment's hypothesis in the audit log entries.
- Add a `--format json` option to `whistle doctor` for CI use.
- Support Slack Block Kit sections for guardrail breaches with the offending metric's trend.
- Add a GitHub Action that comments the verdict on a PR.

## Pull requests

Small, focused, with a test. Describe the failure mode the change prevents — not the code you wrote.
