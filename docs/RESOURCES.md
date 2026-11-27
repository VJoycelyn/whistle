# The hackathon resources, and what Whistle does with each

The [resources page](https://www.wemakedevs.org/hackathons/flagsmith/resources) lists nine links. This is what each one is, whether it changes anything in Whistle, and where the answer shows up in the code.

## Used, and it changed something

**Example: test a PayPal button** ([docs](https://docs.flagsmith.com/experimentation/example-paypal-button)). This is the highest-value link on the page, because it is Flagsmith's own end-to-end walkthrough and it happens to be the same experiment Whistle's demo uses. Three things came out of reading it properly.

The first is naming. Whistle's demo now reproduces the documented example exactly — flag `paypal_button`, variation `show-paypal`, metric `Checkout Completion` on the event `checkout_completed`, the same hypothesis, the same 10% rollout — so a judge who has read that page recognises the setup instead of having to map two vocabularies. It is checked in as [`examples/paypal-button.yaml`](../examples/paypal-button.yaml) and created with `whistle bootstrap --file examples/paypal-button.yaml`.

The second is the enrolment subtlety. A 10% rollout means 90% of identities never enter the experiment, so the split worth testing is the split between *enrolled* variants, not the split across all traffic. Whistle already tests variant-against-variant, and this is now stated explicitly in the README's limitations, because getting it wrong is the most common way to "discover" a sample ratio mismatch that is not there.

The third is instrumentation. The page is blunt that the SDK must be initialised with events enabled and the user identified before the flag is resolved, and that anonymous visitors need a persistent GUID. The demo storefront does exactly that, and `docs/QUICKSTART.md` calls out the failure modes it prevents.

**Experimentation docs** ([docs](https://docs.flagsmith.com/experimentation/)). The source for the metric, experiment and results endpoints Whistle calls, and for the beta caveat in the README: payload shapes may drift, so parsing is defensive and unknown shapes degrade to `collecting`.

**Set up with a coding agent** ([docs](https://docs.flagsmith.com/experimentation/set-up-with-a-coding-agent)). Not used at runtime, but it is the checklist Whistle's prerequisites were verified against: warehouse connection, events-capable SDK versions, variation keys, identity consistency, case-sensitive event names, and the five-minute results refresh limit.

**Self-host with Docker Compose** ([docs](https://docs.flagsmith.com/deployment-self-hosting/hosting-guides/docker)). `docker-compose.yml` follows it: Postgres, the Flagsmith API with `EXPERIMENTATION_ENABLED: 'true'`, the task processor, and — for local experimentation — the Flagsmith database chosen as the warehouse. `whistle doctor` refuses to proceed when no warehouse is connected, with the link to the warehouse page in the error.

**Try Flagsmith** and **Flagsmith on GitHub**. Whistle targets the open-source build and modifies none of it; every call is a documented endpoint, which is what makes it an integration rather than a fork.

## Read, and deliberately not used

**Flagsmith CLI docs.** The v2 CLI is excellent for setting up an experiment from a terminal, and it is the foundation of Track 04. Whistle does not wrap it: the two tools answer different questions. The CLI *creates* experiments; Whistle *judges* them and acts on the verdict. Mentioning the CLI in the README as the recommended way to create the flag, metric and experiment — with `whistle bootstrap` as the scripted alternative — is the honest division of labour.

**Agent Skills spec.** Relevant only to Track 04, which is a $500 cash prize for a skill built on the Flagsmith CLI. If there were time for a second track, this is the one Whistle's CLI gate could plausibly extend into ("ship this safely"), but a half-built skill would not beat a finished referee, and the PS5 is Track 03.

**Experimentation demo app** and **the demo video.** Watched for the shape of a good demo rather than reused: their video shows the problem, then the flag, then the result. Whistle's video follows the same three beats and adds the fourth that is the whole point — the referee refusing to ship.

**Getting started with feature flags** and **Deploy on Kubernetes with Helm.** Background. The Helm chart is worth a line in the README as the path for anyone who wants Whistle beside a production Flagsmith, but it is not a thing to build in the remaining hours.

## What this means for the remaining time

Nothing on the resources page requires new code except the naming alignment, which is done. The gap that matters is not a missing feature — it is that no judge has yet seen Whistle running against a real self-hosted instance. The resources confirm how cheap that is: `docker compose up`, choose the Flagsmith database as the warehouse, run `whistle bootstrap --file examples/paypal-button.yaml`, send a few hundred simulated identities, and screenshot both dashboards side by side.
