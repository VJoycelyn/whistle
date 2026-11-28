"""``whistle`` command line: serve, demo, status, sync, ship, guardrails, doctor."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

from .config import load_config
from .flagsmith_api import FlagsmithClient, FlagsmithError
from .models import Verdict
from .referee import Referee, RefereeError
from .store import Store

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
GOOD = "\033[92m"
BAD = "\033[91m"
COLOURS = {
    "ready_to_ship": "\033[92m",
    "healthy": "\033[96m",
    "collecting": "\033[90m",
    "at_risk": "\033[93m",
    "inconclusive": "\033[93m",
    "srm": "\033[91m",
    "guardrail_breach": "\033[91m",
    "paused": "\033[90m",
    "shipped": "\033[95m",
    "stopped": "\033[90m",
}


def _supports_colour() -> bool:
    return sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def paint(text: str, colour: str) -> str:
    return f"{colour}{text}{RESET}" if _supports_colour() else text


def verdict_label(verdict: str) -> str:
    return paint(f"{verdict:<17}", COLOURS.get(verdict, ""))


def print_table(rows: list[dict]) -> None:
    if not rows:
        print("No experiments. Check FLAGSMITH_ENVIRONMENT_KEY and the API URL.")
        return
    header = f"{'ID':>6}  {'FLAG':<24} {'VERDICT':<17} {'EXPOSURES':>10} {'WINNER':<16} {'CHANCE':>7}"
    print(paint(header, BOLD))
    print(paint("-" * len(header), DIM))
    for row in rows:
        chance = (row.get("chance_to_win") or {}).get(row.get("winner") or "", None)
        print(
            f"{row['experiment_id']:>6}  {row['feature_name'][:24]:<24} {verdict_label(row['verdict'])} "
            f"{row['total_exposures']:>10,} {(row.get('winner') or '-'):<16} "
            f"{(f'{chance:.0%}' if chance is not None else '-'):>7}"
        )
        for reason in (row.get("reasons") or [])[:2]:
            print(paint(f"        · {reason}", DIM))


# --------------------------------------------------------------------- commands


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from .server import create_app

    cfg = load_config(args.config)
    if args.environment:
        cfg.environment_key = args.environment
    app = create_app(cfg)
    print(f"Whistle on http://127.0.0.1:{args.port}  →  {cfg.api_url}")
    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Run the mock Flagsmith API and the dashboard together, fully offline."""
    import uvicorn

    from .mock_flagsmith import create_app as create_mock
    from .server import create_app, demo_config

    os.environ.setdefault("WHISTLE_DEMO_API", f"http://127.0.0.1:{args.mock_port}/api/v1/")
    cfg = demo_config()
    mock_app = create_mock()

    config = uvicorn.Config(mock_app, host="127.0.0.1", port=args.mock_port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="mock-flagsmith", daemon=True)
    thread.start()
    for _ in range(50):
        time.sleep(0.1)
        if server.started:
            break

    print(paint("\n  Whistle demo — no Flagsmith install needed", BOLD))
    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print(f"  Dashboard  http://{shown}:{args.port}")
    print(f"  Mock API   http://127.0.0.1:{args.mock_port}/api/v1/  (press Ctrl+C to stop)\n")

    app = create_app(cfg)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    referee = Referee(cfg)
    rows = referee.experiments()
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    print_table(rows)
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    referee = Referee(cfg)
    rows = referee.sync(refresh_results=args.refresh)
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    print_table(rows)
    return 0


def cmd_gate(args: argparse.Namespace) -> int:
    """CI gate: exit non-zero when an experiment must not be trusted.

    This is the command the GitHub Action runs. It polls Flagsmith once (unless
    --no-sync is passed), then fails the build if any experiment is in one of
    the verdicts listed in --fail-on.
    """
    cfg = load_config(args.config)
    referee = Referee(cfg)
    if args.no_sync:
        rows = referee.experiments()
    else:
        rows = referee.sync(refresh_results=args.refresh)

    fail_on = {v.strip() for v in args.fail_on.split(",") if v.strip()}
    blocking = [row for row in rows if row.get("verdict") in fail_on]

    if args.json:
        print(json.dumps({
            "ok": not blocking,
            "fail_on": sorted(fail_on),
            "blocking": [
                {
                    "experiment_id": row.get("experiment_id"),
                    "name": row.get("name"),
                    "feature_name": row.get("feature_name"),
                    "verdict": row.get("verdict"),
                    "reasons": row.get("reasons", []),
                }
                for row in blocking
            ],
            "experiments": rows,
        }, indent=2))
        return 0 if not blocking else 1

    print_table(rows)
    if blocking:
        print()
        for row in blocking:
            print(paint(
                f"  gate failed: {row.get('name')} ({row.get('feature_name')}) "
                f"is '{row.get('verdict')}'",
                BAD,
            ))
            for reason in row.get("reasons", []):
                print(f"    - {reason}")
        print(paint(f"\n  {len(blocking)} experiment(s) blocked the gate.\n", BAD))
        return 1
    print(paint("\n  gate passed: every experiment is safe to trust.\n", GOOD))
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    referee = Referee(cfg)
    seen: dict[int, str] = {}
    print(paint("Watching experiments. Ctrl+C to stop.", DIM))
    try:
        while True:
            try:
                rows = referee.sync()
            except RefereeError as exc:
                print(paint(f"sync failed: {exc}", "\033[91m"))
                rows = []
            for row in rows:
                previous = seen.get(row["experiment_id"])
                if previous != row["verdict"]:
                    stamp = time.strftime("%H:%M:%S")
                    change = f"{previous} → {row['verdict']}" if previous else row["verdict"]
                    print(f"[{stamp}] {row['feature_name']:<24} {paint(change, COLOURS.get(row['verdict'], ''))}")
                    if previous is not None:
                        for reason in (row.get("reasons") or [])[:2]:
                            print(paint(f"            · {reason}", DIM))
                    seen[row["experiment_id"]] = row["verdict"]
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


def cmd_ship(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    referee = Referee(cfg)
    try:
        result = referee.act(
            args.experiment_id, "ship", actor=args.actor,
            reason=args.reason or "shipped from CLI", force=args.force, dry_run=args.dry_run,
        )
    except (RefereeError, FlagsmithError) as exc:
        print(paint(f"refused: {exc}", "\033[91m"))
        return 2
    print(json.dumps(result, indent=2))
    return 0


def cmd_pause(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    referee = Referee(cfg)
    try:
        result = referee.act(args.experiment_id, "pause", actor=args.actor, reason=args.reason)
    except (RefereeError, FlagsmithError) as exc:
        print(paint(f"failed: {exc}", "\033[91m"))
        return 2
    print(json.dumps(result, indent=2))
    return 0


def cmd_guardrail(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    referee = Referee(cfg)
    result = referee.report_guardrail(
        args.experiment_id, args.metric, args.variant, args.successes, args.trials
    )
    print(json.dumps(result, indent=2))
    return 0


def cmd_bootstrap(args: argparse.Namespace) -> int:
    from .bootstrap import bootstrap, load_spec

    cfg = load_config(args.config)
    client = FlagsmithClient(cfg.api_url, cfg.api_key, cfg.environment_key)
    spec = load_spec(args.file)
    report = bootstrap(client, cfg, spec)
    print(json.dumps(report, indent=2))
    print(
        paint(
            "\nNext: point your app at the flag, send the conversion event, then run "
            "`whistle serve` to referee the result.",
            DIM,
        )
    )
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    client = FlagsmithClient(cfg.api_url, cfg.api_key, cfg.environment_key)
    print(paint("Whistle doctor", BOLD))
    checks: list[tuple[str, bool, str]] = []

    checks.append(("api_url", bool(cfg.api_url), cfg.api_url))
    checks.append(("environment_key", bool(cfg.environment_key), cfg.environment_key or "missing"))
    checks.append(("api_key", bool(cfg.api_key), "set" if cfg.api_key else "missing (management API needs one)"))

    info = client.ping()
    api_ok = "experiments_error" not in info
    checks.append(("management API reachable", api_ok, info.get("experiments_error", "ok")))
    if "experiments" in info:
        checks.append(("experiments visible", True, str(info["experiments"])))
    warehouse_ok = bool(info.get("warehouse_ok"))
    checks.append(
        (
            "warehouse connected",
            warehouse_ok,
            "ok" if warehouse_ok else "no warehouse connection: experiments cannot store events",
        )
    )

    for name, ok, detail in checks:
        mark = paint("✓", "\033[92m") if ok else paint("✗", "\033[91m")
        print(f"  {mark} {name:<24} {paint(str(detail)[:90], DIM)}")

    if not warehouse_ok:
        print(
            paint(
                "\n  Connect a warehouse first: https://docs.flagsmith.com/experimentation/connect-a-warehouse",
                DIM,
            )
        )
    return 0 if all(ok for _, ok, _ in checks) else 1


def cmd_prune(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    store = Store(cfg.database_path)
    removed = store.prune_snapshots(keep_days=args.days)
    print(f"pruned {removed} snapshots older than {args.days} days")
    return 0


# ------------------------------------------------------------------------ main


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="whistle",
        description="The experiment referee for self-hosted Flagsmith.",
    )
    parser.add_argument("--config", default=None, help="path to whistle.yaml")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="run the dashboard and API")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--host", default="0.0.0.0")
    serve.add_argument("--environment", default=None, help="override the environment key")
    serve.add_argument("--log-level", default="info")
    serve.set_defaults(func=cmd_serve)

    demo = sub.add_parser("demo", help="run a fully offline demo (mock Flagsmith + dashboard)")
    demo.add_argument("--port", type=int, default=8000)
    demo.add_argument("--mock-port", type=int, default=8010)
    demo.add_argument("--host", default="127.0.0.1")
    demo.set_defaults(func=cmd_demo)

    status = sub.add_parser("status", help="print the latest verdicts")
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=cmd_status)

    sync = sub.add_parser("sync", help="poll Flagsmith once and store snapshots")
    sync.add_argument("--refresh", action="store_true", help="ask Flagsmith to recompute results")
    sync.add_argument("--json", action="store_true")
    sync.set_defaults(func=cmd_sync)

    gate = sub.add_parser("gate", help="CI gate: fail when an experiment must not be trusted")
    gate.add_argument("--fail-on", default="at_risk,srm,guardrail_breach",
                      help="comma-separated verdicts that should fail the build")
    gate.add_argument("--no-sync", action="store_true", help="use the last snapshots instead of polling")
    gate.add_argument("--refresh", action="store_true", help="ask Flagsmith to recompute results")
    gate.add_argument("--json", action="store_true")
    gate.set_defaults(func=cmd_gate)
    watch = sub.add_parser("watch", help="poll continuously and print verdict changes")
    watch.add_argument("--interval", type=int, default=60)
    watch.set_defaults(func=cmd_watch)

    ship = sub.add_parser("ship", help="end the experiment and roll the winner out to 100%%")
    ship.add_argument("experiment_id", type=int)
    ship.add_argument("--force", action="store_true", help="ship even if the referee says wait")
    ship.add_argument("--dry-run", action="store_true")
    ship.add_argument("--actor", default="cli")
    ship.add_argument("--reason", default=None)
    ship.set_defaults(func=cmd_ship)

    pause = sub.add_parser("pause", help="pause a running experiment")
    pause.add_argument("experiment_id", type=int)
    pause.add_argument("--actor", default="cli")
    pause.add_argument("--reason", default="paused from CLI")
    pause.set_defaults(func=cmd_pause)

    guardrail = sub.add_parser("guardrail", help="report a guardrail metric sample")
    guardrail.add_argument("experiment_id", type=int)
    guardrail.add_argument("--metric", required=True)
    guardrail.add_argument("--variant", required=True)
    guardrail.add_argument("--successes", type=int, required=True)
    guardrail.add_argument("--trials", type=int, required=True)
    guardrail.set_defaults(func=cmd_guardrail)

    bootstrap = sub.add_parser("bootstrap", help="create the flag, metric and experiment from a spec")
    bootstrap.add_argument("--file", required=True)
    bootstrap.set_defaults(func=cmd_bootstrap)

    doctor = sub.add_parser("doctor", help="check the Flagsmith connection and warehouse")
    doctor.set_defaults(func=cmd_doctor)

    prune = sub.add_parser("prune", help="drop old snapshots from the local database")
    prune.add_argument("--days", type=int, default=30)
    prune.set_defaults(func=cmd_prune)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
