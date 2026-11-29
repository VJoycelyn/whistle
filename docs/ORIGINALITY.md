# Provenance and originality

Rule 10 says everything you build is yours, and rule 11 disqualifies plagiarism. This file records the
evidence for both, so the claim can be checked rather than asserted. It was written on 28 November
2026 by auditing the repository itself.

## Authorship

Every commit in the repository has one author:

```
$ git log --format='%an <%ae>' | sort | uniq -c
     15 Venetta Smithen <venetta@example.com>
```

15 commits, one author, no co-authors, no commits carrying another person's identity, no merge
commits from a third-party branch. The licence is MIT, held by the same person:

```
MIT License
Copyright (c) 2026 Venetta Smithen
```

## No third-party source is vendored

The repository is 125 tracked files, of which 5,395 lines are Python written for this project, plus
the hand-written HTML/CSS/JS dashboard. There is no `vendor/`, `third_party/` or `node_modules/`
directory, no copied module, and no Flagsmith source. Whistle talks to Flagsmith only over the
documented HTTP API (`/api/v1/`), which is why it survives an upstream upgrade and why nothing of
theirs is redistributed here.

```
$ git ls-files | grep -iE "vendor|third_party|node_modules"   # no output
$ grep -rn "Copyright" --include="*.py" --include="*.js" --include="*.html" .   # no output
```

Dependencies are ordinary libraries, installed from PyPI, not copied into the tree:

| Package | Role | Licence |
| --- | --- | --- |
| fastapi, uvicorn | HTTP service and dashboard | MIT / BSD-3 |
| httpx | Management API client | BSD-3 |
| pydantic | Payload models | MIT |
| pyyaml | Policy file parsing | MIT |
| pytest, pytest-asyncio (dev) | test suite | MIT / Apache-2.0 |
| flagsmith (demo extra) | sends real exposures and conversions | BSD-3 |

Rule 06 explicitly allows open-source libraries and public APIs, so this is the intended way to build.

## The one artefact derived from upstream, and how it is attributed

`examples/paypal-button.yaml` reproduces the flag name, variation key, metric event and hypothesis
from Flagsmith's own documented PayPal walkthrough
([docs.flagsmith.com/experimentation/example-paypal-button](https://docs.flagsmith.com/experimentation/example-paypal-button)).
It is configuration, not code, and it is attributed in the file itself, in the README's self-hosting
section and in `docs/RESOURCES.md`. Reproducing a vendor's worked example in order to interoperate
with their product is the opposite of plagiarism: it is what makes the demo checkable against their
docs.

## Prior art, stated honestly

Sample-ratio-mismatch detection is not a new idea, and the submission should never pretend otherwise:

- Optimizely, LaunchDarkly, Harness and GrowthBook all surface SRM in their experimentation products.
- **Flagsmith's own results page raises a sample-ratio mismatch warning** and tells you not to act on
  the results. Their docs say so plainly.
- The chi-square test itself dates to 1900.

So what is original here is not the statistic. It is the position and the behaviour: a standalone,
MIT-licensed, self-hosted **enforcement layer** that sits beside a self-hosted Flagsmith, reads every
running experiment through the Management API, recomputes the statistics locally rather than
displaying one number, **refuses** to ship, **pauses** through the API on a guardrail breach, **fails
a deploy** through `whistle gate`, and **writes the rollout back** to the same flag with an actor and
a reason in the audit log. Flagsmith warns on the page you have open. Whistle blocks, records and
gates — for every experiment, whether or not anyone is looking at it.

That combination is the part a judge cannot point at an existing repository for. Say it that way and
the claim survives scrutiny; say "nobody else detects SRM" and it does not.

## AI assistance, disclosed

Rule 07 allows AI coding assistants and requires that the submitter understands and can explain the
code. This project was built with AI assistance, and the reasoning behind every non-obvious decision
is written down in `docs/DESIGN.md`, `docs/ARCHITECTURE.md` and the README's two "how it works"
sections — specifically the chi-square survival function, the beta-binomial comparison with a
Jeffreys prior, the fail-soft polling behaviour, and the exact feature-state payload used to roll a
winner out. Read those before the judging call; they are the answers.

## How to re-verify this yourself

```bash
git log --format='%an <%ae>' | sort | uniq -c          # one author
git ls-files | wc -l                                   # 125 files
git ls-files | grep -iE "vendor|third_party"           # nothing
grep -rn "Copyright" --include="*.py" .                # nothing
git log -p --all | grep -iE "(api[_-]?key|secret|token)\s*[:=]" | grep -v example   # only the dev placeholder
```
